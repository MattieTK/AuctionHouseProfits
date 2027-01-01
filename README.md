# Auction House Profits: WoW Forever add-on

Source for the `AuctionHouseProfits` add-on. The folder players install is
[`AuctionHouseProfits/`](AuctionHouseProfits/README.md), which also has the
player-facing description.

## Layout

| Path | What it is |
| --- | --- |
| `AuctionHouseProfits/` | The add-on, exactly as it ships. TOC load order is authoritative. |
| `AuctionHouseProfits/Snipe.lua`, `SnipePanel.lua` | Vendor sniper: full scan, live checks, one-press buying (protected calls run only from the Buy button or key bindings in `Bindings.xml`). |
| `AuctionHouseProfits/Earnings.lua` | What the add-on has made you, from the per-day ledger in `Data.lua` (`ledger`, kept for good). |
| `AuctionHouseProfits/Libs/SomethingNeedDoing/` | Vendored framework, pinned by `UPSTREAM.json`. Don't edit; update from upstream. |
| `tests/model_test.lua` | Pure math tests. |
| `tests/runtime_test.lua` | Loads the whole add-on against a WoW mock and drives merchant, window, AH tab and price-check flows. |
| `tests/snd_wow.lua` | WoW boundary mock from SomethingNeedDoing v0.5.2, extended in `runtime_test.lua`. |
| `tools/check.sh` | Syntax check, tests, then package. |
| `media/logo.png` | CurseForge project logo (source: `media/logo.svg.html`). |
| `tools/package.py` | Verifies versions and pinned hashes, builds `dist/AuctionHouseProfits-<version>.zip`. |

## Develop

```sh
LUA=/path/to/lua5.1 LUAC=/path/to/luac5.1 sh tools/check.sh
```

To try it in game, copy or symlink `AuctionHouseProfits/` into the WoW: Forever
`Interface/AddOns/` folder and restart the client. A `/reload` isn't enough for a
newly added add-on.

The mock tests prove wiring and math, not rendering, taint or exact layout. Check those in game.

## Release

Releases are automatic from an annotated tag on `main`:

1. Bump `## Version` in the TOC and `VERSION` in `Core.lua`, and add a matching `## x.y.z` section to `CHANGELOG.md`.
2. Merge to `main`, then tag and push:
   ```sh
   git tag -a v0.1.1 -m "Auction House Profits 0.1.1"
   git push origin v0.1.1
   ```
3. **Release addon** runs the tests and builds the zip. It publishes a GitHub Release, then uploads
   the same zip to CurseForge for WoW Forever 1.60.1. `vX.Y.Z-alpha.N` and `-beta.N` tags upload as
   alpha and beta files.

CurseForge project: [Auction House Profits (1801565)](https://authors.curseforge.com/#/projects/1801565/files).
Uploads need `## X-Curse-Project-ID` in the TOC and the `CF_API_TOKEN` repository secret
(CurseForge → Author Settings → API Tokens). If either is missing, the
GitHub Release still publishes and the workflow warns that CurseForge was skipped. After fixing
it, re-run **Release addon** with the same tag.

Each upload lists [Vendor Bulk Buy](https://github.com/MattieTK/VendorBulkBuy) (CurseForge project 1898134)
as a required dependency, so the CurseForge app installs both. It isn't in the TOC, because this add-on loads
and works without it.

A `curseforge-upload-pending.json` asset on a GitHub Release means an upload started but wasn't
confirmed. Check the project's files on CurseForge before deleting that asset and retrying. This
stops a re-run from uploading the same version twice. The upload API only confirms CurseForge
accepted the file; moderation approval shows on the author dashboard.

## Commodity prices

Tagged releases bundle the latest commodity asks, supply, estimated 24-hour sales and volume-weighted prices from auctionhouse.tk.gg. The release keeps the original snapshot in `prices.json.gz` so retries can reproduce the same ZIP. The source checkout contains an empty `Commodities.lua` for offline development.

**Daily commodity prices** runs at 05:43 UTC. It checks out the latest stable release, verifies its tag and CurseForge receipt, and compares all 24 markets with the last uploaded prices. It skips unchanged data and same-day runs. Missing markets, quotes older than three hours and coverage drops over 25% in a market stop the build. A changed snapshot ships to CurseForge with a date suffix on the code version. The job leaves the stable tag and GitHub ZIP intact.

Run the workflow manually with **publish** unchecked to test a build. The latest accepted data and receipt are attached to the stable GitHub release as `daily-prices.json.gz` and `daily-receipt.json`. If `daily-upload-pending.json` is present, check the CurseForge files before retrying. If the upload succeeded, recover the matching snapshot from the workflow artifact before clearing the marker.

Run `python3 -B -m unittest discover -s tests` for offline import and publishing tests.
