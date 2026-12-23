"""r85: side-chat streaming/cancel, desktop_api/cli/loop module split,
broad-except narrowing policy, and i18n foundation."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SD = ROOT / "src" / "fish_harness"
SRC = ROOT / "apps" / "desktop" / "src"
sys.path.insert(0, str(ROOT / "src"))


class ArchitectureSplitTests(unittest.TestCase):
    def test_split_modules_reachable_and_smaller(self):
        from fish_harness import desktop_api, cli, loop
        from fish_harness import (desktop_api_helpers, desktop_api_routes, cli_helpers,
                                  cli_commands, loop_context, loop_compaction, loop_usage,
                                  loop_utils)
        self.assertTrue(desktop_api_helpers.__name__.endswith("desktop_api_helpers"))
        self.assertTrue(desktop_api_routes.__name__.endswith("desktop_api_routes"))
        self.assertTrue(cli_helpers.__name__.endswith("cli_helpers"))
        self.assertTrue(cli_commands.__name__.endswith("cli_commands"))
        self.assertTrue(loop_context.LoopContextMixin and loop_compaction.LoopCompactionMixin
                        and loop_usage.LoopUsageMixin and loop_utils.is_context_overflow)
        for attr in ("dispatch", "_workspaces", "_cron", "run_event_stream", "_sessions",
                     "_doctor", "_librar" + "y", "effective_home", "_TURN_JOBS"):
            self.assertTrue(hasattr(desktop_api, attr), f"desktop_api missing {attr}")
        for attr in ("main", "build_parser", "cmd_skills", "cmd_cron", "cmd_gateway",
                     "cmd_repl", "cmd_run", "_resolve"):
            self.assertTrue(hasattr(cli, attr), f"cli missing {attr}")
        for attr in ("AgentLoop", "DEFAULT_CONFIG", "is_context_overflow"):
            self.assertTrue(hasattr(loop, attr), f"loop missing {attr}")

    def test_entrypoint_line_counts_reduced(self):
        def count(name):
            return len((SD / name).read_text(encoding="utf-8").splitlines())
        self.assertLess(count("desktop_api.py"), 1200)
        self.assertLess(count("cli.py"), 1200)
        self.assertLess(count("loop.py"), 900)
        self.assertGreater(count("desktop_api_routes.py"), 1000)
        self.assertGreater(count("cli_commands.py"), 800)
        self.assertGreater(count("loop_compaction.py"), 400)
        self.assertLessEqual(count("loop_usage.py"), 700)

    def test_existing_source_contract_markers_kept(self):
        api = (SD / "desktop_api.py").read_text(encoding="utf-8")
        for token in ("def run_event_stream", "event: update", "event: done", ": keepalive",
                      '"reviews": wave3._reviews'):
            self.assertIn(token, api)
        block = api[api.index("def _workspaces("):api.index("def _cron(")]
        for token in ('method == "PUT"', "store.rename", 'body.get("name")'):
            self.assertIn(token, block)


class BroadExceptPolicyTests(unittest.TestCase):
    def test_only_annotated_boundaries_keep_broad_except(self):
        files = sorted(SD.rglob("*.py"))
        broad = []
        narrow = 0
        for path in files:
            for num, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if "except Exception" in line:
                    broad.append((path.name, num, line.strip()))
                if re.search(r"except \(OSError, ValueError", line):
                    narrow += 1
        self.assertLessEqual(len(broad), 10, broad[:10])
        for name, num, line in broad:
            self.assertIn("#", line, f"{name}:{num} broad except lacks a rationale comment")
        self.assertGreaterEqual(narrow, 150, "broad excepts were not narrowed")

    def test_narrowed_tuples_compile(self):
        for path in sorted(SD.rglob("*.py")):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")


class SideChatStreamingTests(unittest.TestCase):
    def test_side_chat_streams_with_cancel_and_abort(self):
        panel = (SRC / "RightPanel.tsx").read_text(encoding="utf-8")
        for token in ("startSessionChatStream(sideId, text)", "api.streamRunEvents(jobId, 0",
                      "api.interruptRun(jobId)", "AbortController", "setLiveText",
                      'role="log"', "t('common.stop'", "api.runApproval(jobRef.current",
                      "stopRef.current = true"):
            self.assertIn(token, panel, f"RightPanel missing streaming piece: {token}")
        self.assertNotIn("api.chat(text, { sessionId: sideId })", panel)
        self.assertIn("<Markdown text={message.text}", panel)
        # helpers and i18n modules carry the pure logic
        side = (SRC / "sideChat.ts").read_text(encoding="utf-8")
        for token in ("sideEventText", "isTerminalStatus", "sideReplyText", "sideDeltaText"):
            self.assertIn(token, side)


class I18nTests(unittest.TestCase):
    def test_i18n_foundation_and_language_switch(self):
        i18n = (SRC / "i18n.ts").read_text(encoding="utf-8")
        for token in ("export const MESSAGES", "'zh-CN'", "'en-US'", "export function translate",
                      "export function setLocale", "localeParityGaps", "DEFAULT_LOCALE"):
            self.assertIn(token, i18n)
        settings = (SRC / "pages" / "Settings.tsx").read_text(encoding="utf-8")
        for token in ("useLocale", "settings.language", "changeLocale('en-US')",
                      "changeLocale('zh-CN')", "aria-pressed"):
            self.assertIn(token, settings)
        right = (SRC / "RightPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("t('side.empty'", right)
        self.assertIn("useLocale()", right)
        self.assertTrue((SRC / "useLocale.ts").is_file())


if __name__ == "__main__":
    unittest.main()
