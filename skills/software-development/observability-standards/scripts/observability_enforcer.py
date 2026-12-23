#!/usr/bin/env python3
"""Observability enforcer — programmatic validation of observability standards.

Checks that a service meets minimum observability requirements without
relying on human judgment. Like green_contract_validator and permission_enforcer,
this script returns structured JSON with SATISFIED/UNSATISFIED verdict.

Usage:
    python3 observability_enforcer.py --source-dir <path>
    python3 observability_enforcer.py --source-dir <path> --level L2
    python3 observability_enforcer.py --source-dir <path> --json

Levels:
    L0 (minimal):     health endpoint exists, basic structured logging
    L1 (standard):    L0 + metrics endpoint, alert definitions
    L2 (production):  L1 + trace propagation, health check depth

Exit codes:
    0 — SATISFIED
    1 — UNSATISFIED
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Optional


def find_files(source_dir: Path, patterns: list[str]) -> list[Path]:
    """Find files matching any of the given glob patterns."""
    results = []
    for pattern in patterns:
        results.extend(source_dir.glob(pattern))
    return results


def check_structured_logging(source_dir: Path) -> dict:
    """Check if the codebase uses structured logging (JSON format, not plain text)."""
    # Look for common structured logging patterns
    indicators = []
    warnings = []

    # Python: structlog, python-json-logger, logging with JSON format
    py_files = list(source_dir.glob("**/*.py"))
    structlog_found = False
    json_logger_found = False
    plain_log_found = False

    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        if "structlog" in content:
            structlog_found = True
        if "pythonjsonlogger" in content.lower() or "jsonlogger" in content.lower():
            json_logger_found = True
        if 'logging.basicConfig' in content or 'logging.getLogger' in content:
            if 'structlog' not in content and 'json' not in content.lower():
                plain_log_found = True

    if structlog_found or json_logger_found:
        indicators.append("structured_logging: structlog or JSON logger detected")
    if plain_log_found and not structlog_found:
        indicators.append("structured_logging: plain-text logging detected — consider structlog")
        warnings.append("plain_text_logging_present")

    # Node.js: pino, winston with JSON
    js_files = list(source_dir.glob("**/*.{js,ts,jsx,tsx}"))
    pino_found = False
    for f in js_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        if "'pino'" in content or '"pino"' in content or 'require("pino")' in content:
            pino_found = True
    if pino_found:
        indicators.append("structured_logging: pino detected (Node.js)")

    satisfied = structlog_found or json_logger_found or pino_found
    return {
        "check": "structured_logging",
        "satisfied": satisfied,
        "indicators": indicators,
        "warnings": warnings,
    }


def check_health_endpoints(source_dir: Path, level: str = "L0") -> dict:
    """Check if health check endpoints exist."""
    indicators = []
    satisfied = False

    py_files = list(source_dir.glob("**/*.py"))
    health_routes = []
    ready_routes = []

    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        if re.search(r'(?:/health|health_check|"health")', content):
            health_routes.append(str(f.relative_to(source_dir)))
        if re.search(r'(?:/ready|readiness|"ready")', content):
            ready_routes.append(str(f.relative_to(source_dir)))

    if health_routes:
        satisfied = True
        indicators.append(f"health_endpoint: {len(health_routes)} route(s) found")
        if level in ("L1", "L2") and not ready_routes:
            indicators.append("readiness_endpoint: NOT FOUND (required for {level})")
            if level == "L2":
                satisfied = False

    return {
        "check": "health_endpoints",
        "satisfied": satisfied,
        "indicators": indicators or ["health_endpoint: NOT FOUND"],
        "health_routes": health_routes,
        "ready_routes": ready_routes,
    }


def check_metrics_endpoint(source_dir: Path, level: str = "L0") -> dict:
    """Check if metrics are exposed."""
    indicators = []
    satisfied = False

    py_files = list(source_dir.glob("**/*.py"))
    metrics_indicators = []

    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        for pattern in [
            "prometheus_client", "Counter(", "Histogram(", "Gauge(",
            "/metrics", "generate_latest", "REGISTRY",
        ]:
            if pattern in content and f.name not in [m[0] for m in metrics_indicators]:
                if pattern not in ("Counter(", "Histogram(", "Gauge("):
                    metrics_indicators.append((str(f.relative_to(source_dir)), pattern))

    if metrics_indicators:
        satisfied = True
        indicators.append(f"metrics: prometheus_client detected in {len(metrics_indicators)} file(s)")
    else:
        indicators.append("metrics: no prometheus_client usage found")

    if level == "L0":
        satisfied = True  # L0 doesn't require metrics

    return {
        "check": "metrics_endpoint",
        "satisfied": satisfied,
        "indicators": indicators,
    }


def check_alert_definitions(source_dir: Path, level: str = "L0") -> dict:
    """Check if alert definitions exist with required fields."""
    indicators = []
    satisfied = False

    # Look for alert configs
    alert_files = []
    for pattern in ["**/*alert*", "**/*alerts*", "**/prometheus-rules*", "**/*.rules.yml"]:
        alert_files.extend(source_dir.glob(pattern))

    # Also check for inline alert definitions in Python
    py_files = list(source_dir.glob("**/*.py"))
    alert_code_indicators = []
    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        if "severity" in content and ("threshold" in content or "P0" in content or "P1" in content):
            alert_code_indicators.append(str(f.relative_to(source_dir)))

    if alert_files:
        satisfied = True
        indicators.append(f"alert_configs: {len(alert_files)} file(s) found")
    elif alert_code_indicators:
        satisfied = True
        indicators.append(f"alert_code: {len(alert_code_indicators)} file(s) with alert definitions")

    if not alert_files and not alert_code_indicators:
        indicators.append("alerts: NOT FOUND")

    if level == "L0":
        satisfied = True  # L0 doesn't require alerts

    return {
        "check": "alert_definitions",
        "satisfied": satisfied,
        "indicators": indicators,
    }


def check_trace_propagation(source_dir: Path) -> dict:
    """Check if trace ID propagation exists."""
    indicators = []
    satisfied = False

    py_files = list(source_dir.glob("**/*.py"))
    trace_indicators = []

    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        for pattern in ["trace_id", "traceparent", "X-Trace-Id", "trace-id", "W3C"]:
            if pattern in content:
                trace_indicators.append((str(f.relative_to(source_dir)), pattern))
                break

    if trace_indicators:
        satisfied = True
        indicators.append(f"trace_propagation: {len(trace_indicators)} file(s) with trace ID handling")
    else:
        indicators.append("trace_propagation: NOT FOUND")

    return {
        "check": "trace_propagation",
        "satisfied": satisfied,
        "indicators": indicators,
    }


def check_otel_sdk(source_dir: Path, language: str = "auto") -> dict:
    """Check if OpenTelemetry SDK is actually integrated (not just trace_id patterns)."""
    indicators = []
    satisfied = False

    py_files = list(source_dir.glob("**/*.py"))
    js_files = list(source_dir.glob("**/*.{js,ts,jsx,tsx}"))

    otel_deps_found = []
    otel_setup_found = []
    otel_instrument_found = []

    # Python OTel SDK detection
    if language in ("auto", "python"):
        for f in py_files:
            try:
                content = f.read_text()
            except Exception:
                continue
            rel = str(f.relative_to(source_dir))

            # Dependency imports
            for dep in [
                "opentelemetry.sdk", "opentelemetry.exporter",
                "opentelemetry.instrumentation",
            ]:
                if dep in content:
                    otel_deps_found.append((rel, dep.split(".")[-1]))
                    break

            # SDK setup patterns
            for setup_pat in [
                "TracerProvider(", "set_tracer_provider(",
                "FastAPIInstrumentor", "FlaskInstrumentor",
                "setup_observability(",  # hermes_otel usage
                "from hermes_otel import",
            ]:
                if setup_pat in content:
                    otel_setup_found.append((rel, setup_pat))
                    break

            # Instrument patterns
            for instr_pat in [
                "instrument_app(", "BatchSpanProcessor(",
                "OTLPSpanExporter(",
            ]:
                if instr_pat in content:
                    otel_instrument_found.append((rel, instr_pat))
                    break

    # Node OTel SDK detection
    if language in ("auto", "node"):
        for f in js_files:
            try:
                content = f.read_text()
            except Exception:
                continue
            rel = str(f.relative_to(source_dir))

            for dep in [
                "@opentelemetry/sdk", "@opentelemetry/exporter",
                "@opentelemetry/instrumentation",
                "setupObservability(",  # hermes-otel usage
                "require('./hermes-otel')",
                "require('@opentelemetry",
            ]:
                if dep in content:
                    otel_deps_found.append((rel, dep))
                    break

            for setup_pat in [
                "NodeSDK(", "NodeTracerProvider(",
                "registerInstrumentations(",
                "OTLPTraceExporter(",
            ]:
                if setup_pat in content:
                    otel_setup_found.append((rel, setup_pat))
                    break

    if otel_deps_found:
        satisfied = True
        indicators.append(f"otel_sdk: {len(otel_deps_found)} file(s) with OTel imports")
    if otel_setup_found:
        indicators.append(f"otel_setup: {len(otel_setup_found)} file(s) with OTel SDK setup")
    if otel_instrument_found:
        indicators.append(f"otel_instrument: {len(otel_instrument_found)} file(s) with instrumentation calls")

    if not otel_deps_found and not otel_setup_found:
        indicators.append("otel_sdk: NOT FOUND — no OpenTelemetry SDK integration detected")
        indicators.append("  → Use hermes_otel.py (Python) or hermes-otel.js (Node) for one-line setup")

    return {
        "check": "otel_sdk_integration",
        "satisfied": satisfied,
        "indicators": indicators,
    }


def check_hermes_otel_usage(source_dir: Path) -> dict:
    """Check if the hermes_otel one-line template is in use."""
    indicators = []
    satisfied = False

    py_files = list(source_dir.glob("**/*.py"))
    js_files = list(source_dir.glob("**/*.{js,ts,jsx,tsx}"))

    # Python: check for hermes_otel import
    for f in py_files:
        try:
            content = f.read_text()
        except Exception:
            continue
        if "from hermes_otel import" in content or "import hermes_otel" in content:
            satisfied = True
            indicators.append(f"hermes_otel_py: used in {f.relative_to(source_dir)}")
            break

    # Node: check for hermes-otel require
    if not satisfied:
        for f in js_files:
            try:
                content = f.read_text()
            except Exception:
                continue
            if "hermes-otel" in content or "setupObservability" in content:
                satisfied = True
                indicators.append(f"hermes_otel_js: used in {f.relative_to(source_dir)}")
                break

    if not satisfied:
        indicators.append("hermes_otel: NOT USED — consider using the one-line template")
        indicators.append("  → observability-standards/templates/python/hermes_otel.py (Python)")
        indicators.append("  → observability-standards/templates/node/hermes-otel.js (Node/Express)")

    return {
        "check": "hermes_otel_usage",
        "satisfied": satisfied,  # Advisory — not using the template is not a failure
        "indicators": indicators,
    }


def run_checks(source_dir: Path, level: str = "L1") -> dict:
    """Run all observability checks at the specified level."""
    checks = [
        check_structured_logging(source_dir),
        check_health_endpoints(source_dir, level),
        check_metrics_endpoint(source_dir, level),
        check_alert_definitions(source_dir, level),
    ]

    if level in ("L2",):
        checks.append(check_trace_propagation(source_dir))
        checks.append(check_otel_sdk(source_dir))

    if level in ("L2",):
        checks.append(check_hermes_otel_usage(source_dir))

    satisfied_count = sum(1 for c in checks if c["satisfied"])
    # hermes_otel_usage is advisory — do not count against verdict
    hard_checks = [c for c in checks if c["check"] != "hermes_otel_usage"]
    hard_satisfied = sum(1 for c in hard_checks if c["satisfied"])
    hard_total = len(hard_checks)
    hard_unsatisfied = [c["check"] for c in hard_checks if not c["satisfied"]]

    return {
        "tool": "observability_enforcer",
        "source_dir": str(source_dir),
        "level": level,
        "checks_run": len(checks),
        "checks_satisfied": satisfied_count,
        "checks_unsatisfied": len(checks) - satisfied_count,
        "unsatisfied_checks": hard_unsatisfied,
        "verdict": "SATISFIED" if hard_satisfied == hard_total else "UNSATISFIED",
        "checks": checks,
        "next": "proceed" if hard_satisfied == hard_total else f"fix unsatisfied checks: {', '.join(hard_unsatisfied)}",
    }


if __name__ == "__main__":
    json_out = "--json" in sys.argv
    source_dir = None
    level = "L1"

    for arg in sys.argv[1:]:
        if arg.startswith("--source-dir="):
            source_dir = Path(arg.split("=", 1)[1])
        elif arg.startswith("--level="):
            level = arg.split("=", 1)[1].upper()
        elif arg == "--json":
            json_out = True

    if source_dir is None:
        print("Usage: observability_enforcer.py --source-dir <path> [--level L0|L1|L2] [--json]", file=sys.stderr)
        sys.exit(2)

    if not source_dir.exists():
        result = {"verdict": "ERROR", "error": f"source directory not found: {source_dir}"}
        print(json.dumps(result, indent=2))
        sys.exit(2)

    report = run_checks(source_dir, level)

    if json_out:
        print(json.dumps(report, indent=2))
    else:
        print(f"Observability Enforcer — Level {level}")
        print(f"  Source: {report['source_dir']}")
        print(f"  Checks: {report['checks_satisfied']}/{report['checks_run']} satisfied")
        for c in report["checks"]:
            status = "✓" if c["satisfied"] else "✗"
            print(f"    {status} {c['check']}")
            for ind in c.get("indicators", []):
                print(f"       {ind}")
        print(f"  Verdict: {report['verdict']}")
        if report["verdict"] == "UNSATISFIED":
            print(f"  Next: {report['next']}")

    sys.exit(0 if report["verdict"] == "SATISFIED" else 1)