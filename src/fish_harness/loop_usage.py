"""Usage/cost/prompt-snapshot helpers mixin for AgentLoop."""
from __future__ import annotations

import json
import os
import pathlib
import queue
import threading
import time
import uuid
import hashlib
from datetime import datetime, timezone

from .context_runtime import (owner_record, register_compaction,
                              unregister_compaction)
from .context_ledger import ContextFactLedger
from .context_images import prepare_messages_for_provider
from .context_meter import ContextMeter
from .context_retention import index_archive, prune_tree

from .compaction import compact, estimate_tokens, should_compact
from .context import (ContextPolicy, prune_tool_outputs_with_meta,
                      resolve_compaction_budget, resolve_route_policy,
                      resolve_threshold_tokens, split_tail, staged_compact)
from .context_accounting import ContextUsageStore, ContextUsageTracker
from .errors import classify_error
from .context_checkpoint import CompressionLock, ContextCheckpointStore
from .context_resilience import SummaryRouter
from .types import Compact, Interrupt, Message, Shutdown, Steer, UserInput

from .loop_utils import (DEFAULT_CONFIG, _OVERFLOW_MARKERS, _config_int, _config_float, _Interrupted,
                         _run_interruptible, is_context_overflow, _parse_iso)


class LoopUsageMixin:
    def _home(self) -> str:
        home = self.config.get("home")
        return str(home) if home else ""


    def _usage_store(self) -> ContextUsageStore | None:
        home = self._home()
        if not home:
            return None
        return ContextUsageStore(pathlib.Path(home) / "context_usage")


    def _tracker(self, thread) -> ContextUsageTracker:
        store = self._usage_store()
        session_id = getattr(thread, "session_id", None) or ""
        tracker = getattr(thread, "_context_usage_tracker", None)
        if tracker is not None:
            # Pick up out-of-band resets (e.g. inline checkpoint restore) written
            # to the persisted usage store while this thread stayed alive.
            if store is not None and session_id:
                stamp = None
                try:
                    path = store._path(session_id)
                    if path.is_file():
                        stamp = path.stat().st_mtime_ns
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    stamp = None
                known = getattr(thread, "_context_usage_stamp", None)
                if stamp is not None and stamp != known:
                    try:
                        fresh = store.load(session_id)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        fresh = None
                    if fresh is not None:
                        tracker = fresh
                        setattr(thread, "_context_usage_tracker", tracker)
                        setattr(thread, "_context_usage_stamp", stamp)
            return tracker
        tracker = None
        if store is not None and session_id:
            try:
                tracker = store.load(session_id)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                tracker = None
        if tracker is None:
            tracker = ContextUsageTracker(model=str(self.config.get("model") or ""))
        if not tracker.model:
            tracker.model = str(self.config.get("model") or "")
        try:
            setattr(thread, "_context_usage_tracker", tracker)
            if store is not None and session_id:
                path = store._path(session_id)
                if path.is_file():
                    setattr(thread, "_context_usage_stamp", path.stat().st_mtime_ns)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return tracker


    def _persist_usage(self, thread) -> None:
        store = self._usage_store()
        session_id = getattr(thread, "session_id", None) or ""
        if store is None or not session_id:
            return
        try:
            path = store.save(session_id, self._tracker(thread))
            try:
                setattr(thread, "_context_usage_stamp", path.stat().st_mtime_ns)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                pass
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass


    def _record_usage(self, thread, response, estimated_prompt: int) -> bool:
        if not self.config.get("dynamic_token_accounting", True):
            return False
        tracker = self._tracker(thread)
        updated = tracker.update_from_response(getattr(response, "usage", None) or {},
                                               estimated_prompt_tokens=estimated_prompt)
        if updated:
            self._persist_usage(thread)
        return updated


    def _maybe_record_prompt_snapshot(self, thread, rendered: str) -> dict | None:
        import hashlib
        sha = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
        if getattr(thread, "_last_prompt_sha", "") == sha:
            return None
        result = self._record_prompt_snapshot(thread, rendered=rendered)
        try:
            setattr(thread, "_last_prompt_sha", sha)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return result


    def _record_prompt_snapshot(self, thread, rendered: str | None = None) -> dict:
        if rendered is None:
            rendered = self.prompt_builder.render(self.variables)
        import hashlib
        import json as _json
        from .prompt import resolve_variables
        from .prompts import prompt_versions

        sha = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
        versions = prompt_versions()
        sections: list[dict] = []
        builder = getattr(getattr(self.prompt_builder, "_builder", None), "_sections", None) or []
        for section in builder:
            try:
                content = resolve_variables(section.content, self.variables)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                content = section.content
            sections.append({
                "name": section.name,
                "priority": section.priority,
                "chars": len(content),
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            })
        snapshot_path = ""
        if self.config.get("prompt_snapshot_enabled", True):
            home = self._home()
            session_id = getattr(thread, "session_id", None) or ""
            if home and session_id:
                try:
                    directory = pathlib.Path(home) / "prompt_snapshots" / session_id
                    directory.mkdir(parents=True, exist_ok=True)
                    path = directory / f"{sha[:16]}.json"
                    if not path.is_file():
                        payload = {
                            "version": 1,
                            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "session_id": session_id,
                            "model": str(self.config.get("model") or ""),
                            "rendered_sha256": sha,
                            "template_versions": versions,
                            "sections": sections,
                            "rendered_text": rendered,
                        }
                        tmp = path.with_suffix(".json.tmp")
                        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                        try:
                            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                                _json.dump(payload, handle, ensure_ascii=False, indent=2)
                        finally:
                            try:
                                os.chmod(tmp, 0o600)
                            except OSError:
                                pass
                        os.replace(tmp, path)
                    snapshot_path = str(path)
                    try:
                        keep = max(1, int(self.config.get("prompt_snapshot_max_files", 200) or 200))
                        files = sorted(directory.glob("*.json"),
                                       key=lambda p: p.stat().st_mtime, reverse=True)
                        for stale in files[keep:]:
                            stale.unlink()
                    except OSError:
                        pass
                except OSError:
                    snapshot_path = ""
        event = thread.emit_event(
            "prompt_built", rendered_sha256=sha, template_versions=versions,
            snapshot=snapshot_path, chars=len(rendered),
            section_names=[item["name"] for item in sections])
        try:
            setattr(thread, "_last_prompt_sha", sha)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        return {"sha256": sha, "snapshot": snapshot_path, "versions": versions,
                "event": event.seq if event is not None else 0}


    def _budget_guard(self, thread) -> str:
        cfg = self.config
        if not any(cfg.get(key) for key in ("session_budget_usd", "daily_budget_usd", "agent_budgets")):
            return "ok"
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not home or not session_id:
            return "ok"
        from .costs import CostLedger
        ledger = CostLedger(home)
        agent = self._agent_name(thread)
        status = ledger.budget_status(session_id, cfg, agent)
        if status["action"] == "block":
            thread.emit_event("budget_exceeded", scope=status["exceeded_scope"],
                              spend=status["spend"], limits=status["limits"],
                              session_usd=status["session"].get("usd", 0.0))
            return "block"
        if status["action"] == "warn":
            scope = status["warning_scope"]
            warned = getattr(thread, "_budget_warned", None)
            if warned is None:
                warned = set()
                try:
                    setattr(thread, "_budget_warned", warned)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            if scope not in warned:
                warned.add(scope)
                thread.emit_event("budget_warning", scope=scope, spend=status["spend"],
                                  limits=status["limits"])
        return "ok"


    def _agent_name(self, thread) -> str:
        log = getattr(thread, "log", None)
        events = getattr(log, "events", None) or []
        if events and getattr(events[0], "type", "") == "session_created":
            value = events[0].data.get("agent") if isinstance(events[0].data, dict) else ""
            if value:
                return str(value)
        return str(self.config.get("agent") or "")


    def _record_cost(self, thread, response) -> dict | None:
        home = self._home()
        session_id = getattr(thread, "session_id", None) or ""
        if not home or not session_id:
            return None
        usage = getattr(response, "usage", None) or {}
        if not isinstance(usage, dict) or not usage:
            return None
        from .context_accounting import extract_usage
        norm = extract_usage(usage)
        if not (norm["prompt_tokens"] or norm["completion_tokens"] or norm["total_tokens"]):
            return None
        from .costs import CostLedger
        model = str(self.config.get("model") or getattr(self.provider, "model", "") or "")
        result = CostLedger(home).add(session_id, usage, model, self.config,
                                      self._agent_name(thread))
        cost = result["cost"]
        thread.emit_event(
            "cost_update", usd=cost["usd"], priced=bool(cost["priced"]), model=model,
            input_tokens=cost["input_tokens"], output_tokens=cost["output_tokens"],
            cache_read_tokens=cost["cache_read_tokens"],
            cache_write_tokens=cost["cache_write_tokens"],
            session_usd=result["session"].get("usd", 0.0),
            daily_usd=result["daily_usd"])
        return result


    def _housekeeping(self, thread) -> None:
        home = self._home()
        if home:
            session_id = getattr(thread, "session_id", None) or ""
            if session_id:
                try:
                    report = prune_tree(
                        pathlib.Path(home) / "artifacts" / session_id, keep_files=0,
                        max_age_seconds=float(self.config.get("artifact_retention_seconds", 0.0) or 0.0),
                        max_total_bytes=int(self.config.get("artifact_max_total_bytes", 0) or 0))
                    if report.get("removed"):
                        thread.emit_event("artifact_pruned", removed=report.get("removed", 0),
                                          freed_bytes=report.get("freed_bytes", 0))
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            log = getattr(thread, "log", None)
            try:
                warn_bytes = int(self.config.get("session_log_warn_bytes", 0) or 0)
                path = getattr(log, "path", None)
                if warn_bytes > 0 and path is not None and pathlib.Path(path).is_file():
                    size = pathlib.Path(path).stat().st_size
                    if size > warn_bytes and not getattr(thread, "_session_log_large_warned", False):
                        setattr(thread, "_session_log_large_warned", True)
                        thread.emit_event("session_log_large", bytes=size, threshold=warn_bytes)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass


    def _estimate_prompt_tokens(self, thread) -> int:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        prompt_text = self.prompt_builder.render(self.variables)
        schemas = None
        try:
            schemas = self.pipeline.registry.schemas(
                toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            schemas = None
        if self.config.get("context_meter_v2", False):
            try:
                measured = self._measure_meter(
                    history, prompt_text=prompt_text, tools=schemas,
                    session_id=getattr(thread, "session_id", None) or "")
                return int(measured.get("current_tokens") or 0)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            from .context_meter import estimate_dict_tokens, estimate_text_tokens
            schema_tokens = estimate_dict_tokens(schemas) if schemas else 0
            return (estimate_tokens(history) + estimate_text_tokens(prompt_text)
                    + schema_tokens)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            return estimate_tokens(history) + len(prompt_text) // 4


    def _measure_meter(self, history, *, prompt_text: str = "", tools=None,
                       session_id: str = "") -> dict:
        """Run ContextMeter (with incremental fold cache when configured)."""
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        model_name = str(self.config.get("model") or "")
        if self.config.get("context_meter_cache", True) and session_id and self._home():
            from .context_meter import IncrementalMeter
            cache_path = (pathlib.Path(self._home()) / "context_usage"
                          / f"{session_id}.meter.json")
            return IncrementalMeter(self.config).measure(
                history, cache_path=cache_path, prompt_text=prompt_text, tools=tools,
                provider=provider_name, model=model_name)
        meter = ContextMeter(self.config)
        return meter.measure(history, prompt_text=prompt_text, tools=tools,
                             provider=provider_name, model=model_name)


    def _measure_history_tokens(self, history, prompt_text: str = "",
                                tools=None, thread=None) -> int:
        if self.config.get("context_meter_v2", False):
            try:
                measured = self._measure_meter(
                    history, prompt_text=prompt_text, tools=tools,
                    session_id=(getattr(thread, "session_id", None) or "") if thread else "")
                return int(measured.get("current_tokens") or 0)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        return estimate_tokens(history) + len(prompt_text or "") // 4


    def _route_budget(self) -> dict:
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        budget = resolve_compaction_budget(self.config, provider_name,
                                           str(self.config.get("model") or ""))
        if self.config.get("native_compaction") and getattr(
                self.provider, "supports_native_compaction", False):
            # Leave a safety margin so the provider-side native compaction fires
            # before the local trigger while local compaction stays armed.
            margin = _config_int(self.config.get("native_compaction_margin", 8192), 8192)
            if margin > 0:
                budget["threshold_tokens"] = max(32, int(budget.get("threshold_tokens") or 0) - margin)
        return budget


    def _current_tokens(self, thread) -> int:
        estimate = self._estimate_prompt_tokens(thread)
        if not self.config.get("dynamic_token_accounting", True):
            return estimate
        return self._tracker(thread).current_tokens(estimate)


    def _check_context_warning(self, thread) -> None:
        thresholds = self.config.get("context_warning_thresholds") or []
        if not thresholds:
            return
        window = int(self._route_budget().get("context_window") or 0)
        if window <= 0:
            return
        tokens = self._current_tokens(thread)
        ratio = tokens / window
        hit = getattr(thread, "_context_warning_hits", None)
        if hit is None:
            hit = set()
            try:
                setattr(thread, "_context_warning_hits", hit)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                return
        for threshold in thresholds:
            try:
                value = float(threshold)
            except (TypeError, ValueError):
                continue
            if ratio >= value and value not in hit:
                hit.add(value)
                thread.emit_event("context_warning", threshold=value, ratio=round(ratio, 4),
                                  tokens=tokens, context_window=window)


    def _route_signature(self) -> str:
        provider_name = str(self.config.get("provider")
                            or type(self.provider).__name__)
        return f"{provider_name}/{self.config.get('model', '')}"


    def _maybe_model_switch_compact(self, thread):
        signature = self._route_signature()
        previous = getattr(thread, "_last_route_signature", None)
        try:
            setattr(thread, "_last_route_signature", signature)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        if not self.config.get("model_switch_compaction", False):
            return None
        if not previous or previous == signature:
            return None
        log = getattr(thread, "log", None)
        if log is None or not log.messages():
            return None
        provider_name = str(self.config.get("provider") or type(self.provider).__name__)
        budget = resolve_compaction_budget(self.config, provider_name,
                                           str(self.config.get("model") or ""))
        threshold = int(budget.get("threshold_tokens") or 0)
        if self._estimate_prompt_tokens(thread) < threshold:
            return None
        instructions = "model switch compaction for target route capacity"
        if self.config.get("handoff_on_model_switch", False):
            instructions = ("handoff to the target model: preserve goals, decisions, open "
                            "tasks, files/paths, anchors and next steps explicitly")
        return self.do_compact(
            thread, instructions=instructions,
            auto_reason="model_switch")
