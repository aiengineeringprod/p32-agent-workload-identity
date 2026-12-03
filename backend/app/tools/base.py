"""The tool contract. A tool runs only after the token's audience, scope and task binding have been checked."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel

from ..config import Settings

if TYPE_CHECKING:
    from ..services import Services


@dataclass(frozen=True)
class ToolSpec:
    name: str
    title: str
    required_scope: str
    side_effect: bool
    requires_idempotency_key: bool
    description: str


@dataclass
class ToolContext:
    tenant_id: str
    subject: str
    task_id: str
    request_id: str
    idempotency_key: str | None
    deadline_s: float
    settings: Settings
    services: Services


@dataclass(frozen=True)
class ToolOutcome:
    result: dict[str, Any]
    attempts: int
    replayed: bool = False


class Tool(Protocol):
    spec: ToolSpec
    Args: type[BaseModel]

    async def run(self, args: BaseModel, ctx: ToolContext) -> ToolOutcome: ...


def require_fault_injection_enabled(fault: str, ctx: ToolContext) -> None:
    from ..errors import DomainError

    if fault != "none" and not ctx.settings.fault_injection:
        raise DomainError("fault_injection_disabled", "Fault injection is off in this deployment.")
