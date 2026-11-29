import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import browser_launcher
import config_manager
import workspace_app


class TestZaloManager(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        root = Path(self.tmp_dir.name)
        self.patches = [
            patch.object(config_manager, "DATA_DIR", root / "data"),
            patch.object(config_manager, "PROFILES_DIR", root / "data" / "profiles"),
            patch.object(config_manager, "ACCOUNTS_FILE", root / "data" / "accounts.json"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.tmp_dir.cleanup()

    def test_add_load_and_delete_account(self) -> None:
        self.assertEqual(config_manager.load_accounts(), [])

        acc = config_manager.add_account("Zalo 1", "Zalo Cá Nhân", "Nick chính")
        self.assertEqual(acc["id"], "zalo_1")
        self.assertTrue((config_manager.PROFILES_DIR / "zalo_1").exists())

        loaded = config_manager.load_accounts()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["name"], "Zalo Cá Nhân")

        with self.assertRaises(ValueError):
            config_manager.add_account("zalo_1", "Trùng ID", "")

        deleted = config_manager.delete_account("zalo_1")
        self.assertTrue(deleted)
        self.assertEqual(config_manager.load_accounts(), [])
        self.assertFalse((config_manager.PROFILES_DIR / "zalo_1").exists())

    def test_find_browser_executable(self) -> None:
        browser_path = browser_launcher.find_browser_executable()
        self.assertTrue(browser_path.exists())

    def test_extract_unread_count(self) -> None:
        self.assertEqual(workspace_app.extract_unread_count("Zalo"), 0)
        self.assertEqual(workspace_app.extract_unread_count("(4) Zalo Web"), 4)
        self.assertEqual(workspace_app.extract_unread_count("(12) Zalo"), 12)

    def test_add_account_with_custom_platform_url(self) -> None:
        fb = config_manager.add_account("fb_shop", "Facebook Shop", "Page", "www.facebook.com")
        self.assertEqual(fb["url"], "https://www.facebook.com")

        zalo = config_manager.add_account("zalo_default", "Zalo")
        self.assertEqual(zalo["url"], config_manager.DEFAULT_ZALO_URL)

    def test_auto_generate_id_and_update_account(self) -> None:
        acc1 = config_manager.add_account(name="Zalo Cá Nhân", note="Chính")
        self.assertEqual(acc1["id"], "zalo_ca_nhan")

        acc2 = config_manager.add_account(name="Zalo Cá Nhân", note="Phụ")
        self.assertEqual(acc2["id"], "zalo_ca_nhan_2")

        updated = config_manager.update_account(acc1["id"], "Zalo Công Ty", "CSKH")
        self.assertEqual(updated["name"], "Zalo Công Ty")
        self.assertEqual(updated["note"], "CSKH")

    def test_autostart_command_and_registry_mock(self) -> None:
        cmd = config_manager.build_autostart_command()
        self.assertIn("workspace_app.py", cmd)

        with patch("winreg.OpenKey") as mock_open, patch("winreg.SetValueEx") as mock_set:
            mock_open.return_value.__enter__.return_value = object()
            ok = config_manager.set_windows_autostart(True)
            self.assertTrue(ok)
            mock_set.assert_called_once()


if __name__ == "__main__":
    unittest.main()
