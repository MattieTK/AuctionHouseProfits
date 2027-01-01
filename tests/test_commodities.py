import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import commodities as c
import price_build as build
import publish_curseforge as upload


class Quotes(unittest.TestCase):
    def setUp(self):
        self.h = dict(region="us", grp=2, faction="alliance", key="us-2-111", snapshot=12345000, items=3)
        self.data = dict(house=self.h, t=12345000, f=["listed", "ask", "value24", "flowHours", "vol24"], items=[
            dict(id=1, o=[10, 23, 35, 24, 2]), dict(id=2, o=[5, 50], nc=1), dict(id=3, o=[0, None])])

    def test_extract(self):
        self.assertEqual(c.extract(self.h, self.data, 12350), {"time": 12345, "prices": {"1": [23, 10, 2, 18]}})

    def test_no_sales_is_distinct_from_missing_hours(self):
        for hours, expected in [(24, 0), (23, None)]:
            self.data["items"][0]["o"] = [10, 23, 0, hours, 0]
            quote = c.extract(self.h, self.data, 12350)["prices"]["1"]
            self.assertEqual(quote, [23, 10, expected, None])

    def test_daily_changes_include_demand_but_ignore_timestamps(self):
        before, after = snapshot(100, 5), snapshot(200, 5)
        self.assertEqual(c.changes(before, after), 0)
        after["eu-2-alliance"]["prices"]["117"][2] = 3
        self.assertEqual(c.changes(before, after), 1)

    def test_no_market_wide_coverage(self):
        self.data["items"][0]["o"][3] = 23
        with patch.object(c.time, "time", return_value=12350), self.assertRaisesRegex(ValueError, "coverage"):
            c.collect(lambda path: {"houses": [self.h]} if path == "markets" else self.data)

    def test_bad_data(self):
        for now in (12000, 30000):
            with self.assertRaises(ValueError):
                c.extract(self.h, self.data, now)
        with self.assertRaises(ValueError):
            c.collect(lambda path: {"houses": []})
        for index, value in [(0, 0), (2, None), (2, 1), (4, True), (4, -1)]:
            row = self.data["items"][0]["o"]
            orig, row[index] = row[index], value
            with self.assertRaises(ValueError):
                c.extract(self.h, self.data, 12350)
            row[index] = orig
        for value in (False, 0, -1, "1; error()", 2.5):
            self.data["items"][0]["o"][1] = value
            with self.assertRaises(ValueError):
                c.extract(self.h, self.data, 12350)


def snapshot(stamp, value):
    return {key: dict(time=stamp, prices={"117": [value, 10, 2, 18]}) for key in c.MARKETS}


class Daily(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        addon = self.root / build.ADDON
        addon.mkdir()
        (addon / "Core.lua").write_text('local VERSION = "0.8.0"')
        (addon / "AuctionHouseProfits.toc").write_text("## Version: 0.8.0")
        self.patch(upload, "summary", lambda line: None)
        self.patch(build, "summary", lambda line: None)
        self.patch(build, "ROOT", self.root)
        self.patch(build, "DIST", self.dist)
        self.patch(upload, "ROOT", self.root)
        self.patch(build, "gh", lambda *args: None)
        self.now = int(time.time())
        self.meta = dict(tag="v0.8.0", version="0.8.0", project_id=1801565, release_type="release",
                         game_version="1.60.1", game_version_type=88568)
        self.assets = {build.SEED, "curseforge-receipt.json"}
        self.seed = gzip.compress(json.dumps(snapshot(self.now - 86400, 1)).encode())
        (self.dist / build.SEED).write_bytes(self.seed)

    def patch(self, module, key, value):
        p = patch.object(module, key, value)
        self.addCleanup(p.stop)
        return p.start()

    def test_no_change_and_repeated_day(self):
        with patch.object(c, "collect", return_value=snapshot(self.now, 1)):
            self.assertFalse(build.prepare(self.meta, True, self.assets))
        (self.dist / build.LATEST).write_bytes(gzip.compress(json.dumps(snapshot(self.now, 2)).encode()))
        with patch.object(c, "collect", side_effect=AssertionError):
            self.assertFalse(build.prepare(self.meta, True, self.assets | {build.LATEST}))
        with self.assertRaises(ValueError):
            build.prepare(self.meta, True, self.assets | {build.PENDING})

    def test_frozen_seed(self):
        (self.dist / "notes.md").write_text("Changes\n")
        with patch.object(c, "collect", side_effect=AssertionError):
            self.assertTrue(build.prepare(self.meta, False, self.assets))
        self.assertIn("[117]={1,10,2,18},", (self.root / build.ADDON / "Commodities.lua").read_text())

    def test_changed_and_upload_retry(self):
        with patch.object(c, "collect", return_value=snapshot(self.now, 2)):
            self.assertTrue(build.prepare(self.meta, True, self.assets))
        self.assertTrue(self.meta["version"].endswith(build.day(snapshot(self.now, 2))))
        self.assertIn("Updated 24", (self.dist / "notes.md").read_text())
        (self.dist / self.meta["archive"]).write_bytes(b"zip")
        (self.dist / "SHA256SUMS").write_text(hashlib.sha256(b"zip").hexdigest())
        remote = {build.SEED: self.seed}
        def gh(*args):
            if args[1] == "view":
                return self.meta["tag"] if args[2] == "--json" else json.dumps(list(remote))
            if args[1] == "download":
                (Path(args[-1]) / args[4]).write_bytes(remote[args[4]])
            if args[1] == "upload":
                remote[Path(args[3]).name] = Path(args[3]).read_bytes()
            if args[1] == "delete-asset":
                del remote[args[3]]
        self.patch(upload, "gh", gh)
        versions = [dict(name="1.60.1", gameVersionTypeID=88568, id=12)]
        with patch.dict(os.environ, CF_API_TOKEN="dummy"), patch.object(upload, "request",
                side_effect=[versions, TimeoutError(), versions, {"id": 100}]) as request:
            with self.assertRaises(TimeoutError):
                upload.main()
            self.assertIn(build.PENDING, remote)
            with self.assertRaises(ValueError):
                upload.main()
            del remote[build.PENDING]  # operator verified no file was received
            upload.main()
            self.assertNotIn(build.PENDING, remote)
            self.assertIn(build.LATEST, remote)
            upload.main()
            self.assertEqual(request.call_count, 4)
