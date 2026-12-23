"""r61: remaining UX optimization — controls, a11y audit, lazy routes, skeletons, undo, offline, perf."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"
ELECTRON = ROOT / "apps" / "desktop" / "electron"


def _sources() -> dict[str, str]:
    files = list(SRC.rglob("*.tsx")) + list(SRC.rglob("*.ts"))
    return {path.relative_to(SRC).as_posix(): path.read_text(encoding="utf-8") for path in files}


class RemainingUxOptimizationTests(unittest.TestCase):
    def test_token_field_and_color_well(self):
        sources = _sources()
        ui = sources["ui.tsx"]
        agents = sources["pages/Agents.tsx"]
        for needle in ["export function TokenField", "export function ColorWell", "export function Skeleton",
                       "export type Notify", "action?:", "role=\"group\"", "token-chip"]:
            self.assertIn(needle, ui, f"ui.tsx missing {needle}")
        self.assertGreaterEqual(agents.count("<TokenField"), 4)
        self.assertIn("<ColorWell", agents)
        self.assertNotIn("技能（逗号分隔）", agents)
        self.assertNotIn("禁用工具（逗号分隔）", agents)

    def test_lazy_routes_skeletons_undo_offline(self):
        sources = _sources()
        app = sources["App.tsx"]
        for needle in ["lazy(", "Suspense", "offline-banner", "backendOffline", "toast-action", "action?.run",
                       "setBackendOffline(true)", "setBackendOffline(false)"]:
            self.assertIn(needle, app, f"App.tsx missing {needle}")
        for name in ["pages/Agents.tsx", "pages/Market.tsx", "pages/Cron.tsx", "App.tsx"]:
            self.assertIn("Skeleton", sources[name], f"{name} missing skeleton")
        self.assertIn("useDeferredValue", sources["App.tsx"])
        self.assertIn("撤销", sources["App.tsx"])
        self.assertIn("label: '撤销'", sources["App.tsx"])

    def test_runtime_a11y_audit_in_smoke(self):
        main = (ELECTRON / "main.mjs").read_text(encoding="utf-8")
        for needle in ["a11yAudit", "a11y", "unnamedButtons", "unlabeledInputs", "tabWithoutState",
                       "dialogWithoutModal", "a11y issues"]:
            self.assertIn(needle, main, f"main.mjs missing a11y audit piece: {needle}")
        self.assertIn("await new Promise((resolve) => setTimeout(resolve, 650))", main)

    def test_css_controls_skeletons_banner_and_content_visibility(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for needle in [".token-field", ".token-chip", ".color-well", ".color-swatch", ".skeleton", ".skeleton-row",
                       ".offline-banner", ".toast-action", "content-visibility: auto", ".field-control",
                       "@keyframes skeleton-pulse"]:
            self.assertIn(needle, css, f"styles.css missing {needle}")

    def test_remaining_accessibility_audit(self):
        sources = _sources()
        joined = "\n".join(sources.values())
        # All key page async states expose status roles, and interactive labels are expanded beyond r60 baseline.
        self.assertGreaterEqual(joined.count("aria-label"), 55)
        self.assertGreaterEqual(joined.count("aria-live"), 7)
        self.assertGreaterEqual(joined.count("htmlFor="), 10)
        self.assertIn('html lang="zh-CN"', (ROOT / "apps" / "desktop" / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
