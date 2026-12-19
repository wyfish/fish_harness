"""r11 typography parity with Hermes Desktop (CSS type tokens)."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DESKTOP = ROOT / "desktop"


class TypographyParityTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text()
        self.shell = (DESKTOP / "ShellViews.swift").read_text()
        self.views = (DESKTOP / "Views.swift").read_text()
        self.views2 = (DESKTOP / "Views2.swift").read_text()
        self.all_swift = "\n".join(
            p.read_text() for p in sorted(DESKTOP.glob("*.swift"))
        )

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_hermes_type_scale_defined(self):
        # Hermes tokens: body/ui 14, meta/caption 12, composer 15,
        # compact 13, section 14 semibold, display 30 (page title), mono 12.
        for snippet in [
            "static var scale: CGFloat { CGFloat(AppearanceStore.shared.fontScale) }",
            "static var display: Font { Font.system(size: 30 * scale, weight: .semibold) }",
            "static var section: Font { Font.system(size: 14 * scale, weight: .semibold) }",
            "static var body: Font { Font.system(size: 14 * scale) }",
            "static var ui: Font { Font.system(size: 14 * scale) }",
            "static var compact: Font { Font.system(size: 13 * scale) }",
            "static var meta: Font { Font.system(size: 12 * scale) }",
            "static var metaBold: Font { Font.system(size: 12 * scale, weight: .semibold) }",
            "static var composer: Font { Font.system(size: 15 * scale) }",
            "static var mono: Font { Font.system(size: 12 * scale, design: .monospaced) }",
        ]:
            self.assertIn(snippet, self.models, f"missing FishFont token: {snippet}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_no_legacy_macos_small_text_styles(self):
        for legacy in [
            ".font(.caption2)",
            ".font(.caption)",
            ".font(.caption.bold())",
            ".font(.callout)",
            ".font(.headline)",
            ".font(.title2)",
            ".font(.title3)",
            ".font(.body)",
            ".font(.system(size: 9))",
            ".font(.system(size: 10, design: .monospaced))",
            ".font(.system(.caption, design: .monospaced))",
            ".font(.system(.caption2, design: .monospaced))",
        ]:
            self.assertNotIn(legacy, self.all_swift, f"legacy small text style remains: {legacy}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_composer_and_message_body_match_hermes_sizes(self):
        self.assertRegex(
            self.shell,
            r'(?s)TextField\("给 Fish 发消息…".*?\.font\(FishFont\.composer\)',
            msg="composer editor must use 15pt (Hermes --portal-type-composer-size)",
        )
        self.assertIn(".font(FishFont.body)", self.views)
        bubble = self.views[self.views.index("struct MessageBubble"):]
        bubble = bubble[:bubble.index("\n}\n")]
        self.assertIn(".font(FishFont.body)", bubble, "chat message body must be 14pt")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_sidebar_settings_and_titles_use_hermes_scale(self):
        # Sidebar nav rows / settings rows: 14pt UI step; brand 20pt; settings H1 30pt.
        self.assertIn("Text(sidebarTitle(section))", self.shell)
        self.assertRegex(
            self.shell,
            r"Text\(sidebarTitle\(section\)\)\s*\.font\(FishFont\.ui\)",
        )
        self.assertRegex(self.shell, r'Text\("Fish Harness"\)\.font\(\.system\(size: 20, weight: \.semibold\)\)')
        self.assertRegex(self.shell, r'Text\("设置"\)\.font\(FishFont\.display\)')
        self.assertRegex(self.shell, r"Text\(group\.title\)\.font\(FishFont\.section\)")
        self.assertRegex(self.shell, r"Text\(row\.title\)\.font\(FishFont\.ui\)")
        self.assertRegex(self.shell, r"Text\(row\.desc\)\.font\(FishFont\.ui\)")
        # Composer chips stay compact 13pt like Hermes sub-row pills.
        self.assertIn(".font(FishFont.compact)", self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_meta_and_status_bar_are_twelve_point(self):
        status = self.shell[self.shell.index("struct StatusBarView"):]
        status = status[:status.index("// MARK: - Chat")]
        self.assertIn(".font(FishFont.meta)", status)
        # Counts/timestamps/secondary metadata use 12pt meta, not 10pt.
        self.assertGreaterEqual(self.shell.count("FishFont.meta"), 8)


if __name__ == "__main__":
    unittest.main()
