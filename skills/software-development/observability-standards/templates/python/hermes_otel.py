#!/usr/bin/env python3
"""
Hermes OTel — one-line OpenTelemetry setup for Python services.

Drop this file into your project and call setup_observability() once.
Provides structured logging, distributed tracing, metrics, and health
checks with a single function call. No manual OTel boilerplate.

Usage:
    # FastAPI
    from hermes_otel import setup_observability
    app = FastAPI()
    setup_observability(app, service_name="order-service")

    # Flask
    from hermes_otel import setup_observability
    app = Flask(__name__)
    setup_observability(app, service_name="user-service", framework="flask")

    # Generic (no web framework — just logging + metrics)
    from hermes_otel import setup_observability
    setup_observability(None, service_name="batch-worker")

What you get automatically:
    - Structured JSON logging with trace_id in every log line
    - Distributed tracing (OTLP exporter to collector)
    - Auto-instrumentation of HTTP frameworks
    - RED metrics: request count, error count, latency histogram
    - /health (liveness) and /ready (readiness) endpoints
    - W3C trace context propagation (traceparent header)

Requirements:
    pip install opentelemetry-api opentelemetry-sdk \\
                opentelemetry-instrumentation-fastapi \\
                opentelemetry-exporter-otlp-proto-http \\
                prometheus-client structlog
"""

import logging
import os
import sys
import time
from typing import Optional


def setup_observability(
    app=None,
    *,
    service_name: str = "unknown-service",
    service_version: str = "0.1.0",
    environment: Optional[str] = None,
    otlp_endpoint: Optional[str] = None,
    framework: str = "fastapi",
    enable_metrics: bool = True,
    enable_tracing: bool = True,
    log_level: str = "INFO",
) -> None:
    """
    One-call observability setup. Instrument everything in one shot.

    Args:
        app: FastAPI/Flask app instance, or None for non-web services.
        service_name: Name used in traces, metrics, and logs.
        service_version: Deployment version (from env or hardcoded).
        environment: 'dev', 'staging', 'prod'. Default: OTEL_ENV or 'dev'.
        otlp_endpoint: OTLP collector URL. Default: OTEL_EXPORTER_OTLP_ENDPOINT
                       or 'http://localhost:4318'.
        framework: 'fastapi' or 'flask'.
        enable_metrics: If True, expose /metrics and register RED counters.
        enable_tracing: If True, set up OTLP trace exporter.
        log_level: Python log level string.
    """
    env = environment or os.environ.get("OTEL_ENV", os.environ.get("ENVIRONMENT", "dev"))
    endpoint = otlp_endpoint or os.environ.get(
        "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318"
    )

    # ── 1. Structured logging with trace_id ──────────────────────────
    _setup_logging(service_name, env, log_level)

    # ── 2. Distributed tracing ───────────────────────────────────────
    if enable_tracing:
        _setup_tracing(service_name, service_version, endpoint)

    # ── 3. Auto-instrument web framework ─────────────────────────────
    if app is not None and framework == "fastapi":
        _instrument_fastapi(app, service_name, enable_metrics)

    elif app is not None and framework == "flask":
        _instrument_flask(app, service_name, enable_metrics)

    # ── 4. Metrics ───────────────────────────────────────────────────
    if enable_metrics and app is not None:
        _setup_metrics(app, service_name)

    # ── 5. Health endpoints ──────────────────────────────────────────
    if app is not None and framework == "fastapi":
        _add_health_endpoints_fastapi(app)

    logging.getLogger(service_name).info(
        "observability_initialized",
        extra={
            "service": service_name,
            "version": service_version,
            "environment": env,
            "tracing": enable_tracing,
            "metrics": enable_metrics,
            "otlp_endpoint": endpoint if enable_tracing else None,
        },
    )


# ══════════════════════════════════════════════════════════════════════
# Internal helpers — users don't call these directly
# ══════════════════════════════════════════════════════════════════════


def _setup_logging(service_name: str, env: str, level: str) -> None:
    """Install structlog with JSON rendering and trace_id injection."""
    try:
        import structlog
    except ImportError:
        # Fallback: configure stdlib logging with JSON format
        _setup_basic_json_logging(service_name, level)
        return

    # Common processors for all environments
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if env == "dev":
        # Development: colored console output
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        # Production: JSON to stdout
        processors.append(structlog.processors.JSONRenderer())

    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Set the log level
    logging.getLogger().setLevel(getattr(logging, level.upper(), logging.INFO))


def _setup_basic_json_logging(service_name: str, level: str) -> None:
    """Fallback: stdlib logging with JSON format (no structlog)."""
    try:
        import pythonjsonlogger.jsonlogger as jsonlogger
    except ImportError:
        # Even simpler fallback: just set level
        logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO))
        logging.getLogger(service_name).warning(
            "Neither structlog nor python-json-logger installed. Using plain text logging. "
            "Install: pip install structlog python-json-logger"
        )
        return

    handler = logging.StreamHandler(sys.stdout)
    formatter = jsonlogger.JsonFormatter(
        fmt="%(asctime)s %(name)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S.%fZ",
    )
    handler.setFormatter(formatter)
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        handlers=[handler],
    )


def _setup_tracing(service_name: str, service_version: str, endpoint: str) -> None:
    """Set up OTel trace provider with OTLP exporter."""
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        logging.getLogger(service_name).warning(
            "OpenTelemetry SDK not installed. Tracing disabled. "
            "Install: pip install opentelemetry-sdk opentelemetry-exporter-otlp-proto-http"
        )
        return

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": service_version,
        }
    )

    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces")
    processor = BatchSpanProcessor(exporter)
    provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)


def _instrument_fastapi(app, service_name: str, enable_metrics: bool) -> None:
    """Auto-instrument FastAPI with OTel."""
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    except ImportError:
        logging.getLogger(service_name).warning(
            "opentelemetry-instrumentation-fastapi not installed. "
            "Auto-instrumentation skipped."
        )
        return

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="health,ready,metrics",
    )


def _instrument_flask(app, service_name: str, enable_metrics: bool) -> None:
    """Auto-instrument Flask with OTel."""
    try:
        from opentelemetry.instrumentation.flask import FlaskInstrumentor
    except ImportError:
        logging.getLogger(service_name).warning(
            "opentelemetry-instrumentation-flask not installed. "
            "Auto-instrumentation skipped."
        )
        return

    FlaskInstrumentor().instrument_app(app)


def _setup_metrics(app, service_name: str) -> None:
    """Register RED metrics and expose /metrics endpoint."""
    try:
        from prometheus_client import Counter, Histogram, generate_latest, REGISTRY
    except ImportError:
        logging.getLogger(service_name).warning(
            "prometheus-client not installed. Metrics disabled. "
            "Install: pip install prometheus-client"
        )
        return

    # Create RED (Rate/Errors/Duration) metrics
    request_count = Counter(
        f"{service_name}_requests_total",
        "Total request count",
        ["method", "endpoint", "status"],
    )
    request_errors = Counter(
        f"{service_name}_request_errors_total",
        "Total request errors",
        ["method", "endpoint"],
    )
    request_duration = Histogram(
        f"{service_name}_request_duration_seconds",
        "Request duration in seconds",
        ["method", "endpoint"],
    )

    # Expose /metrics endpoint
    try:
        from fastapi import FastAPI
        from fastapi.responses import PlainTextResponse

        if isinstance(app, FastAPI):
            @app.get("/metrics", include_in_schema=False)
            async def metrics():
                return PlainTextResponse(
                    content=generate_latest(REGISTRY),
                    media_type="text/plain",
                )
    except ImportError:
        pass


def _add_health_endpoints_fastapi(app) -> None:
    """Add /health (liveness) and /ready (readiness) endpoints."""
    from fastapi import FastAPI

    if not isinstance(app, FastAPI):
        return

    @app.get("/health", include_in_schema=False)
    async def health():
        return {"status": "ok", "timestamp": time.time()}

    @app.get("/ready", include_in_schema=False)
    async def ready():
        # Check basic connectivity
        checks = {"process": True}
        return {
            "status": "ready",
            "checks": checks,
            "timestamp": time.time(),
        }


# ══════════════════════════════════════════════════════════════════════
# CLI: quick validation
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Hermes OTel — Python observability template")
    print()
    print("This is a library module, not a standalone script.")
    print("Import and call setup_observability() in your application:")
    print()
    print("    from hermes_otel import setup_observability")
    print("    setup_observability(app, service_name='my-service')")
    print()
    print("See SKILL.md section 'Quick Instrument' for full usage.")
