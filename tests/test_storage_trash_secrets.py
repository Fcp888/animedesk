import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from animedesk.player import build_mpv_args, open_official_url
from animedesk.secrets import _target, get_token, set_token
from animedesk.storage import Store
from animedesk.trash import _trash_linux, validate_media_target


class StorageTests(unittest.TestCase):
    def test_crud_dedupe_and_token_free_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), seed_demo=False)
            try:
                a = store.upsert_tracked({"title": "Show A", "bgm_id": 42, "watched": 2, "total": 12})
                b = store.upsert_tracked({"title": "Show A Updated", "bgm_id": 42, "watched": 5, "total": 12})
                self.assertEqual(a["id"], b["id"])
                self.assertEqual(len(store.list_tracked()), 1)

                with self.assertRaises(ValueError):
                    store.set_setting("bangumi_access_token", "tok-super-secret-123")

                store.set_setting("mpv_path", "/usr/bin/mpv")
                backup = store.export_backup()
                self.assertNotIn("tok-super-secret-123", str(backup))
                self.assertNotIn("bangumi_access_token", backup["settings"])

                preview = store.import_backup(backup, dry_run=True)
                self.assertEqual(preview["unchanged"], 1)

                store.delete_tracked(a["id"])
                self.assertEqual(len(store.list_tracked()), 0)
                applied = store.import_backup(backup, dry_run=False)
                self.assertEqual(applied["added"], 1)
                self.assertEqual(len(store.list_tracked()), 1)
            finally:
                store.close()


class TrashAndPlayerSafetyTests(unittest.TestCase):
    def test_validate_media_target_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "lib"
            other = Path(tmp) / "outside"
            root.mkdir()
            other.mkdir()
            vid = root / "ep01.mkv"
            vid.write_bytes(b"data")
            txt = root / "notes.txt"
            txt.write_text("hi", encoding="utf-8")
            ext = other / "ep02.mkv"
            ext.write_bytes(b"data")

            self.assertEqual(validate_media_target(str(vid), [str(root)]), vid.resolve())
            with self.assertRaises(ValueError):
                validate_media_target(str(txt), [str(root)])
            with self.assertRaises(ValueError):
                validate_media_target(str(ext), [str(root)])
            with self.assertRaises(ValueError):
                validate_media_target(str(root), [str(root)])

    def test_linux_freedesktop_trash_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trash = root / "trash"
            src = root / "Test Show 01.mkv"
            src.write_bytes(b"abc")
            dest = _trash_linux(src, trash_base=trash)
            self.assertFalse(src.exists())
            self.assertTrue(dest.exists())
            info = (trash / "info" / f"{dest.name}.trashinfo").read_text(encoding="utf-8")
            self.assertIn("[Trash Info]", info)
            self.assertIn("Path=", info)
            self.assertIn("DeletionDate=", info)

    def test_mpv_args_and_url_guard(self):
        args = build_mpv_args("/usr/bin/mpv", Path("/lib/-weird.mkv"), "~~/shaders/a4k.glsl")
        self.assertEqual(args, ["/usr/bin/mpv", "--glsl-shaders=~~/shaders/a4k.glsl", "--", str(Path("/lib/-weird.mkv"))])
        with self.assertRaises(ValueError):
            open_official_url("javascript:alert(1)")
        with self.assertRaises(ValueError):
            open_official_url("file:///etc/passwd")

    def test_secrets_env_override_and_unavailable_error(self):
        self.assertEqual(_target("bangumi"), "animedesk:bangumi")
        with patch.dict("os.environ", {"BANGUMI_ACCESS_TOKEN": "tok-test-env"}):
            self.assertEqual(get_token("bangumi"), "tok-test-env")
        with patch("animedesk.secrets._backend_name", return_value="unavailable"):
            with self.assertRaises(RuntimeError):
                set_token("anilist", "abc")


if __name__ == "__main__":
    unittest.main()
