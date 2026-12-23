import tempfile
import unittest
from pathlib import Path

from animedesk.sources import filter_schedule, load_schedule_cache, parse_bangumi_data, save_schedule_cache
from animedesk.sync import compute_sync_plan


class SourcesTests(unittest.TestCase):
    def test_parse_excludes_resource_bt_and_unsafe_urls(self):
        raw = {
            "siteMeta": {
                "bangumi": {"title": "Bangumi", "type": "info"},
                "aniList": {"title": "AniList", "type": "info"},
                "bilibili": {"title": "bilibili", "type": "onair", "urlTemplate": "https://www.bilibili.com/bangumi/media/md{{id}}/"},
                "dmhy": {"title": "DMHY", "type": "resource", "urlTemplate": "https://share.dmhy.org/{{id}}"},
                "evil": {"title": "Evil", "type": "onair", "urlTemplate": "javascript:alert({{id}})"},
            },
            "items": [
                {
                    "title": "Hoshi no Yubin",
                    "titleTranslate": {"zh-Hans": ["星尘邮差"], "en": ["Stardust Courier"]},
                    "type": "tv",
                    "begin": "2026-10-02T15:00:00.000Z",
                    "broadcast": "R/2026-10-02T15:00:00.000Z/P7D",
                    "officialSite": "https://example.org/",
                    "sites": [
                        {"site": "bangumi", "id": "501001"},
                        {"site": "aniList", "id": "180001"},
                        {"site": "bilibili", "id": "12345"},
                        {"site": "dmhy", "id": "should-be-excluded"},
                        {"site": "evil", "id": "1"},
                    ],
                }
            ],
        }
        parsed = parse_bangumi_data(raw)
        self.assertEqual(parsed["source"], "bangumi-data")
        item = parsed["items"][0]
        self.assertEqual(item["title"], "星尘邮差")
        self.assertEqual(item["ids"]["bangumi"], 501001)
        self.assertEqual(item["ids"]["anilist"], 180001)
        self.assertEqual(item["weekday"], 5)  # 2026-10-02 23:00 CST is Friday
        self.assertEqual(item["time_cst"], "23:00")
        self.assertEqual(item["season"], "2026-10")
        self.assertEqual(len(item["onair"]), 1)
        self.assertEqual(item["onair"][0]["site"], "bilibili")
        self.assertEqual(item["onair"][0]["url"], "https://www.bilibili.com/bangumi/media/md12345/")

    def test_cache_roundtrip_and_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "schedule.json"
            fallback = load_schedule_cache(cache)
            self.assertEqual(fallback["source"], "demo")

            save_schedule_cache(cache, fallback)
            loaded = load_schedule_cache(cache)
            hits = filter_schedule(loaded, weekday=5, only_onair=True)
            self.assertTrue(len(hits) >= 1)
            self.assertTrue(all(h["weekday"] == 5 for h in hits))


class SyncPlannerTests(unittest.TestCase):
    def test_max_progress_and_local_wins_and_unmapped(self):
        tracked = [
            {"id": "1", "title": "A", "bgm_id": 100, "anilist_id": 200, "watched": 3, "total": 12, "status": "watching"},
            {"id": "2", "title": "B", "bgm_id": 101, "anilist_id": 201, "watched": 12, "total": 12, "status": "completed"},
            {"id": "3", "title": "C", "bgm_id": 0, "anilist_id": 0, "watched": 1, "total": 12, "status": "watching"},
        ]
        bgm = {
            100: {"watched": 5, "status": "watching"},
            101: {"watched": 12, "status": "completed"},
        }
        al = {
            200: {"watched": 4, "status": "watching"},
            201: {"watched": 12, "status": "completed"},
        }
        plan = compute_sync_plan(tracked, bgm, al, strategy="max_progress")
        self.assertEqual(plan[0]["action"], "sync")
        self.assertEqual(plan[0]["target_watched"], 5)
        self.assertEqual(plan[0]["writes"], ["local", "anilist"])
        self.assertEqual(plan[1]["action"], "noop")
        self.assertEqual(plan[2]["action"], "unmapped")

        local_plan = compute_sync_plan(tracked[:1], bgm, al, strategy="local_wins")
        self.assertEqual(local_plan[0]["target_watched"], 3)
        self.assertEqual(local_plan[0]["writes"], ["bangumi", "anilist"])


if __name__ == "__main__":
    unittest.main()
