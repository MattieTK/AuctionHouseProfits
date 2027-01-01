"""Prepare the commodity data for a tagged release or a daily CurseForge build."""
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import sys

import commodities
from publish_curseforge import gh, summary
from release import ROOT, ADDON

DIST = ROOT / "dist"
SEED = "prices.json.gz"
LATEST = "daily-prices.json.gz"
PENDING = "daily-upload-pending.json"


def day(houses):
    oldest = min(h["time"] for h in houses.values())
    return dt.datetime.fromtimestamp(oldest, dt.timezone.utc).strftime("%Y%m%d")


def read_prices(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def prepare(meta, daily, assets):
    tag = meta["tag"]
    if daily:
        if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or "curseforge-receipt.json" not in assets:
            raise ValueError("Daily builds require a published stable version")
        if PENDING in assets:
            raise ValueError(f"Check the previous upload for {tag} before removing {PENDING}")
        previous = LATEST if LATEST in assets else SEED
        gh("release", "download", tag, "--pattern", previous, "--dir", str(DIST), "--clobber")
        baseline = read_prices(DIST / previous)
        today = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
        if day(baseline) >= today:
            summary("This release already has today's prices.")
            return False
        houses = commodities.collect()
        if day(houses) != today:
            raise ValueError("Wait for today's first complete UTC snapshot")
        changed = commodities.changes(baseline, houses)
        if not changed:
            summary("Commodity prices are unchanged.")
            return False
        version = meta["version"] + "." + today
        for file, prefix, suffix in [("Core.lua", 'local VERSION = "', '"'),
                                     (ADDON + ".toc", "## Version: ", "")]:
            path = ROOT / ADDON / file
            original = prefix + meta["version"] + suffix
            text = path.read_text()
            if text.count(original) != 1:
                raise ValueError("Unexpected version in " + file)
            path.write_text(text.replace(original, prefix + version + suffix))
        meta.update(version=version, archive=f"{ADDON}-{version}.zip", daily=True,
                    baseline=hashlib.sha256((DIST / previous).read_bytes()).hexdigest(),
                    oldest=min(h["time"] for h in houses.values()))
        (DIST / "release.json").write_text(json.dumps(meta) + "\n")
        notes = (f"Updated {changed:,} commodity records (asks, supply and estimated sales) "
                 f"since {dt.datetime.strptime(day(baseline), '%Y%m%d').date()}. "
                 f"Uses the same add-on code as {tag}.\n\n")
    else:
        # A resumed tag must build the same bytes even if prices have moved.
        if SEED in assets:
            gh("release", "download", tag, "--pattern", SEED, "--dir", str(DIST), "--clobber")
            houses = read_prices(DIST / SEED)
        elif meta["archive"] in assets:
            raise ValueError("The published release is missing its price snapshot")
        else:
            houses = commodities.collect()
        notes = (DIST / "notes.md").read_text() + "\n"
    lua = commodities.to_lua(houses)
    (ROOT / ADDON / "Commodities.lua").write_text(lua)
    count = sum(len(h["prices"]) for h in houses.values())
    traded = sum(bool(q[2]) for h in houses.values() for q in h["prices"].values())
    date = dt.datetime.strptime(day(houses), "%Y%m%d").date()
    notes += (f"{date} UTC · {count:,} commodity prices across {len(houses)} US and EU auction houses "
              f"from auctionhouse.tk.gg. {traded:,} have estimated sales in the last 24 hours. "
              "Compare profit at the average paid in the 24h market tab. Scan or enter a price to post.\n")
    (DIST / "notes.md").write_text(notes)
    if daily or SEED not in assets:
        data = json.dumps(houses, sort_keys=True, separators=(",", ":")).encode()
        (DIST / (LATEST if daily else SEED)).write_bytes(gzip.compress(data, mtime=0))
    summary(notes)
    return True


def main():
    meta = json.loads((DIST / "release.json").read_text())
    releases = json.loads(gh("api", "--paginate", "--slurp", "repos/{owner}/{repo}/releases"))
    assets = {a["name"] for page in releases for r in page if r["tag_name"] == meta["tag"] for a in r["assets"]}
    built = prepare(meta, "--daily" in sys.argv, assets)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"built={str(built).lower()}\n")


if __name__ == "__main__":
    main()
