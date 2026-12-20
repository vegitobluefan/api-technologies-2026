import unittest
from unittest.mock import Mock

from check_project import snapshot_matches, sync_and_wait


class SnapshotChecks(unittest.TestCase):
    loader = {"companies": 3, "last_sync_at": "2026-01-03T00:00:00Z"}

    def test_requires_fresh_complete_snapshot(self):
        self.assertTrue(snapshot_matches(self.loader, self.loader))
        for update in ({"companies": 2}, {"companies": 4}, {"last_sync_at": None},
                       {"last_sync_at": "2026-01-02T23:59:59Z"}, {"last_sync_at": "bad"}):
            with self.subTest(update=update):
                self.assertFalse(snapshot_matches(self.loader, {**self.loader, **update}))
        empty = dict(self.loader, companies=0)
        self.assertFalse(snapshot_matches(empty, empty))
        self.assertFalse(snapshot_matches(None, self.loader))

    def test_sync_uses_post_sync_count_and_accepts_newer_marker(self):
        previous = dict(self.loader, companies=2)
        fresh = dict(self.loader, ready=True, last_sync_at="2026-01-03T03:00:01+03:00")
        report = Mock(timeout=3)
        report.http.side_effect = [self.loader, fresh]
        self.assertEqual(sync_and_wait(report, previous, 3), (self.loader, fresh))
        self.assertEqual(report.record.call_args.args[0], "OK")
