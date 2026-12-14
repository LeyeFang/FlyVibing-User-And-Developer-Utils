"""flyvibing-scaffold — 生成符合 FlyVibing 扩展协议的合规脚手架（零依赖）。

用法:
    flyvibing-scaffold <ext_id> [--name "Display Name"] [--out <parent_dir>]
        [--dir-name <FolderName>] [--caps ops,nodes,ui] [--description "..."]
        [--json] [--force]

退出码: 0 = 成功; 2 = 参数/校验/目标目录冲突错误。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_VALID_CAPS = ("ops", "nodes", "ui")


def to_pascal_case(ext_id: str) -> str:
    """将 snake_case 扩展 id 转为 PascalCase（如 my_sensor -> MySensor）。"""
    return "".join(part.capitalize() for part in ext_id.split("_") if part)


def to_display_name(ext_id: str) -> str:
    """将 snake_case 扩展 id 转为可读显示名（如 my_sensor -> My Sensor）。"""
    return " ".join(part.capitalize() for part in ext_id.split("_") if part)


def parse_caps(raw: str) -> list[str]:
    """解析并校验逗号分隔的能力列表（允许 ops / nodes / ui）。"""
    tokens = [tok.strip().lower() for tok in raw.split(",") if tok.strip()]
    if not tokens:
        raise ValueError("capabilities 不能为空（允许: ops, nodes, ui）")
    bad = [t for t in tokens if t not in _VALID_CAPS]
    if bad:
        raise ValueError(f"非法 capabilities: {bad}（允许: {', '.join(_VALID_CAPS)}）")
    # 去重并保持稳定顺序
    seen: set[str] = set()
    ordered: list[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            ordered.append(tok)
    return ordered


def _render_manifest(
    ext_id: str,
    display_name: str,
    description: str,
    caps: list[str],
) -> str:
    manifest = {
        "id": ext_id,
        "name": display_name,
        "version": "0.1.0",
        "api_version": "1",
        "maturity": "skeleton",
        "description": description,
        "entry": "extension.py:create_extension",
        "capabilities": caps,
        "docs": {
            "summary": description,
            "when_to_use": f"Use when working with {display_name}.",
            "files": ["AGENT.md"],
        },
        "python": {
            "runtime": {
                "mode": "none",
            }
        },
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"


def _render_extension_py(
    ext_id: str,
    display_name: str,
    class_name: str,
    caps: list[str],
) -> str:
    has_ops = "ops" in caps
    has_ui = "ui" in caps
    has_nodes = "nodes" in caps
    base_name = "UIExtensionBase" if has_ui else "ExtensionBase"

    lines: list[str] = [
        f'"""{display_name} extension entry point."""',
        "",
        "from __future__ import annotations",
        "",
    ]

    if has_ui:
        lines.extend([
            "try:",
            "    from imgui_bundle import imgui",
            "except ImportError:",
            "    imgui = None  # type: ignore[assignment]",
            "",
        ])

    lines.extend([
        "try:",
        f"    from Application.Core.Extension.ExtensionBase import {base_name}",
        "except ImportError:",
        f"    class {base_name}:  # type: ignore[no-redef]",
        '        """Standalone fallback when imported outside the engine."""',
        "",
        '        id = ""',
        '        name = ""',
        '        version = "0.1.0"',
        "",
        "        def on_load(self, ctx) -> None:",
        "            pass",
        "",
        "        def on_enable(self) -> None:",
        "            pass",
        "",
        "        def on_disable(self) -> None:",
        "            pass",
        "",
        "        def on_unload(self) -> None:",
        "            pass",
    ])
    if has_ui:
        lines.extend([
            "",
            "        def on_ui_event(self, event: str, name: str) -> None:",
            "            pass",
        ])

    lines.extend([
        "",
        "",
        f"class {class_name}({base_name}):",
        f'    """{display_name} extension."""',
        "",
        f'    id = "{ext_id}"',
        f'    name = "{display_name}"',
        '    version = "0.1.0"',
        "",
        "    def __init__(self) -> None:",
        "        self.ctx = None",
    ])
    if has_ui:
        lines.append("        self._clicks = 0")

    lines.extend([
        "",
        "    def on_load(self, ctx) -> None:",
        "        self.ctx = ctx",
    ])

    if has_ops:
        lines.extend([
            '        if getattr(ctx, "ops", None) is not None:',
            f'            ctx.ops.register("info", self._op_info, summary="{display_name} status")',
        ])

    if has_nodes:
        lines.extend([
            '        if getattr(ctx, "nodes", None) is not None:',
            "            import node_pack",
            "",
            "            ctx.nodes.register_pack(node_pack.register())",
        ])

    if has_ui:
        lines.extend([
            '        if getattr(ctx, "ui", None) is not None:',
            "            ctx.ui.register_window(",
            "                self.name,",
            "                self._draw_panel,",
            "                visible=False,",
            '                close_policy="hide",',
            "            )",
        ])

    lines.extend([
        '        if hasattr(ctx, "log"):',
        '            ctx.log("loaded")',
    ])

    if has_ops:
        lines.extend([
            "",
            "    def _op_info(self, args: dict | None = None) -> dict:",
            "        return {",
            "            \"id\": self.id,",
            "            \"name\": self.name,",
            "            \"version\": self.version,",
            "            \"status\": \"ok\",",
            "        }",
        ])

    if has_ui:
        lines.extend([
            "",
            "    def _draw_panel(self) -> None:",
            "        if imgui is None:",
            "            return",
            f'        imgui.text("{display_name}")',
            "        imgui.separator()",
            f'        imgui.text(f"Extension ID: {ext_id}")',
            '        if imgui.button("Ping"):',
            "            self._clicks += 1",
            '            if self.ctx is not None and hasattr(self.ctx, "log"):',
            '                self.ctx.log(f"ping #{self._clicks}")',
            '        imgui.text(f"Clicks: {self._clicks}")',
            "",
            "    def on_ui_event(self, event: str, name: str) -> None:",
            '        if event == "closed" and self.ctx is not None and hasattr(self.ctx, "log"):',
            '            self.ctx.log(f"window closed: {name}")',
        ])

    lines.extend([
        "",
        "",
        f"def create_extension() -> {class_name}:",
        f"    return {class_name}()",
        "",
    ])
    return "\n".join(lines)


def _render_node_pack_py(ext_id: str, display_name: str) -> str:
    node_type = f"ext.{ext_id}.Echo"
    return f'''"""Node pack for {display_name} ({ext_id})."""

from __future__ import annotations


def eval_echo(node_id, ctx, graph) -> None:
    """Deterministic sample evaluator with first-class dry-run support."""
    inst = graph._canvas.nodes[node_id]
    message = str(inst.props.get("message", ""))
    if getattr(ctx, "dry_run", False):
        ctx.emit_log(node_id, "Echo", "eval", f"message={{message}}")
        return
    if hasattr(ctx, "emit_log"):
        ctx.emit_log(node_id, "Echo", "eval", f"message={{message}}")


def register() -> dict:
    """Return the NodePackRegistry pack definition."""
    return {{
        "id": "{ext_id}",
        "name": "{display_name}",
        "owner": "{ext_id}",
        "signature": "@{ext_id}",
        "nodes": [
            {{
                "type": "{node_type}",
                "label": "{display_name} Echo",
                "category": "{display_name}",
                "color": (0.45, 0.68, 0.88),
                "props_text": "Echo a message to the simulation log.",
                "evaluator": eval_echo,
                "pins": [
                    {{"name": "exec_in", "kind": "exec", "direction": "input"}},
                    {{"name": "exec_out", "kind": "exec", "direction": "output"}},
                    {{
                        "name": "Value",
                        "kind": "data",
                        "direction": "input",
                        "data_type": "variant",
                    }},
                ],
                "fields": [
                    {{
                        "key": "message",
                        "label": "Message",
                        "kind": "text",
                        "default": "hello",
                    }},
                ],
            }}
        ],
        "menu": [("{display_name}", [("{display_name} Echo", "{node_type}")])],
    }}
'''


def _render_agent_md(
    ext_id: str,
    display_name: str,
    description: str,
    caps: list[str],
) -> str:
    sections: list[str] = [
        f"# {display_name} (`{ext_id}`)",
        "",
        description,
        "",
        f"- **Capabilities**: {', '.join(caps)}",
        "- **Entry**: `extension.py:create_extension`",
        "",
    ]
    if "ops" in caps:
        sections.extend([
            "## Ops",
            "",
            f"- `ext.{ext_id}.info`: Return extension metadata and status.",
            "",
        ])
    if "ui" in caps:
        sections.extend([
            "## UI",
            "",
            f"- Panel `{display_name}` (`close_policy=\"hide\"`).",
            "",
        ])
    if "nodes" in caps:
        sections.extend([
            "## Nodes",
            "",
            f"- `ext.{ext_id}.Echo`: Echo a message to the simulation log (dry-run safe).",
            "",
        ])
    sections.extend([
        "## Verification",
        "",
        "```powershell",
        "flyvibing-review . --json",
        f"pytest tests/test_{ext_id}.py -v",
        "```",
        "",
    ])
    return "\n".join(sections)


def _render_todo_md(ext_id: str, display_name: str, caps: list[str]) -> str:
    return "\n".join([
        f"# {display_name} ({ext_id}) — TODO",
        "",
        "- [x] Scaffold extension manifest, entry point, and tests",
        f"- [ ] Implement domain logic for capabilities: {', '.join(caps)}",
        "- [ ] Pass `flyvibing-review . --json` with 0 fails and 0 warns",
        f"- [ ] Expand unit tests in `tests/test_{ext_id}.py`",
        "",
    ])


def _render_test_py(
    ext_id: str,
    display_name: str,
    caps: list[str],
) -> str:
    has_ops = "ops" in caps
    has_ui = "ui" in caps
    has_nodes = "nodes" in caps

    lines: list[str] = [
        f'"""Unit tests for {display_name} ({ext_id})."""',
        "",
        "from __future__ import annotations",
        "",
        "import importlib.util",
        "import json",
        "import pathlib",
        "import sys",
        "from types import SimpleNamespace",
        "",
        "import pytest",
        "",
        "EXT_DIR = pathlib.Path(__file__).resolve().parent.parent",
        "",
        "",
        "def _load_module(name: str, filename: str):",
        "    if str(EXT_DIR) not in sys.path:",
        "        sys.path.insert(0, str(EXT_DIR))",
        "    spec = importlib.util.spec_from_file_location(name, EXT_DIR / filename)",
        "    assert spec is not None and spec.loader is not None",
        "    mod = importlib.util.module_from_spec(spec)",
        "    spec.loader.exec_module(mod)",
        "    return mod",
        "",
        "",
        "def test_manifest_valid() -> None:",
        '    manifest = json.loads((EXT_DIR / "extension.json").read_text(encoding="utf-8"))',
        f'    assert manifest["id"] == "{ext_id}"',
        '    assert str(manifest["api_version"]).startswith("1")',
        f'    assert manifest["capabilities"] == {caps!r}',
        '    assert (EXT_DIR / manifest["entry"].split(":")[0]).is_file()',
        "",
        "",
        "def test_extension_on_load() -> None:",
        f'    ext_mod = _load_module("{ext_id}_extension", "extension.py")',
        "    ext = ext_mod.create_extension()",
        f'    assert ext.id == "{ext_id}"',
        "",
        "    ops_registered: dict = {}",
        "    windows_registered: list = []",
        "    packs_registered: list = []",
        "    logs: list[str] = []",
        "",
        "    ctx = SimpleNamespace(",
        "        ops=SimpleNamespace(register=lambda name, fn, summary='': ops_registered.__setitem__(name, fn)),",
        "        ui=SimpleNamespace(register_window=lambda *a, **kw: windows_registered.append((a, kw))),",
        "        nodes=SimpleNamespace(register_pack=lambda pack: packs_registered.append(pack)),",
        "        log=lambda msg: logs.append(msg),",
        "    )",
        "    ext.on_load(ctx)",
    ]

    if has_ops:
        lines.extend([
            '    assert "info" in ops_registered',
            '    info = ops_registered["info"]({})',
            f'    assert info["id"] == "{ext_id}"',
            '    assert info["status"] == "ok"',
        ])

    if has_ui:
        lines.extend([
            "    assert len(windows_registered) == 1",
            '    assert windows_registered[0][1].get("close_policy") == "hide"',
            '    ext.on_ui_event("closed", ext.name)',
        ])

    if has_nodes:
        lines.extend([
            "    assert len(packs_registered) == 1",
            f'    assert packs_registered[0]["id"] == "{ext_id}"',
        ])

    if has_nodes:
        lines.extend([
            "",
            "",
            "def test_node_pack_dry_run() -> None:",
            f'    np_mod = _load_module("{ext_id}_node_pack", "node_pack.py")',
            "    pack = np_mod.register()",
            f'    assert pack["id"] == "{ext_id}"',
            f'    assert pack["nodes"][0]["type"] == "ext.{ext_id}.Echo"',
            "    logs: list = []",
            "    ctx = SimpleNamespace(dry_run=True, emit_log=lambda *a: logs.append(a))",
            '    graph = SimpleNamespace(_canvas=SimpleNamespace(nodes={1: SimpleNamespace(props={"message": "ping"})}))',
            '    pack["nodes"][0]["evaluator"](1, ctx, graph)',
            "    assert len(logs) == 1",
        ])

    if has_ui:
        lines.extend([
            "",
            "",
            "def test_ui_headless_draw() -> None:",
            '    imgui_bundle = pytest.importorskip("imgui_bundle")',
            "    imgui = imgui_bundle.imgui",
            "    from flyvibing_extension_kit.imgui_headless import headless_imgui",
            "",
            f'    ext_mod = _load_module("{ext_id}_extension", "extension.py")',
            "    ext = ext_mod.create_extension()",
            "",
            "    def _draw_in_window() -> None:",
            '        imgui.begin("ScaffoldTestWindow")',
            "        try:",
            "            ext._draw_panel()",
            "        finally:",
            "            imgui.end()",
            "",
            "    with headless_imgui() as h:",
            "        h.frames([(1280, 720), (0, 0), (1, 1), (1280, 720)], draw=_draw_in_window)",
        ])

    lines.append("")
    return "\n".join(lines)


def scaffold_extension(
    ext_id: str,
    *,
    name: str | None = None,
    out_dir: str | None = None,
    dir_name: str | None = None,
    caps: list[str] | None = None,
    description: str | None = None,
    force: bool = False,
) -> dict:
    """在指定目录生成合规扩展脚手架，返回生成结果摘要字典。"""
    if not _ID_RE.match(ext_id):
        raise ValueError(f"非法扩展 id: {ext_id!r}（要求 ^[a-z][a-z0-9_]*$）")

    resolved_caps = list(caps) if caps is not None else ["ops"]
    bad_caps = [c for c in resolved_caps if c not in _VALID_CAPS]
    if not resolved_caps or bad_caps:
        raise ValueError(f"非法 capabilities: {resolved_caps!r}（允许: {', '.join(_VALID_CAPS)}）")

    display_name = (name or "").strip() or to_display_name(ext_id)
    folder_name = (dir_name or "").strip() or to_pascal_case(ext_id)
    class_name = f"{to_pascal_case(ext_id)}Extension"
    desc = (description or "").strip() or f"{display_name} extension for FlyVibing Engine."

    parent_dir = os.path.abspath(out_dir or os.getcwd())
    target_dir = os.path.join(parent_dir, folder_name)

    if os.path.exists(target_dir) and not force:
        raise FileExistsError(f"目标目录已存在: {target_dir}（使用 --force 覆盖）")

    files_to_write: dict[str, str] = {
        "extension.json": _render_manifest(ext_id, display_name, desc, resolved_caps),
        "extension.py": _render_extension_py(ext_id, display_name, class_name, resolved_caps),
        "AGENT.md": _render_agent_md(ext_id, display_name, desc, resolved_caps),
        "TODO.md": _render_todo_md(ext_id, display_name, resolved_caps),
        f"tests/test_{ext_id}.py": _render_test_py(ext_id, display_name, resolved_caps),
    }
    if "nodes" in resolved_caps:
        files_to_write["node_pack.py"] = _render_node_pack_py(ext_id, display_name)

    os.makedirs(target_dir, exist_ok=True)
    written_files: list[str] = []
    for rel_path, content in files_to_write.items():
        abs_path = os.path.join(target_dir, rel_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        written_files.append(rel_path)

    return {
        "ok": True,
        "id": ext_id,
        "path": target_dir,
        "caps": resolved_caps,
        "files": written_files,
    }


class _ScaffoldArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def _build_parser() -> _ScaffoldArgumentParser:
    parser = _ScaffoldArgumentParser(
        prog="flyvibing-scaffold",
        description="Generate a compliant FlyVibing Engine extension skeleton.",
    )
    parser.add_argument("ext_id", help="Extension ID matching ^[a-z][a-z0-9_]*$")
    parser.add_argument("--name", default=None, help="Human-readable display name")
    parser.add_argument("--out", default=None, help="Parent output directory (default: cwd)")
    parser.add_argument("--dir-name", default=None, help="Folder name (default: PascalCase of ext_id)")
    parser.add_argument("--caps", default="ops", help="Comma-separated capabilities: ops,nodes,ui (default: ops)")
    parser.add_argument("--description", default=None, help="One-line extension description")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Output structured JSON")
    parser.add_argument("--force", action="store_true", help="Overwrite existing target directory")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    raw_args = argv[1:]
    want_json = "--json" in raw_args

    parser = _build_parser()
    try:
        ns = parser.parse_args(raw_args)
    except SystemExit as exc:
        # --help exits with 0
        return int(exc.code) if isinstance(exc.code, int) else 0
    except ValueError as exc:
        if want_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        caps = parse_caps(ns.caps)
        result = scaffold_extension(
            ns.ext_id,
            name=ns.name,
            out_dir=ns.out,
            dir_name=ns.dir_name,
            caps=caps,
            description=ns.description,
            force=ns.force,
        )
    except (ValueError, FileExistsError) as exc:
        if ns.as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2

    if ns.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Scaffolded extension '{result['id']}' at {result['path']}")
        print(f"  caps : {', '.join(result['caps'])}")
        for rel in result["files"]:
            print(f"  file : {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
