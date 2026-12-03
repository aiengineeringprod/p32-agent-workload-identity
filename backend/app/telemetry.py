"""OpenTelemetry spans and Prometheus metrics. Labels and span attributes never carry tokens or raw subjects."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

tracer = trace.get_tracer("p32-agent-workload-identity", "1.0.0")

tokens_issued = Counter("p32_tokens_issued", "Tokens issued by tool and outcome", ["tool", "outcome"])
token_refusals = Counter("p32_token_refusals", "Refusals by lifecycle stage and taxonomy code", ["stage", "code"])
tool_calls = Counter("p32_tool_calls", "Tool invocations by tool and outcome", ["tool", "outcome"])
downstream_retries = Counter("p32_downstream_retries", "Bounded retries of downstream reads", ["tool"])
tool_latency = Histogram(
    "p32_tool_duration_seconds",
    "Tool invocation latency including retries",
    ["tool"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)


def configure_tracing() -> TracerProvider:
    """Install an SDK tracer provider. Spans are exported to OTLP only when OTEL_EXPORTER_OTLP_ENDPOINT is set."""
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": "p32-agent-workload-identity"}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
