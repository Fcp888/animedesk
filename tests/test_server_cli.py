import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from animedesk.cli import main as cli_main
from animedesk.server import create_server
from animedesk.storage import Store


class ServerAndCliTests(unittest.TestCase):
    def test_server_csrf_host_and_crud(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), seed_demo=True)
            server, ctx, url = create_server(store, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                # Bootstrap GET works and sets security headers
                with urllib.request.urlopen(url + "api/bootstrap", timeout=5) as resp:
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertIn("default-src 'self'", resp.headers.get("Content-Security-Policy", ""))
                    boot = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(boot["tracked"]), 2)

                # Mutating POST without CSRF token must be rejected 403
                req = urllib.request.Request(
                    url + "api/tracked",
                    data=json.dumps({"title": "Blocked"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(cm.exception.code, 403)

                # Valid CSRF token succeeds
                req_ok = urllib.request.Request(
                    url + "api/tracked",
                    data=json.dumps({"title": "Added via API", "total": 12, "watched": 1}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-AnimeDesk-Token": ctx.csrf_token},
                    method="POST",
                )
                with urllib.request.urlopen(req_ok, timeout=5) as resp:
                    created = json.loads(resp.read().decode("utf-8"))["item"]
                self.assertEqual(created["title"], "Added via API")

                # Safe remove (local list only)
                req_del = urllib.request.Request(
                    url + "api/tracked/remove",
                    data=json.dumps({"id": created["id"], "remove_cloud": False, "trash_files": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-AnimeDesk-Token": ctx.csrf_token},
                    method="POST",
                )
                with urllib.request.urlopen(req_del, timeout=5) as resp:
                    rm = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(rm["removed_local"])
                self.assertEqual(rm["trashed"], [])

                # Health check and offline sync preview report connection flags
                with urllib.request.urlopen(url + "api/health", timeout=5) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])

                with patch("animedesk.routes.get_token", return_value=""):
                    req_sync = urllib.request.Request(
                        url + "api/sync/preview",
                        data=json.dumps({"strategy": "max_progress"}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-AnimeDesk-Token": ctx.csrf_token},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_sync, timeout=5) as resp:
                        sync_res = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sync_res["connected"], {"bangumi": False, "anilist": False})
                self.assertIn("plan", sync_res)

                # Invalid Host header must be rejected 403
                bad_host_req = urllib.request.Request(
                    url + "api/health",
                    headers={"Host": "evil.example.com"},
                )
                with self.assertRaises(urllib.error.HTTPError) as cm_host:
                    urllib.request.urlopen(bad_host_req, timeout=5)
                self.assertEqual(cm_host.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                store.close()

    def test_tracked_bump_cloud_error_returns_200(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), seed_demo=True)
            server, ctx, url = create_server(store, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                req_create = urllib.request.Request(
                    url + "api/tracked",
                    data=json.dumps({
                        "title": "Cloud Error Test",
                        "total": 12,
                        "watched": 1,
                        "bgm_id": 123,
                        "anilist_id": 456,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-AnimeDesk-Token": ctx.csrf_token},
                    method="POST",
                )
                with urllib.request.urlopen(req_create, timeout=5) as resp:
                    created = json.loads(resp.read().decode("utf-8"))["item"]

                with (
                    patch("animedesk.routes.get_token", return_value="fake-tok"),
                    patch("animedesk.routes.bgm_update_collection", side_effect=RuntimeError("bgm boom")),
                    patch("animedesk.routes.anilist_update_entry") as mock_al,
                ):
                    req_bump = urllib.request.Request(
                        url + "api/tracked/bump",
                        data=json.dumps({"id": created["id"], "sync_cloud": True}).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-AnimeDesk-Token": ctx.csrf_token},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_bump, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        bumped = json.loads(resp.read().decode("utf-8"))

                mock_al.assert_called_once_with("fake-tok", 456, "watching", 2)
                self.assertEqual(bumped["item"]["watched"], 2)
                self.assertEqual(bumped["synced"], ["anilist"])
                self.assertEqual(bumped["cloud_errors"], ["bangumi: bgm boom"])
                self.assertEqual(store.get_tracked(created["id"])["watched"], 2)
            finally:
                server.shutdown()
                server.server_close()
                store.close()

    def test_cli_scan_export_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            lib = root / "lib"
            lib.mkdir()
            (lib / "[Sub] Test Show - 01 [1080p].mkv").write_bytes(b"x")
            (lib / "[Sub] Test Show - 03 [1080p].mkv").write_bytes(b"x")

            out = io.StringIO()
            with redirect_stdout(out):
                rc = cli_main(["--data-dir", str(data_dir), "scan", str(lib), "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(out.getvalue())
            self.assertEqual(parsed["scanned"], 2)
            self.assertEqual(parsed["groups"][0]["missing_episodes"], [2])

            backup = root / "backup.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli_main(["--data-dir", str(data_dir), "export", str(backup)]), 0)
            self.assertTrue(backup.is_file())

    def test_cli_help_includes_examples(self):
        out = io.StringIO()
        with self.assertRaises(SystemExit) as cm:
            with redirect_stdout(out):
                cli_main(["--help"])
        self.assertEqual(cm.exception.code, 0)
        text = out.getvalue()
        self.assertIn("Examples:", text)
        self.assertIn("animedesk serve --port 8765 --no-browser", text)


if __name__ == "__main__":
    unittest.main()
