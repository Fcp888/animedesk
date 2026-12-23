import tempfile
import unittest
from pathlib import Path

from animedesk.filename_parser import is_junk_path, parse_filename
from animedesk.scanner import scan_root, summarize_library


class ParserTests(unittest.TestCase):
    def test_fansub_bracket_and_crc(self):
        p = parse_filename("[DemoSub] Stardust Courier - 03v2 [1080p HEVC][ABCD1234].mkv")
        self.assertEqual(p.release_group, "DemoSub")
        self.assertEqual(p.series_title, "Stardust Courier")
        self.assertEqual(p.episode, 3)
        self.assertEqual(p.version, 2)
        self.assertEqual(p.resolution, "1080p")
        self.assertEqual(p.codec, "HEVC")
        self.assertEqual(p.crc32, "ABCD1234")
        self.assertEqual(p.kind, "episode")

    def test_sxxexx_and_zh_episode(self):
        s = parse_filename("Skyward.Rail.S02E11.2160p.x265.mkv")
        self.assertEqual(s.series_title, "Skyward Rail")
        self.assertEqual(s.season, 2)
        self.assertEqual(s.episode, 11)

        z = parse_filename("【示例字幕组】星尘邮差 第07话 [1080p].mp4")
        self.assertEqual(z.release_group, "示例字幕组")
        self.assertEqual(z.series_title, "星尘邮差")
        self.assertEqual(z.episode, 7)

    def test_bracket_ep_and_special(self):
        b = parse_filename("[Group] Harbor Atelier [05][1080p].mkv")
        self.assertEqual(b.series_title, "Harbor Atelier")
        self.assertEqual(b.episode, 5)

        sp = parse_filename("[Group] Harbor Atelier OVA 01 [1080p].mkv")
        self.assertEqual(sp.kind, "special")
        self.assertEqual(sp.special_label, "OVA01")
        self.assertEqual(sp.series_title, "Harbor Atelier")

    def test_year_not_treated_as_episode(self):
        m = parse_filename("Winter Astronomy - 2026 [1080p].mkv")
        self.assertIsNone(m.episode)
        self.assertEqual(m.year, 2026)

    def test_junk_filter(self):
        self.assertTrue(is_junk_path(Path("__MACOSX/ep1.mkv")))
        self.assertTrue(is_junk_path(Path("sub/._ep1.mkv")))
        self.assertTrue(is_junk_path(Path(".DS_Store")))
        self.assertTrue(is_junk_path(Path("Thumbs.db")))
        self.assertFalse(is_junk_path(Path("Show/ep01.mkv")))


class ScannerTests(unittest.TestCase):
    def test_scan_groups_gaps_duplicates_and_tracked_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            show = root / "Stardust Courier"
            show.mkdir()
            for name in (
                "[Sub] Stardust Courier - 01 [1080p].mkv",
                "[Sub] Stardust Courier - 03 [1080p].mkv",
                "[Sub2] Stardust Courier - 03 [720p].mp4",
                "._Stardust Courier - 02.mkv",
                "notes.txt",
            ):
                (show / name).write_bytes(b"video-data")
            tracked = [{"id": "t1", "title": "星尘邮差", "title_orig": "Stardust Courier"}]
            files = scan_root(root, tracked)
            self.assertEqual(len(files), 3)
            self.assertTrue(all(f["tracked_id"] == "t1" for f in files))

            groups = summarize_library(files)
            self.assertEqual(len(groups), 1)
            self.assertEqual(groups[0]["missing_episodes"], [2])
            self.assertEqual(groups[0]["duplicate_episodes"], [3])


if __name__ == "__main__":
    unittest.main()
