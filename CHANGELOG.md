# Changelog

All notable toolchain changes are recorded here. Package versions may move
independently; the toolchain release version is stored in `VERSION`.

## 0.9.0 — 2026-12-15

> **Pinned by FlyVibingEngine 1.2.0** (`Utils/Dev/Installer/toolchain.lock.json`).
> Package versions: `engine-editor-mcp 0.9.0`, `flyvibing-extension-kit 0.2.0`, `flyvibing-node-editor 0.2.0`.
> Core op count: **85** (synced with `LiveCommandServer` & `ui_protocol.md §10`).

- **Agent self-building extension P0 loop (`extension-kit 0.2.0` + `extension-dev` skill)**:
  - Added `flyvibing-scaffold` (`scaffold.py`) to generate compliant extension skeletons (`ops` / `nodes` / `ui`) with `AGENT.md`, `TODO.md`, and `headless_imgui()` unit tests.
  - Added `flyvibing-review --json` structured diagnostics (exit codes 0/1/2) plus M8 (`python.runtime`), M9 (`device_aliases`), M10 (`reload`), and C13 (bare `Thread`) checks; skips `.venv*` directories.
  - Added `skills/extension-dev/SKILL.md`, registered `extension.rescan` op, and wired `extension-dev` into `engine-editor-cli setup` and generated agent docs.
- **CLI-first Agent ergonomics (`editor-mcp 0.9.0`)**:
  - Machine-readable `engine-editor-cli ops --json` manifest, data-driven `setup --workspace`, auto-generated MCP tools, and `llms.txt` / `AGENTS.md` docgen pipeline.
  - Added ops `perf.profile`, `perf.phases`, `sim.play lockstep`, `path.roots`, `extension.docs`, `extension.reload`, `extension.rescan`, plus `engine-editor-cli reload --watch`.
  - Synced `docs_content/extdev/*` (`paths_and_macros`, `extension_dependencies`, `example_development` cascading menus, O9 decoupling).
- **Offline node-graph CLI (`node-editor 0.2.0`)**:
  - Added offline `query`, `patch`, and `simulate` CLI commands and `schema` manifest.
- **Benchy ACP evaluation suite (`benchy/`)**:
  - Added `L0`–`L3` ACP benchmark tasks, harness, and comparison reports.

## 0.8.0 — 2026-11-11

> **Released** 2026-11-11 as `dist/releases/v0.8.0/any/FlyVibing-Tools-0.8.0.zip`
> (hash in the sibling `FlyVibing-Tools-0.8.0.zip.sha256` — self-referential, so not copied here).
> Bundled in **FlyVibingEngine 1.1.0** (`FlyVibingEngine-Setup-1.1.0-Windows-x64.exe`).

> **Pinned by FlyVibing Engine 1.1.0** (2026-11-10).
> The engine records the pair in `Utils/Dev/Installer/toolchain.lock.json`;
> `build_installer` warns on mismatch, and
> `Test/Application/Core/test_toolchain_lock.py` fails if the two versions drift.
> Do not bump `VERSION` here without a matching lock-file update on the engine side.

> Engine side: port ledger (`Application/Editor/Services/PortLedger.py`), ops `instance.info` /
> `instance.describe`, startup flags `--purpose/--owner/--tag/--touch/--note` (78 core ops).

- **Port ledger (`engine_editor_mcp/ports.py`)** — every dev instance describes the port it holds
  in `<tmp>/engine_editor_mcp/ports/<port>.json` (schema 1, shared with the engine): `purpose`,
  `owner`, `project`, `touches` (directories it may write), `notes`. Readers distinguish
  `free / editor / occupied / reserved / stale` without psutil; unknown holders fall back to
  `netstat -ano` + `tasklist` for a process name.
- **`engine-editor-cli ports`** — new command: `--start/--end/--all/--timeout`; stdout is structured
  JSON (full ledger entries), stderr a human summary. Run it before launching: reuse an instance
  instead of racing for the same port/project.
- **`launch` self-description + reservation** — `--purpose/--owner/--tag/--touch/--note`; the entry is
  written as `status=starting` *before* the process spawns (so two agents cannot both pick the same
  free port), then the engine rewrites it as `ready` with project/scene/pid/log path.
  `choose_port("auto")` skips reserved ports; a port conflict now names the holder
  (`port 8978 is in use by editor pid 1234 「PIE UI 验证」@agent:x · 工程 UIShowcase · 5m 前`).
- **`engines`** also returns `purpose / owner / project / summary` from the ledger.
- **MCP `engine_launch`** gained one compact `describe={...}` parameter (the lite schema budget stays
  under 4000 chars; the CLI keeps explicit flags).
- **Docs** — `dev/editor_live_protocol.md` §2.2 (ledger format, field semantics, staleness rules,
  `ports` / `launch` / `instance.*` recipes, registering non-editor dev tools);
  `skills/engine-editor/SKILL.md` now starts with `ports` before launching.
- **Guard** — `Test/Application/Editor/test_port_ledger.py` round-trips entries between the engine and
  the tools package (33 checks).
- **Extension interpreter protocol (`ctx.python`)** — manifests may declare
  `{"python": {"mode": "engine|venv|path", "path": "%EXT_DATA%/venv", "requirements": "...",
  "probe": [...]}}`; the engine resolves it (user override → `FVE_EXT_PYTHON_<ID>` → manifest →
  engine interpreter), probes imports in a child process and owns spawned children.
  `extension.python id=<ext> [path=...]` reads or overrides the interpreter at runtime
  (persisted as `editor_state/extensions.json` v2); `extension.list` exposes a `python` block.
- **Reviewer M7 / C12** — manifest `python` structure is validated; hard-coded interpreter paths and
  `Popen(sys.executable, ...)` now FAIL with a pointer to `ctx.python.spawn`.
- `docs_content/extdev/extension_dev_protocol.md` §11.1: manifest reference, mode table, resolution
  order, developer-facing "what you used to do → what to do now" table, checklist.

## 0.7.0 — 2026-11-05

> Engine 1.1 companion release: runtime-UI protocol topic, `hotkeys.list`, and the
> `graph.remove_node` / `graph.unlink` / `console.tail` ops (76 core ops).

- **`dev/runtime_ui_protocol.md` (new topic)** — scene-driven runtime UI: component field tables
  (`UICanvas` / `UIRect` / `UIPanel` / `UILabel` / `UIButton` / `UIToggle` / `UISlider` /
  `UISelect`), layout rules and scale modes (`fit_height` / `fit_width` / `contain` / `stretch`),
  paint order and rect hit-testing, control interactions (toggle / slider drag / segmented /
  stepper / dropdown), button and control actions (`exit` / `close` / `show:` / `hide:` /
  `toggle:`), the UI-event pipeline into `OnUIClick` (and `SetUIVisible` / `GetUIValue`), ESC
  policy, the thread model (logic-thread ECS snapshot → render-thread compile), overlay
  click-through capture over buttons, the editor preview and the `Examples/UIShowcase`
  acceptance checklist.
- **`hotkeys.list`** (76 core ops) — the input hotkey registry, same data the editor's
  `Help ▸ Hot Keys…` panel shows (`{count, scopes, hotkeys[]}`; optional `scope` filter).
  `CATEGORY_ORDER` gained a `hotkeys` group so `docgen` emits it into `references/ops.md`.
- **`example_args()` honours `OpSpec.example`** — hand-written examples are used verbatim
  instead of being synthesized from parameter prose (this had produced a broken copy-paste
  line for `debug.events`). `references/ops.md` regenerated.
- `docs_content/dev/ui_protocol.md`: new §15 (input hotkey registry: data model, the three
  consumers, the fail-fast rules, the migrated bindings) and a `hotkeys.list` row in the §10
  action-contract table.
- Added `debug.events` (Settings ▸ Debug ▸ Terminal event reporting) — 75 core ops.
- Added `graph.remove_node` / `graph.unlink` / `console.tail` to the op registry
  (74 core ops); `references/ops.md` regenerated.
- `extdev/node_development.md` gained §8 “common graph/entity/time pitfalls”: iterative
  graph editing with the new remove ops, `TimeTrigger` edge semantics, per-frame rendering
  state, `entity.add` parenting, editor-vs-GL coordinates, and `console.tail` debugging.
- `rules.md` / `graph_flow.py`: `TimeDelay` removed, `TimeTrigger` documented as
  edge-triggered.
- `dev/ui_protocol.md` §9 (PIE window settings) rewritten for the per-scene-type profile:
  3D/2D keep windowed/borderless/fullscreen + size, **Overlay is locked to borderless
  fullscreen** (no mode/size controls); documents the borderless fill order
  (strip chrome → `SetWindowPos(0,0,screen)`), the click-through hit source (real cursor,
  not `WM_MOUSEMOVE`) and the exported-game `game.json window` fields.
- `dev/runtime_packaging_protocol.md`: run-mode startup order now includes
  `apply_start_preferences` before `GameRuntime.init()`, and §3 documents the `window`
  schema + overlay → borderless rule.

## 0.6.1 (2026-11-01)

Toolchain release aligned with FlyVibingEngine 1.0.4 (unreleased) — tooling-friction fixes.

- **Errors are now machine-readable.** `engine-editor-cli` writes a structured failure
  receipt to **stdout** (`{"ok": false, "error": "unknown_op", "op": ..., "suggest": [...]}`)
  and keeps stderr for human text only, so `2>$null` can no longer hide real errors.
  Exit codes stay 0 / 1 (op or connection failure) / 2 (usage, unknown op).
- **Silenced the startup warning.** Importing the MCP server no longer prints
  `pydantic_settings` `IncompleteFieldDefinitionWarning` on every CLI call.
- **Copy-pasteable examples.** `help <op>` shows real examples (`graph.link`,
  `graph.unlink`, `graph.remove_node`, `entity.transform`, `entity.add`, `scene.switch`,
  `entity.list`, `debug.events`); JSON placeholders prefer the literal written in the
  parameter docs instead of `{"k":1}`.
- **Coordinates are stated.** `entity.transform` documents editor coordinates (X right /
  Y forward / Z up, degrees) vs the GL order stored in `.scene`.
- **`entity.list with_transform=true`** — positions in one call instead of one
  `entity.get` per entity.
- **`scene.switch reload=true`** — the op never writes to disk; use `reload` (or
  `scene.load`) after editing a `.scene` file by hand.
- **`sim.play` pre-flight** — refuses to start when the graph contains unregistered node
  types (they are not evaluated, so the chain would break silently); `force=true` overrides.
- **`probe` is discoverable** — `ops` now ends with a “non-op channels” section listing every
  CLI subcommand (`capture` / `probe` / `validate` / `launch` / …), and `help probe` /
  `help exitcodes` are first-class topics (also via MCP `engine_help`).
- **Blank frames self-explain** — `probe` re-captures up to 3 times when the engine flags the
  frame as fully transparent (`frame.blank`, `--no-retry` to disable) and prints the reason;
  `capture` reports `blank` too. Verified `capture` and `probe` share one frame (same pixel
  values at the same coordinates).
- **`sim.play auto_fix=true`** — enables the missing extensions behind unregistered node types,
  re-resolves them in the open canvas and then starts PIE. Pre-flight problems now carry
  `owners` + a copy-pasteable `fix` list; `sim.state.forced_unknown_types` keeps `force=true`
  runs visible.
- **Docs** — `dev/scene_format` §2.1 (material ids are session-scoped; `material_path`
  self-healing + `reference_audit`), `extdev/extension_dev_protocol` §3.2 (`close_policy`
  guidance: `hide` for device extensions, `disable` is a trap), and two new skill recipes
  (preflight/auto-fix, white-material diagnosis).
- **Docs** — new topic `dev/scene_format` (`.scene` schema, `links` pin-id vs `graph.link`
  pin names, editor vs GL coordinates, hand-edit workflow) with an engine stub; CLI output
  contract + `probe`/`capture` framing in `dev/editor_live_protocol`; dev-vs-release
  extension loading in `extdev/extension_dev_protocol` §3.1; PATH guidance and the
  `engine-cli.cmd` / `engine-cli.sh` wrappers (shipped in the release zip).

## 0.6.0 (2026-10-31)

Toolchain release aligned with FlyVibingEngine 1.0.2.

- `engine-editor-mcp` 0.6.0, `flyvibing-node-editor` 0.1.1,
  `flyvibing-extension-kit` 0.1.1.
- Added `docs/DEVELOPMENT_GUIDES.md` and `extdev` guides for extension UI, node packs, and
  Example development; extension docs now point to the tools repository as the single source.
- Documented the split distribution contracts: game export is on-demand from scene node
  types and honors `export:false`; the installer uses the mainline
  `Application/Functions/official_extensions.json` allowlist (never local fixtures, never
  dropping official extensions just because they opt out of game export). Both exclude
  `Application/Editor/Config` local state.
- Added community Example injection guidance: user examples live under
  `%APPDATA%/FlyVibingEngine/examples` (or `FVE_EXAMPLES_DIR`) with a
  `provider` signature in `.myproj`, never inside the mainline `Examples/` tree.
- Added extension-contributed Example guidance: `<extension_dir>/Examples/` is
  auto-discovered while the extension is enabled; extra roots use
  `capabilities:["examples"]` + `ctx.examples.register`; no copying into the
  user tree. `flyvibing-review` accepts the new `examples` capability key.
- Added node-pack `signature` guidance (`@Official` / `@ACME`; default
  `@Community`) and Example provider display rules.
- Expanded `ctx.graph` for extensions: owned-node retrieval, create/update/replace/
  remove, link management, and `request_redraw()`; documented ownership restrictions.
- Added `device.save` (71 core ops) for saving a device recording without stopping;
  documented `SaveDeviceData`, pump-before-save, unique tagged file names, and the
  legacy `session.save(scope)` fallback in `dev/device_io_protocol.md`.

## 0.5.0 (2026-10-24)

First zip-based toolchain release.

- Added `scripts/release_tools.py` to build and package all tool wheels into
  `dist/releases/v<version>/any/FlyVibing-Tools-<version>.zip`.
- Added one-click installers inside the zip: `install.cmd` / `install.ps1` for
  Windows and `install.sh` for macOS/Linux.
- `engine-editor-mcp` 0.5.0: lite/full profiles, CLI, skills, `engine_launch`
  and `engines` with automatic port negotiation.
- `flyvibing-node-editor` 0.1.0 and `flyvibing-extension-kit` 0.1.0 are bundled
  at their current independent versions.
