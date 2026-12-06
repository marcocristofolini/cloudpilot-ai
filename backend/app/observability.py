"""Structured logs, correlation IDs, Prometheus metrics and OpenTelemetry tracing."""

import json
import logging
import os
import uuid
from contextvars import ContextVar

from fastapi import FastAPI
from opentelemetry import trace
from prometheus_client import Counter, Histogram

correlation_id: ContextVar[str] = ContextVar("correlation_id", default="-")
tracer = trace.get_tracer("cloudpilot")

HTTP_REQUESTS = Counter("cp_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("cp_http_request_seconds", "HTTP latency", ["route"])
TERRAFORM_OPS = Counter("cp_terraform_ops_total", "Terraform operations", ["op", "result"])
POLICY_EVALS = Counter("cp_policy_evaluations_total", "Policy evaluations", ["result"])
AI_CALLS = Counter("cp_ai_calls_total", "AI gateway calls", ["agent", "model", "outcome"])
AI_TOKENS = Counter("cp_ai_tokens_total", "AI tokens", ["model", "direction"])
AI_LATENCY = Histogram("cp_ai_call_seconds", "AI call latency", ["model"])
MCP_CALLS = Counter("cp_mcp_calls_total", "MCP tool calls", ["tool", "outcome"])
APPROVALS = Counter("cp_approvals_total", "Approval decisions", ["decision"])
PULL_REQUESTS = Counter("cp_pull_requests_total", "Pull request attempts", ["outcome"])
COST_ESTIMATE = Histogram(
    "cp_cost_estimate_usd",
    "Estimated monthly cost increase per request (demo estimates)",
    buckets=(0, 1, 5, 10, 50, 100, 500, 1000, 5000),
)


def new_correlation_id() -> str:
    return uuid.uuid4().hex


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": correlation_id.get(),
        }
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(extra)
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO"))


def setup_tracing(app: FastAPI) -> None:
    """Exports spans only when OTEL_EXPORTER_OTLP_ENDPOINT is set; otherwise spans are no-ops."""
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": "cloudpilot-api"}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="healthz,readyz,metrics")
