"""CADForge command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

from opencad_mcp import __version__
from opencad_mcp.setup.doctor import DoctorConfig, run_doctor
from opencad_mcp.setup.models import DoctorReport, ExitCode
from opencad_mcp.setup.render import render_human, render_json


class UsageError(ValueError):
    pass


class StrictArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise UsageError(message)


def build_parser() -> StrictArgumentParser:
    parser = StrictArgumentParser(prog="cadforge", description="CADForge local setup utilities")
    parser.add_argument("--version", action="version", version=f"CADForge {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    doctor = subparsers.add_parser("doctor", help="diagnose the local alpha setup without changes")
    doctor.add_argument("--format", choices=("human", "json"), default="human")
    doctor.add_argument("--verbose", action="store_true")
    doctor.add_argument("--strict", action="store_true")
    doctor.add_argument("--freecad", type=Path, metavar="FREECADCMD")
    doctor.add_argument("--addon-root", type=Path, metavar="MOD_DIRECTORY")
    doctor.add_argument("--bundle-manifest", type=Path, metavar="MANIFEST")
    doctor.add_argument("--timeout", type=float, default=2.0, metavar="SECONDS")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Callable[[DoctorConfig], DoctorReport] = run_doctor,
) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    output_format = "human"
    for index, argument in enumerate(arguments):
        if argument == "--format" and index + 1 < len(arguments):
            output_format = arguments[index + 1]
        elif argument.startswith("--format="):
            output_format = argument.partition("=")[2]
    try:
        parsed = build_parser().parse_args(arguments)
        if parsed.command != "doctor":
            raise UsageError("a supported command is required")
        if not 0.1 <= parsed.timeout <= 10.0:
            raise UsageError("--timeout must be between 0.1 and 10 seconds")
        report = runner(
            DoctorConfig(
                freecad_path=parsed.freecad,
                addon_root=parsed.addon_root,
                bundle_manifest=parsed.bundle_manifest,
                timeout_seconds=parsed.timeout,
                repository_root=Path.cwd(),
            )
        )
        print(
            render_json(report)
            if parsed.format == "json"
            else render_human(report, verbose=parsed.verbose)
        )
        return int(report.exit_code(strict=parsed.strict))
    except UsageError as exc:
        print(f"cadforge: usage error: {exc}", file=sys.stderr)
        return int(ExitCode.USAGE_ERROR)
    except Exception as exc:
        message = "CADForge doctor failed internally; no changes were made."
        if output_format == "json":
            print(
                json.dumps(
                    {"schema": "cadforge.doctor-error/0.7.1", "error": "internal_failure"},
                    sort_keys=True,
                )
            )
        print(f"{message} ({type(exc).__name__})", file=sys.stderr)
        return int(ExitCode.INTERNAL_ERROR)


if __name__ == "__main__":
    raise SystemExit(main())
