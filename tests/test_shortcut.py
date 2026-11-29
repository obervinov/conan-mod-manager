import sys
import unittest
from pathlib import Path
from unittest import mock

from conan_mm import shortcut, theme


class ShortcutTest(unittest.TestCase):
    def test_no_target_from_source(self):
        with mock.patch.object(shortcut.sys, "frozen", False, create=True):
            self.assertIsNone(shortcut.target())

    def test_places_are_known_folders(self):
        for place in shortcut.PLACES:
            self.assertRegex(shortcut.FOLDERS[place], r"^\{[0-9A-F-]{36}\}$")

    @unittest.skipIf(sys.platform == "win32", "non-Windows behaviour")
    def test_create_off_windows_reports_each_place(self):
        made, failed = shortcut.create(Path("x.exe"))
        self.assertEqual(made, [])
        self.assertEqual([p for p, _ in failed], list(shortcut.PLACES))

    @unittest.skipUnless(sys.platform == "win32", "real Shell COM calls, Windows CI only")
    def test_real_link_in_cyrillic_folder(self):
        """WScript.Shell failed on a localized "OneDrive\\Рабочий стол"; the COM path must not."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "Рабочий стол"
            d.mkdir()
            lnk = d / shortcut.NAME
            shortcut.write_link(str(lnk), Path(sys.executable))
            self.assertTrue(lnk.is_file())
            self.assertEqual(lnk.read_bytes()[:4], b"L\x00\x00\x00")  # .lnk header size 0x4C

    @unittest.skipUnless(sys.platform == "win32", "real Shell COM calls, Windows CI only")
    def test_real_shortcut_on_desktop(self):
        made, failed = shortcut.create(Path(sys.executable), places=("Desktop",))
        self.assertEqual(failed, [])
        lnk = Path(made[0])
        try:
            self.assertTrue(lnk.is_file(), lnk)
        finally:
            lnk.unlink(missing_ok=True)


class PaletteTest(unittest.TestCase):
    def test_both_themes_have_same_keys(self):
        self.assertEqual(set(theme.PALETTE["dark"]), set(theme.PALETTE["light"]))

    def test_icon_assets_exist(self):
        assets = Path(theme.__file__).resolve().parent / "assets"
        self.assertTrue((assets / "icon.ico").stat().st_size > 0)
        self.assertTrue((assets / "icon.png").stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
