# Agent runbook — RuView bench (D:\Ruview_v1)

One page for any agent working in this repo. Standing rules live in
`AGENTS.md` (auto-loaded); this file adds the *how* for the recurring flows.

## 0. Golden commands

| Goal | Command |
|---|---|
| Full test suite | `cd app; uv run python -m unittest discover -s tests` (145 expected; set `$env:QT_QPA_PLATFORM="offscreen"` for headless) |
| Fresh-clone portability verify | `powershell -ExecutionPolicy Bypass -File .\tools\verify_clone.ps1` (add `-Server` to also build the Rust server — slow) |
| Refresh the packaged fork | `powershell -ExecutionPolicy Bypass -File .\tools\refresh_fork.ps1 -Push` (then commit `setup.ps1` + `README.md` + the patch in the main repo) |
| Start server / demo | `.\tools\start_server.ps1 [-Lan]` / `.\tools\start_demo.ps1` (stop with `-Stop`) |
| Desktop app | `cd app; uv run python -m ruview_vitals --port COM11 --baud 115200` |
| Replay screenshot | `$env:QT_QPA_PLATFORM="offscreen"`; `uv run python -m ruview_vitals --replay ..\fixtures\com11_still.bin --view ld6002 --speed 8 --capture-at 9 --screenshot out.png` |
| Serial captures | `fixtures\comcapture.ps1` (COM11), `tools\capture\capture_com9.py` (COM9) |

## 1. How the upstream RuView dependency is packaged

- `setup.ps1` clones **`beastbroak30/RuView`, branch `ruview-vitals`**, pinned to
  commit `$pin` (full 40-hex sha near the top of the script), with
  `--filter=blob:none` + `submodule update --init --recursive --depth 1`.
- That branch = upstream `3686bc7` + ONE commit with all bench changes baked in
  (fused vitals persistence, `/api/v1/mmwave`, observatory mmWave HUD,
  `ui/services/mmwave-distance.js`, firmware NVS/`mmwave_type` 3/4, provision.py).
- `docs/ruview/upstream-fused-mmwave-and-live-ws.patch` is regenerated FROM the
  applied `vendor\ruview-src` tree — it is provenance + fallback, never the
  primary source. setup.ps1 verifies via **reverse-apply**.
- Build needs only crates.io (no git deps for this target). Runtime assets:
  `docker\wifi-densepose-v1.rvf` (13 KB) + `ui\` dir.

## 2. Editing upstream code (the correct loop)

1. Edit inside `vendor\ruview-src\` (the applied clone; that tree is truth).
2. Rebuild: `cargo build --release -p wifi-densepose-sensing-server` in
   `vendor\ruview-src\v2`.
3. `tools\refresh_fork.ps1 -Push` — regenerates the patch, bakes it into the
   fork branch, pushes, and updates the `$pin` in `setup.ps1` + `README.md`.
4. Commit the pin bump in the main repo and push.
5. Optionally `tools\verify_clone.ps1` to prove the new pin works from scratch.

Never edit the patch file by hand. Never rely on `.tmp-upstream\` (scratch
clone, ignored, may be stale).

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
