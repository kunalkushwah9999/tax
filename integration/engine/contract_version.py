"""WP A07 Contract v1.1 version negotiation and feature gate (default OFF: ENGINE_ACCEPT_V1_1=False)."""
from __future__ import annotations

import os
from typing import Any

ENGINE_ACCEPT_V1_1: bool = os.environ.get("ENGINE_ACCEPT_V1_1", "0").strip() in ("1", "true", "TRUE", "yes")
SUPPORTED_BASE_VERSION = "1.0"
SUPPORTED_ADDITIVE_VERSION = "1.1"


class ContractVersionError(ValueError):
    """Raised when a document declares an unsupported or disabled contract version."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def resolve_contract_version(doc: dict[str, Any], *, accept_v1_1: bool | None = None) -> str:
    """Validate return_input_version explicitly; never silently drop unknown versions."""
    flag = ENGINE_ACCEPT_V1_1 if accept_v1_1 is None else bool(accept_v1_1)
    ver = doc.get("return_input_version")
    if ver == SUPPORTED_BASE_VERSION:
        return SUPPORTED_BASE_VERSION
    if ver == SUPPORTED_ADDITIVE_VERSION:
        if not flag:
            raise ContractVersionError(
                "CONTRACT_V1_1_DISABLED",
                "return_input_version '1.1' is frozen but disabled until ENGINE_ACCEPT_V1_1 is enabled",
            )
        return SUPPORTED_ADDITIVE_VERSION
    raise ContractVersionError(
        "UNSUPPORTED_CONTRACT_VERSION",
        f"Unsupported return_input_version {ver!r}; expected '1.0' or '1.1'",
    )
