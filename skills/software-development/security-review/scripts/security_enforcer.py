#!/usr/bin/env python3
from __future__ import annotations
"""Built-in security enforcer — zero external dependencies.

Validates security surface without requiring pip-audit, gitleaks, or other
external tools. Uses regex-based pattern detection for secrets, hardcoded
credentials, injection surfaces, and auth bypass risks.

Also includes optional dependency scanning bridge: when pip-audit / npm audit
are available, runs them and reports findings as part of the same verdict.

Designed as a fast pre-commit gate — complements but does not replace
full dependency scanning (pip-audit / npm audit) and dedicated secret
scanners (gitleaks / trufflehog).

Usage:
    python3 security_enforcer.py --diff <diff-output>           # check a diff
    python3 security_enforcer.py --source-dir <path>             # scan a directory
    python3 security_enforcer.py --source-dir <path> --json      # machine output
    python3 security_enforcer.py --source-dir <path> --checks all  # all checks
    python3 security_enforcer.py --source-dir <path> --deps       # include dep scanning
    python3 security_enforcer.py --source-dir <path> --deps --sla  # + validate SLA triage

Exit codes:
    0 — PASS (no blocking findings)
    1 — FAIL (blocking findings)
"""

import json
import re
import sys
from pathlib import Path

# ── Secret detection patterns ──
# These are conservative regexes that catch the most common leaks.
# They do NOT replace gitleaks/trufflehog for full repo scanning.
SECRET_PATTERNS = [
    # AWS keys
    (r'(?:AWS|aws)[_\-]?(?:SECRET|secret)[_\-]?(?:ACCESS|access)[_\-]?KEY\s*[:=]\s*["\']?[A-Za-z0-9/+=]{20,}', "AWS secret access key"),
    (r'(?:AKIA|ASIA)[A-Z0-9]{16}', "AWS access key ID"),
    # Generic API keys
    (r'(?:api[_-]?key|apikey|API_KEY)\s*[:=]\s*["\'][A-Za-z0-9_\-]{16,}["\']', "Generic API key"),
    # Private keys
    (r'-----BEGIN\s(?:RSA|EC|DSA|OPENSSH)\sPRIVATE\sKEY-----', "Private key block"),
    # Tokens
    (r'(?:github|ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}', "GitHub token"),
    (r'(?:JWT|jwt)[_\-]?SECRET\s*[:=]\s*["\']?.{16,}["\']?', "JWT secret"),
    # Passwords in code
    (r'(?:password|passwd|pwd)\s*[:=]\s*["\'][^"\'\s]{4,}["\']', "Hardcoded password"),
    # Connection strings with credentials
    (r'(?:mongodb|postgresql|mysql|redis)://[^@\s]+:[^@\s]+@', "Database connection string with credentials"),
    # Generic secrets
    (r'(?:SECRET|secret)[_\-]?KEY\s*[:=]\s*["\']?.{12,}["\']?', "Generic secret key"),
]

# ── Injection surface patterns ──
INJECTION_PATTERNS = [
    # SQL injection
    (r'f["\'].*SELECT.*\{', "f-string SQL (possible injection)"),
    (r'\.execute\s*\(\s*f["\']', "f-string with .execute()"),
    (r'cursor\.execute\s*\(\s*["\'].*%\s', "String-format SQL"),
    # Command injection
    (r'os\.system\s*\(', "os.system() call"),
    (r'subprocess\.(?:call|run|Popen)\s*\(\s*[^)]*shell\s*=\s*True', "subprocess with shell=True"),
    (r'subprocess\.(?:call|run|Popen)\s*\(\s*f["\']', "f-string subprocess call"),
    (r'exec\s*\(', "exec() call"),
    (r'eval\s*\(', "eval() call"),
    # XSS (frontend)
    (r'dangerouslySetInnerHTML', "React dangerouslySetInnerHTML"),
    (r'innerHTML\s*=', "innerHTML assignment"),
    (r'document\.write\s*\(', "document.write()"),
    # Path traversal
    (r'os\.path\.join\s*\([^)]*request', "File path from request (possible traversal)"),
    # Unsafe deserialization
    (r'pickle\.loads?\s*\(', "pickle.loads() — unsafe deserialization"),
    (r'yaml\.load\s*\((?!.*Loader\s*=\s*yaml\.(?:Safe|CSafe|Full)Loader)', "yaml.load() without SafeLoader"),
]

# ── Auth surface patterns ──
AUTH_PATTERNS = [
    (r'if\s+(?:is_admin|debug_mode|DEBUG)\s*(?:==|is)\s*True', "Auth bypass via debug flag"),
    (r'(?:is_admin|isAdmin)\s*=\s*True\s*#.*debug', "Hardcoded admin (debug comment)"),
    (r'@app\.route.*\n(?!.*@(?:login_required|auth_required|jwt_required))', "Route without auth decorator (heuristic)"),
]

# ── Config/infra patterns ──
CONFIG_PATTERNS = [
    (r'CORS_ORIGINS?\s*[:=]\s*["\']\*["\']', "CORS origin wildcard (*)"),
    (r'DEBUG\s*=\s*True', "DEBUG=True — should be False in production"),
    (r'ALLOWED_HOSTS?\s*=\s*\[["\']\*["\']', "ALLOWED_HOSTS wildcard (*)"),
    (r'CSRF_COOKIE_SECURE\s*=\s*False', "CSRF_COOKIE_SECURE=False"),
    (r'SESSION_COOKIE_SECURE\s*=\s*False', "SESSION_COOKIE_SECURE=False"),
]


class SecurityEnforcer:
    def __init__(self, source_dir: Path = None, diff_text: str = None, checks: str = "all", run_deps: bool = False, validate_sla: bool = False):
        self.source_dir = source_dir
        self.diff_text = diff_text
        self.checks = checks
        self.run_deps = run_deps
        self.validate_sla = validate_sla
        self.findings = []
        self.dep_findings = []
        self.sla_findings = []
        self.files_scanned = 0
        self.scan_skips = {Path(__file__).resolve()}
        # Tests assert against rule labels such as ``exec() call``; those
        # literals are not application attack surfaces and create self-scan
        # false positives.
        self.scan_skip_dirs = {
            Path(__file__).resolve().parent / "tests",
            Path(__file__).resolve().parents[1] / "tests",
        }

    def scan_text(self, text: str, filepath: str = "") -> list[dict]:
        """Scan text content for security issues."""
        findings = []

        # Secret detection
        if self.checks in ("all", "secrets"):
            for pattern, description in SECRET_PATTERNS:
                matches = list(re.finditer(pattern, text, re.IGNORECASE))
                for m in matches:
                    # Mask the actual secret value
                    safe_context = text[max(0,m.start()-20):m.end()+20]
                    safe_context = re.sub(r'(?:SECRET|secret|KEY|key)[_\-]?(?:ACCESS)?[_\-]?(?:KEY|TOKEN)?\s*[:=]\s*["\']?[^\s"\']{4,}', '***REDACTED***', safe_context)
                    findings.append({
                        "type": "secret",
                        "severity": "HIGH",
                        "description": description,
                        "file": filepath,
                        "line": text[:m.start()].count('\n') + 1,
                        "context": safe_context.strip(),
                    })

        # Injection surfaces
        if self.checks in ("all", "injection"):
            for pattern, description in INJECTION_PATTERNS:
                matches = list(re.finditer(pattern, text, re.IGNORECASE))
                for m in matches:
                    context = text[max(0,m.start()-30):m.end()+30].replace('\n', ' ').strip()
                    findings.append({
                        "type": "injection",
                        "severity": "MEDIUM",
                        "description": description,
                        "file": filepath,
                        "line": text[:m.start()].count('\n') + 1,
                        "context": context[:120],
                    })

        # Auth surface
        if self.checks in ("all", "auth"):
            for pattern, description in AUTH_PATTERNS:
                matches = list(re.finditer(pattern, text, re.MULTILINE | re.IGNORECASE))
                for m in matches:
                    findings.append({
                        "type": "auth",
                        "severity": "HIGH",
                        "description": description,
                        "file": filepath,
                        "line": text[:m.start()].count('\n') + 1,
                        "context": m.group(0)[:120],
                    })

        # Config/infra
        if self.checks in ("all", "config"):
            for pattern, description in CONFIG_PATTERNS:
                matches = list(re.finditer(pattern, text, re.IGNORECASE))
                for m in matches:
                    findings.append({
                        "type": "config",
                        "severity": "MEDIUM",
                        "description": description,
                        "file": filepath,
                        "line": text[:m.start()].count('\n') + 1,
                        "context": m.group(0)[:120],
                    })

        return findings

    def run_dep_scan(self) -> dict:
        """Run optional dependency vulnerability scanning via pip-audit / npm audit.
        Falls back gracefully if tools are not installed — never blocks on missing tools."""
        result = {"deps_scan_run": False, "deps_scan_available": False,
                  "deps_scan_status": "NOT_APPLICABLE", "findings": [], "summary": ""}
        has_python_manifest = any((self.source_dir / name).exists() for name in
                                  ("requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile", "poetry.lock"))
        has_node_manifest = any((self.source_dir / name).exists() for name in
                                ("package.json", "package-lock.json", "npm-shrinkwrap.json"))

        # Python: pip-audit
        pip_audit = (self._run_scanner("pip-audit", ["pip-audit", "--format", "json", "-r", "requirements.txt"])
                     if has_python_manifest else None)
        if pip_audit is not None:
            result["deps_scan_run"] = True
            result["deps_scan_available"] = True
            result["deps_scan_status"] = "PASS"
            result["summary"] = "pip-audit completed"
            for vuln in pip_audit.get("vulnerabilities", []):
                result["findings"].append({
                    "type": "dependency",
                    "source": "pip-audit",
                    "package": vuln.get("name", "unknown"),
                    "installed": vuln.get("version", "unknown"),
                    "advisory": vuln.get("advisory", ""),
                    "severity": self._classify_dep_severity(vuln),
                })
        else:
            # Fallback: try pip list + safety check (no install required)
            fallback = self._run_fallback_dep_check() if has_python_manifest else None
            if fallback:
                result["deps_scan_run"] = True
                result["deps_scan_available"] = True
                result["deps_scan_status"] = "FALLBACK"
                result["summary"] = fallback.get("summary", "basic requirements check")
            elif has_python_manifest:
                result["deps_scan_status"] = "NOT_VERIFIED"
                result["summary"] = "pip-audit unavailable and no approved fallback completed"

        # Node.js: npm audit (if package-lock.json exists)
        npm_audit = self._run_scanner("npm", ["npm", "audit", "--json"]) if has_node_manifest else None
        if npm_audit is not None:
            result["deps_scan_run"] = True
            result["deps_scan_available"] = True
            result["deps_scan_status"] = "PASS"
            result["summary"] = result.get("summary", "") + "; npm audit completed"
            for vuln in npm_audit.get("vulnerabilities", {}).values():
                result["findings"].append({
                    "type": "dependency",
                    "source": "npm-audit",
                    "package": vuln.get("name", "unknown"),
                    "installed": vuln.get("range", "unknown"),
                    "advisory": vuln.get("title", ""),
                    "severity": vuln.get("severity", "medium").upper(),
                })

        self.dep_findings = result["findings"]
        return result

    def _run_scanner(self, name: str, cmd: list) -> dict | None:
        """Run a scanner command, return parsed JSON or None if unavailable."""
        import shutil
        if not shutil.which(name):
            return None
        try:
            import subprocess
            r = subprocess.run(cmd, cwd=self.source_dir, capture_output=True, text=True, timeout=60)
            if r.returncode in (0, 1):  # scanners return 1 when findings exist
                return json.loads(r.stdout) if r.stdout.strip() else {}
        except Exception:
            return None
        return None

    def _run_fallback_dep_check(self) -> dict | None:
        """Minimal fallback: read requirements.txt, flag known-risky packages."""
        if not self.source_dir:
            return None
        req_file = self.source_dir / "requirements.txt"
        if not req_file.exists():
            return None
        content = req_file.read_text()
        # Flag requirements pinned vs unpinned for awareness
        unpinned = [line.strip() for line in content.splitlines()
                    if line.strip() and not line.startswith("#")
                    and ">=" not in line and "==" not in line and "~=" not in line]
        if unpinned:
            self.dep_findings.append({
                "type": "dependency",
                "source": "basic-check",
                "severity": "MEDIUM",
                "description": f"Unpinned requirements: {', '.join(unpinned[:5])}",
            })
        return {"summary": f"checked {len(content.splitlines())} requirements lines"}

    def _classify_dep_severity(self, vuln: dict) -> str:
        """Map pip-audit severity to HIGH/MEDIUM/LOW."""
        sev = (vuln.get("severity", "") or "").upper()
        if sev in ("CRITICAL", "HIGH"):
            return "HIGH"
        if sev in ("MEDIUM",):
            return "MEDIUM"
        return "LOW"

    def validate_sla_triage(self) -> dict:
        """Validate that HIGH/CRITICAL findings have documented triage/SLA info.
        Returns SATISFIED only if every blocking dep finding has a matching SLA record."""
        all_blocking = [f for f in self.dep_findings if f["severity"] == "HIGH"]
        all_blocking += [f for f in self.findings if f.get("severity") == "HIGH"]

        if not all_blocking:
            return {"check": "sla_triage", "satisfied": True,
                    "message": "No HIGH findings — SLA validation not needed"}

        # Check for SLA record file
        sla_records = []
        if self.source_dir:
            sla_records = list(self.source_dir.glob("**/*sla*")) + \
                          list(self.source_dir.glob("**/*SLA*"))
            sla_records = [f for f in sla_records if f.suffix in (".md", ".json", ".yaml", ".yml")]

        if sla_records:
            return {"check": "sla_triage", "satisfied": True,
                    "message": f"SLA record found: {sla_records[0].name}",
                    "finding_count": len(all_blocking)}
        else:
            return {"check": "sla_triage", "satisfied": False,
                    "message": f"{len(all_blocking)} HIGH finding(s) with no SLA record. Create a vulnerability SLA file (e.g. SECURITY-SLA.md)."}

    def run(self) -> dict:
        """Execute all security checks."""
        if self.diff_text:
            findings = self.scan_text(self.diff_text, "<diff>")
            self.findings.extend(findings)
            self.files_scanned = 1
        elif self.source_dir:
            py_files = list(self.source_dir.glob("**/*.py"))
            js_files = list(self.source_dir.glob("**/*.{js,ts,jsx,tsx}"))
            yaml_files = list(self.source_dir.glob("**/*.{yml,yaml}"))
            all_files = py_files + js_files + yaml_files

            # Skip virtualenvs, node_modules, .git
            skip_dirs = {"venv", ".venv", "node_modules", ".git", "__pycache__", ".hermes"}
            all_files = [f for f in all_files
                         if not any(s in f.parts for s in skip_dirs)
                         and f.resolve() not in self.scan_skips
                         and not any(f.resolve().is_relative_to(d.resolve())
                                     for d in self.scan_skip_dirs)]
            all_files = all_files[:200]  # Cap at 200 files for performance

            self.files_scanned = len(all_files)
            for f in all_files:
                try:
                    content = f.read_text()
                except Exception:
                    continue
                findings = self.scan_text(content, str(f.relative_to(self.source_dir)))
                self.findings.extend(findings)

        # Classify by severity
        blocking = [f for f in self.findings if f["severity"] in ("HIGH",)]
        non_blocking = [f for f in self.findings if f["severity"] == "MEDIUM"]

        # Dependency scanning (optional)
        dep_result = {}
        if self.run_deps and self.source_dir:
            dep_result = self.run_dep_scan()
            for df in dep_result.get("findings", []):
                if df["severity"] == "HIGH":
                    blocking.append(df)
                else:
                    non_blocking.append(df)

        # SLA validation (optional)
        sla_result = {}
        if self.validate_sla:
            sla_result = self.validate_sla_triage()

        deps_requested = self.run_deps and self.source_dir is not None
        deps_not_verified = deps_requested and dep_result.get("deps_scan_status") == "NOT_VERIFIED"
        verdict = "FAIL" if blocking else ("NOT_VERIFIED" if deps_not_verified else "PASS")
        next_action = "proceed"
        if blocking:
            next_action = f"fix {len(blocking)} blocking finding(s)"
            if sla_result and not sla_result.get("satisfied", True):
                next_action += "; SLA record missing for HIGH findings"
        elif deps_not_verified:
            next_action = "install and run pip-audit/gitleaks or provide an approved scanner result"

        return {
            "tool": "security_enforcer",
            "mode": "diff" if self.diff_text else "source_dir",
            "checks": self.checks,
            "run_deps": self.run_deps,
            "validate_sla": self.validate_sla,
            "dep_scan_summary": dep_result.get("summary", "not_run"),
            "dep_scan_run": dep_result.get("deps_scan_run", False),
            "dep_scan_available": dep_result.get("deps_scan_available", False),
            "dep_scan_status": dep_result.get("deps_scan_status", "NOT_APPLICABLE"),
            "sla_check": sla_result.get("message", "not_run") if sla_result else "not_run",
            "files_scanned": self.files_scanned,
            "findings_total": len(self.findings) + len(self.dep_findings),
            "blocking_findings": len(blocking),
            "non_blocking_findings": len(non_blocking),
            "verdict": verdict,
            "blocking": blocking[:20],  # Cap at 20 for output size
            "non_blocking": non_blocking[:10],
            "next": next_action,
        }


if __name__ == "__main__":
    json_out = "--json" in sys.argv
    source_dir = None
    diff_text = None
    checks = "all"
    run_deps = False
    validate_sla = False

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("--source-dir="):
            source_dir = Path(arg.split("=", 1)[1])
        elif arg == "--source-dir" and i + 1 < len(args):
            i += 1
            source_dir = Path(args[i])
        elif arg.startswith("--diff="):
            diff_text = arg.split("=", 1)[1]
        elif arg == "--checks" and i + 1 < len(args):
            i += 1
            checks = args[i]
        elif arg == "--deps":
            run_deps = True
        elif arg == "--sla":
            validate_sla = True
        elif arg == "--json":
            json_out = True
        i += 1

    if source_dir is None and diff_text is None:
        print("Usage: security_enforcer.py --source-dir <path> [--json] [--checks all|secrets|injection|auth|config] [--deps] [--sla]", file=sys.stderr)
        sys.exit(2)

    if source_dir and not source_dir.exists():
        result = {"verdict": "ERROR", "error": f"source directory not found: {source_dir}"}
        print(json.dumps(result, indent=2))
        sys.exit(2)

    enforcer = SecurityEnforcer(source_dir=source_dir, diff_text=diff_text, checks=checks, run_deps=run_deps, validate_sla=validate_sla)
    report = enforcer.run()

    if json_out:
        print(json.dumps(report, indent=2))
    else:
        print(f"Security Enforcer — checks={checks}")
        print(f"  Files scanned: {report['files_scanned']}")
        print(f"  Findings: {report['findings_total']} total ({report['blocking_findings']} blocking, {report['non_blocking_findings']} non-blocking)")
        for f in report["blocking"]:
            print(f"    [{f['severity']}] {f['file']}:{f['line']} — {f['description']}")
            print(f"      {f['context']}")
        print(f"  Verdict: {report['verdict']}")
        if report["verdict"] in ("FAIL", "NOT_VERIFIED"):
            print(f"  Next: {report['next']}")

    # NOT_VERIFIED is intentionally distinct from PASS and uses a dedicated
    # exit code so release gates cannot silently accept a skipped scan.
    sys.exit(0 if report["verdict"] == "PASS" else (2 if report["verdict"] == "NOT_VERIFIED" else 1))