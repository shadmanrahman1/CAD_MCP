"""007A Native Transaction Kernel protocol schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TRANSACTION_RESULT_SCHEMA_VERSION = "cadforge.transaction-result/0.1"

TransactionState = Literal[
    "PRECONDITION_FAILED",
    "STARTED",
    "COMMITTED",
    "ROLLED_BACK",
    "ROLLBACK_FAILED",
    "EXECUTION_FAILED",
]


class TransactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str = Field(min_length=1)
    expected_fingerprint: str = Field(min_length=64, max_length=64)
    target_object_name: str = Field(default="", max_length=256)


class TransactionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = TRANSACTION_RESULT_SCHEMA_VERSION
    state: TransactionState = "STARTED"
    before_fingerprint: str = ""
    after_fingerprint: str = ""
    diff_summary: dict[str, Any] = Field(default_factory=dict)
    precondition_status: str = ""
    error_detail: str = ""
