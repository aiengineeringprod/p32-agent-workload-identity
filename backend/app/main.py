"""FastAPI application: token issuance, tool invocation, identity catalogue, audit, operations and the code allowlist.

Control-plane routes need an X-API-Key. Tool routes need a bearer token that is audience-bound to one tool.
Fault injection is available only when FAULT_INJECTION is on, and every fault is named in the OpenAPI schema.
"""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .adapters import build_identity_source, build_token_signer
from .auth import Caller, authenticate, require_role
from .broker import TokenBroker
from .config import POLICY_VERSION, SERVICE_NAME, SERVICE_VERSION, Settings
from .contracts import (
    CodeModuleView,
    HealthStatus,
    IdentityView,
    IssuedTokenView,
    TokenRequest,
    TokenResponse,
    ToolInvokeRequest,
    ToolInvokeResponse,
    ToolView,
)
from .db import Store
from .downstream.payments import PaymentsLedger
from .downstream.tenant_directory import TenantDirectory
from .errors import DomainError, envelope
from .redaction import install_log_redaction
from .resource.invocation import invoke
from .resource.verifier import TokenVerifier
from .services import Services
from .telemetry import configure_tracing
from .tools import TOOLS

logger = logging.getLogger("p32")
ROOT = Path(__file__).resolve().parent

SOURCE_MODULES = {
    "config": "app/config.py",
    "contracts": "app/contracts.py",
    "errors": "app/errors.py",
    "lifecycle": "app/lifecycle.py",
    "broker": "app/broker.py",
    "policy": "app/policy.py",
    "verifier": "app/resource/verifier.py",
    "invocation": "app/resource/invocation.py",
    "spiffe_registry": "app/identity/sources/spiffe_registry.py",
    "azure_managed_identity": "app/identity/sources/azure_managed_identity.py",
    "local_signing": "app/issuers/local_signing.py",
    "entra_workload": "app/issuers/entra_workload.py",
    "tool_read_ticket": "app/tools/read_ticket.py",
    "tool_read_customer_record": "app/tools/read_customer_record.py",
    "tool_issue_refund": "app/tools/issue_refund.py",
    "resilience": "app/downstream/resilience.py",
    "payments": "app/downstream/payments.py",
    "redaction": "app/redaction.py",
    "auth": "app/auth.py",
    "db": "app/db.py",
    "main": "app/main.py",
}


def build_services(settings: Settings, clock=time.time) -> Services:
    source = build_identity_source(settings)
    signer = build_token_signer(settings)
    store = Store(settings.database_url)
    broker = TokenBroker(settings, source, signer, store, clock=clock)
    verifier = TokenVerifier(signer, settings.token_issuer, settings.token_leeway_seconds, clock=clock)
    return Services(
        settings=settings,
        source=source,
        signer=signer,
        store=store,
        directory=TenantDirectory(_load_tenant_data(settings)),
        ledger=PaymentsLedger(),
        broker=broker,
        verifier=verifier,
        clock=clock,
    )


def _load_tenant_data(settings: Settings) -> dict[str, Any]:
    import json

    return json.loads(Path(settings.tenant_data_path).read_text())


def create_app(settings: Settings | None = None, clock=time.time) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_tracing()
        install_log_redaction()
        services = build_services(settings, clock=clock)
        await services.store.init_schema()
        app.state.services = services
        logger.info(
            "started service=%s version=%s identity_source=%s issuer=%s",
            SERVICE_NAME,
            SERVICE_VERSION,
            settings.identity_source,
            services.signer.name,
        )
        yield
        await services.store.dispose()

    app = FastAPI(
        title="P32 Agent Workload Identity",
        version=SERVICE_VERSION,
        summary="Short-lived, audience-bound tokens per agent, task and tool.",
        description=(
            "A workload identity broker for AI agents. An agent is named by a SPIFFE-style ID and proves it is the "
            "registered workload by attestation. The broker then issues an RS256 token that is bound to one tool "
            "audience, one scope, one task and a short lifetime. Tool calls verify that binding at the resource. "
            "Control-plane routes use X-API-Key. Tokens are shown once and never stored."
        ),
        openapi_tags=[
            {"name": "Tokens", "description": "Request, attest and issue a tool-bound token."},
            {"name": "Tools", "description": "Invoke a tool with a bearer token. Audience and scope are checked here."},
            {"name": "Identities", "description": "The agent identities of the caller's tenant and their scopes."},
            {"name": "Audit", "description": "Tenant-scoped audit events and issued-token metadata."},
            {"name": "Operations", "description": "Health, readiness, key set and metrics."},
            {"name": "Knowledge", "description": "Allowlisted source modules for the learning UI."},
        ],
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, error: DomainError) -> JSONResponse:
        rid = getattr(request.state, "request_id", "")
        headers = {"Retry-After": "1"} if error.code == "request_in_progress" else None
        return JSONResponse(status_code=error.status, content=envelope(error.code, error.message, rid), headers=headers)

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return error_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        rid = getattr(request.state, "request_id", "")
        return JSONResponse(
            status_code=400,
            content=envelope(
                "validation_error", "The request failed validation. Unknown or malformed fields are refused.", rid
            ),
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error("database error type=%s", type(exc).__name__)
        rid = getattr(request.state, "request_id", "")
        return JSONResponse(status_code=500, content=envelope("internal_error", "An internal error occurred.", rid))

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("unhandled error type=%s", type(exc).__name__)
        rid = getattr(request.state, "request_id", "")
        return JSONResponse(status_code=500, content=envelope("internal_error", "An internal error occurred.", rid))

    def services_of(request: Request) -> Services:
        return request.app.state.services

    def caller_dep(
        x_api_key: Annotated[str | None, Header(alias="X-API-Key", include_in_schema=True)] = None,
    ) -> Caller:
        return authenticate(settings.auth_keys, x_api_key)

    CallerDep = Annotated[Caller, Depends(caller_dep)]

    @app.get("/health/live", tags=["Operations"], summary="Process liveness", response_model=HealthStatus)
    async def live() -> HealthStatus:
        return HealthStatus(status="ok", service=SERVICE_NAME, version=SERVICE_VERSION, policy_version=POLICY_VERSION)

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await services_of(request).store.ping()
        except SQLAlchemyError as exc:
            raise DomainError("store_unavailable", "The database is not reachable.") from exc
        return {"status": "ready", "database": "ok"}

    @app.get("/.well-known/jwks.json", tags=["Operations"], summary="Public keys that verify broker tokens")
    async def jwks(request: Request) -> dict[str, Any]:
        return services_of(request).signer.jwks()

    @app.get(
        "/api/v1/identities",
        tags=["Identities"],
        summary="Agent identities and scopes for the caller's tenant",
        response_model=list[IdentityView],
    )
    async def identities(request: Request, caller: CallerDep) -> list[IdentityView]:
        entries = services_of(request).broker.identities_for(caller.tenant_id)
        return [
            IdentityView(
                spiffe_id=e.spiffe_id,
                display_name=e.display_name,
                tenant_id=e.tenant_id,
                max_ttl_seconds=e.max_ttl_seconds,
                selectors=e.selectors,
                tool_scopes={t: list(s) for t, s in e.tool_scopes.items()},
            )
            for e in entries
        ]

    @app.get(
        "/api/v1/tools",
        tags=["Tools"],
        summary="Tool catalogue: audience, scope and side-effect rules",
        response_model=list[ToolView],
    )
    async def tools(_: CallerDep) -> list[ToolView]:
        return [
            ToolView(
                name=t.spec.name,
                audience=f"{settings.audience_prefix}{t.spec.name}",
                required_scope=t.spec.required_scope,
                side_effect=t.spec.side_effect,
                requires_idempotency_key=t.spec.requires_idempotency_key,
                description=t.spec.description,
            )
            for t in TOOLS.values()
        ]

    @app.post(
        "/api/v1/tokens",
        tags=["Tokens"],
        summary="Request, attest and issue a token for one agent, task and tool",
        description=(
            "Operator role. The workload is attested against the registry, the policy is evaluated, and an RS256 token "
            "bound to one tool audience is returned once. The token is not stored. Token issuance is not idempotent: "
            "a lost response is handled by requesting a new token, since the old one expires."
        ),
        response_model=TokenResponse,
        responses={
            401: {"description": "Attestation failed or API key missing/invalid"},
            403: {"description": "Tenant mismatch, tool not permitted, or scope escalation"},
            400: {"description": "ttl out of range or validation error"},
        },
        status_code=201,
    )
    async def issue_token(request: Request, body: TokenRequest, caller: CallerDep) -> TokenResponse:
        require_role(caller, "operator")
        return await services_of(request).broker.issue(
            body, caller_tenant=caller.tenant_id, caller_name=caller.name, request_id=request.state.request_id
        )

    @app.get(
        "/api/v1/tokens",
        tags=["Audit"],
        summary="Issued-token metadata for the tenant (never the tokens)",
        response_model=list[IssuedTokenView],
    )
    async def list_tokens(request: Request, caller: CallerDep) -> list[IssuedTokenView]:
        require_role(caller, "auditor")
        rows = await services_of(request).store.list_issued(caller.tenant_id, _now(request))
        return [IssuedTokenView(**row) for row in rows]

    @app.post(
        "/api/v1/tools/{tool}/invoke",
        tags=["Tools"],
        summary="Invoke a tool with a token bound to that tool",
        description=(
            "Bearer token required. The audience must name this tool, the scope must be the tool's scope, and "
            "X-Task-Id must match the token's task. Side-effecting tools require Idempotency-Key. Fault names are "
            "accepted only when FAULT_INJECTION is on."
        ),
        response_model=ToolInvokeResponse,
        responses={
            401: {"description": "Token missing, invalid, expired or for another audience"},
            403: {"description": "Insufficient scope or task mismatch"},
            502: {"description": "Unknown remote outcome; reconcile with the same Idempotency-Key"},
            504: {"description": "Dependency timeout after bounded retries"},
        },
    )
    async def invoke_tool(
        request: Request,
        tool: str,
        body: ToolInvokeRequest,
        authorization: Annotated[str | None, Header()] = None,
        x_task_id: Annotated[str | None, Header(alias="X-Task-Id")] = None,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> ToolInvokeResponse:
        token = None
        if authorization:
            scheme, _, value = authorization.partition(" ")
            if scheme == "Bearer" and value and " " not in value:
                token = value
        return await invoke(
            services_of(request),
            token=token,
            tool_name=tool,
            task_id=x_task_id,
            idempotency_key=idempotency_key,
            arguments=body.arguments,
            request_id=request.state.request_id,
        )

    @app.get("/api/v1/audit", tags=["Audit"], summary="Audit events for the tenant, newest first")
    async def audit(request: Request, caller: CallerDep) -> list[dict[str, Any]]:
        require_role(caller, "auditor")
        rows = await services_of(request).store.list_audit(caller.tenant_id)
        return [{**row, "id": int(row["id"]), "created_at": row["created_at"].isoformat()} for row in rows]

    @app.get(
        "/api/v1/code/{module}",
        tags=["Knowledge"],
        summary="Allowlisted learning source",
        response_model=CodeModuleView,
    )
    async def code(module: str) -> CodeModuleView:
        path = SOURCE_MODULES.get(module)
        if path is None:
            raise DomainError("tool_not_found", "That module is not on the learning allowlist.")
        source = (ROOT.parent / path).read_text()
        return CodeModuleView(module=module, path=path, source=source)

    @app.get("/metrics", tags=["Operations"], summary="Prometheus metrics (auditor role)")
    async def metrics(_: CallerDep) -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


def _now(request: Request):
    from datetime import UTC, datetime

    return datetime.fromtimestamp(request.app.state.services.clock(), tz=UTC)


app = create_app()
