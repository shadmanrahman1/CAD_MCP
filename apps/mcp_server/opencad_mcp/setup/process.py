"""Bounded no-shell subprocess execution for trusted diagnostic probes."""

from __future__ import annotations

import os
import subprocess  # nosec B404
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO

MAX_ARGUMENTS = 16
MAX_ARGUMENTS_HARD_LIMIT = 64
MAX_ARGUMENT_LENGTH = 8192
MAX_SUBPROCESS_OUTPUT_BYTES = 65_536
# Calls below enforce exact no-shell vectors plus strict time and output bounds.


@dataclass(frozen=True)
class BoundedProcessResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    output_truncated: bool


def run_bounded_process(
    arguments: tuple[str, ...],
    *,
    timeout_seconds: float,
    cwd: Path | None = None,
    environment: Mapping[str, str] | None = None,
    max_output_bytes: int = MAX_SUBPROCESS_OUTPUT_BYTES,
    max_arguments: int = MAX_ARGUMENTS,
) -> BoundedProcessResult:
    """Run a fixed argument vector without a shell and bound time and output."""

    if not 1 <= max_arguments <= MAX_ARGUMENTS_HARD_LIMIT:
        raise ValueError("diagnostic subprocess argument bound is invalid")
    if not arguments or len(arguments) > max_arguments:
        raise ValueError("diagnostic subprocess argument count is invalid")
    if any(
        not isinstance(value, str) or not value or len(value) > MAX_ARGUMENT_LENGTH
        for value in arguments
    ):
        raise ValueError("diagnostic subprocess contains an invalid argument")
    if not 0.05 <= timeout_seconds <= 30.0:
        raise ValueError("diagnostic subprocess timeout is outside the supported bound")
    if not 1024 <= max_output_bytes <= 1_048_576:
        raise ValueError("diagnostic subprocess output bound is invalid")

    process = subprocess.Popen(  # nosec B603
        list(arguments),
        cwd=None if cwd is None else str(cwd),
        env=None if environment is None else dict(environment),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
        creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
    )
    buffers: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = threading.Event()

    def drain(name: str, stream: IO[bytes] | None) -> None:
        if stream is None:
            return
        while True:
            chunk = stream.read(4096)
            if not chunk:
                return
            remaining = max_output_bytes - len(buffers[name])
            if remaining > 0:
                buffers[name].extend(chunk[:remaining])
            if len(chunk) > remaining:
                truncated.set()
                try:
                    process.kill()
                except OSError:
                    pass
                return

    threads = tuple(
        threading.Thread(target=drain, args=(name, stream), daemon=True)
        for name, stream in (("stdout", process.stdout), ("stderr", process.stderr))
    )
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.kill()
        process.wait(timeout=2)
    for thread in threads:
        thread.join(timeout=2)
    return BoundedProcessResult(
        returncode=process.returncode,
        stdout=bytes(buffers["stdout"]).decode("utf-8", errors="replace"),
        stderr=bytes(buffers["stderr"]).decode("utf-8", errors="replace"),
        timed_out=timed_out,
        output_truncated=truncated.is_set(),
    )
