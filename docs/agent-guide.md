# Agent runbook — RuView bench (D:\Ruview_v1)

One page for any agent working in this repo. Standing rules live in
`AGENTS.md` (auto-loaded); this file adds the *how* for the recurring flows.

## 0. Golden commands

| Goal | Command |
|---|---|
| Full test suite | `cd app; uv run python -m unittest discover -s tests` (145 expected; set `$env:QT_QPA_PLATFORM="offscreen"` for headless) |
| Fresh-clone portability verify | `powershell -ExecutionPolicy Bypass -File .\tools\verify_clone.ps1` (add `-Server` to also build the Rust server — slow) |
| Refresh the packaged fork | (obsolete - the patched tree now ships in the repo; edit `vendor/ruview-src/` directly, rebuild, commit) |
| Start server / demo | `.\tools\start_server.ps1 [-Lan]` / `.\tools\start_demo.ps1` (stop with `-Stop`) |
| Desktop app | `cd app; uv run python -m ruview_vitals --port COM11 --baud 115200` |
| Replay screenshot | `$env:QT_QPA_PLATFORM="offscreen"`; `uv run python -m ruview_vitals --replay ..\fixtures\com11_still.bin --view ld6002 --speed 8 --capture-at 9 --screenshot out.png` |
| Serial captures | `fixtures\comcapture.ps1` (COM11), `tools\capture\capture_com9.py` (COM9) |

## 1. How the upstream RuView dependency is packaged

- The **pre-patched server tree ships inside this repo** at `vendor/ruview-src`
  (~42 MB committed): the `v2` cargo workspace (all member crates +
  `Cargo.lock` + `v2/vendor/security` patched deps + the `worldgraph` crates),
  `vendor/rufield` (the only path dep outside v2), `ui/` (observatory + pages),
  `docker/wifi-densepose-v1.rvf` (13 KB model), and the **patched S3 firmware
  sources** `firmware/esp32-csi-node/` (with `MMWAVE_TYPE_LD2450=3`,
  `led_gpio` NVS key, provision flags).
- Line endings: committed files are stored LF and checked out per your
  `core.autocrlf` — irrelevant now, because nothing is ever patched at clone
  time. No `git apply`, no submodules, no fork branch dependency.
- `setup.ps1` only marker-checks the tree (`v2\Cargo.toml`, `ui\observatory.html`,
  model file, `MMWAVE_TYPE_LD2450` in `mmwave_sensor.h`, ...).
- Build needs only crates.io (lockfile-pinned). S3 firmware rebuild
  (`tools/build_s3_16mb.ps1`) re-fetches ESP-IDF `managed_components` from the
  component registry (they are not committed — 81 MB).
- `docs/ruview/upstream-fused-mmwave-and-live-ws.patch` (vs upstream `3686bc7`)
  stays as provenance only — never apply it by hand.
- Our fork `beastbroak30/RuView` branch `ruview-vitals` @ `4e2fc31` mirrors the
  same changes upstream-side; the un-pruned local clone is kept at
  `vendor/ruview-src.orig/` (git-ignored).

## 2. Editing upstream code (the correct loop)

1. Edit `vendor/ruview-src/` directly — it is a tracked, committed tree now.
2. Rebuild: `cargo build --release -p wifi-densepose-sensing-server` in
   `vendor/ruview-src/v2`.
3. Commit the changed files in the main repo (they ARE the distribution).
4. Optionally mirror the same diff to the fork branch
   (`beastbroak30/RuView`, `ruview-vitals`) and push, if upstream visibility
   matters.
5. `tools/verify_clone.ps1 -Server` proves the fresh-clone experience.

Never hand-edit `docs/ruview/upstream-fused-mmwave-and-live-ws.patch`.

## 3. PowerShell gotchas that cost us hours

- `command > file` in PowerShell writes **UTF-16** — `git apply` then fails with
  "No valid patches in input". Use `cmd /c "git ... > file"`.
- Filenames with `-`/`+` break plain paths — use `Get-Content -LiteralPath`.
- `uv` prints progress on stderr → PowerShell `NativeCommandError` noise. Harmless.
- Rule 6 in AGENTS.md: never `2>&1`, never merge stderr, one small command per call.
- Opening COM9 resets the C3 (DTR/RTS). Never open COM11 while the LD6002 streams.

## 4. Memory

- Long-term memory: `AGENTS.md` (auto-loaded). Append corrections there.
- Legacy agentic-memory JSON: `.agentic-tools-mcp\memories\` (pre-2026-10-27,
  superseded; the MCP indexes nothing for this directory — read files directly).
- basic-memory MCP (`bm_*`) works for cross-project notes; project for this
  repo: check `bm_project(command="list")`.

## 5. Hardware quick facts (verified, do not re-derive)

- LD6002: COM11 via FTDI, **115200 8N1**, TinyFrame BE header / LE payload,
  own ≥1 A AMS1117 rail. LD2450: **256000 8N1** on the C3 node (COM9, VID
  `303a:1001`), sign-magnitude x/speed, offset-binary y.
- Flashing/`idf.py`/`usbipd`/purchases need explicit user approval (rule 2).
