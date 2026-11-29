import unittest
from pathlib import Path
from unittest import mock

from conan_mm import shortcut, theme


class ShortcutTest(unittest.TestCase):
    def test_paths_go_through_env_not_script(self):
        exe = Path(r"C:\Games\it's mine\ConanModManager.exe")
        argv, env = shortcut.build_command(exe)
        self.assertEqual(argv[0], "powershell.exe")
        self.assertNotIn(str(exe), " ".join(argv))
        self.assertEqual(env["CMM_TARGET"], str(exe))
        self.assertEqual(env["CMM_PLACES"], "Desktop,Programs")
        self.assertTrue(env["CMM_NAME"].endswith(".lnk"))

    def test_no_target_from_source(self):
        with mock.patch.object(shortcut.sys, "frozen", False, create=True):
            self.assertIsNone(shortcut.target())

    def test_create_returns_paths_and_raises_on_error(self):
        ok = mock.Mock(returncode=0, stdout="C:\\a.lnk\r\nC:\\b.lnk\r\n", stderr="")
        with mock.patch.object(shortcut.subprocess, "run", return_value=ok):
            self.assertEqual(shortcut.create(Path("x.exe")), ["C:\\a.lnk", "C:\\b.lnk"])
        bad = mock.Mock(returncode=1, stdout="", stderr="line1\nAccess denied\n")
        with mock.patch.object(shortcut.subprocess, "run", return_value=bad):
            with self.assertRaisesRegex(OSError, "Access denied"):
                shortcut.create(Path("x.exe"))


class PaletteTest(unittest.TestCase):
    def test_both_themes_have_same_keys(self):
        self.assertEqual(set(theme.PALETTE["dark"]), set(theme.PALETTE["light"]))

    def test_icon_assets_exist(self):
        assets = Path(theme.__file__).resolve().parent / "assets"
        self.assertTrue((assets / "icon.ico").stat().st_size > 0)
        self.assertTrue((assets / "icon.png").stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
