"""engine-editor-cli — 编辑器实时控制的终端入口（零常驻上下文成本）。

任意终端型 agent 平台（Codex / Copilot / Claude Code / Cursor ...）均可直接调用;
与 MCP 同一 wheel、同一 op 注册表（ops.py）与 socket 客户端（client.py）。

用法:
    engine-editor-cli ops                        # op 目录（按需获取，不常驻）
    engine-editor-cli help <op|topic>            # 单 op 详情 / 主题（cli, mcp, skill, capture）
    engine-editor-cli call <op> k=v ...          # 单 op（值先按 JSON 解析，失败按字符串）
    engine-editor-cli call <op> --json '{...}'   # 完整 args（或 @file.json）
    engine-editor-cli batch ops.json             # 顺序批处理（- = stdin）
    engine-editor-cli exec script.py             # 脚本模式（注入全局 engine 客户端）
    engine-editor-cli validate [--detail full]   # 图干跑校验（阻塞编排）
    engine-editor-cli capture [editor|pie]       # 抓帧落盘（只回路径）
    engine-editor-cli probe [editor|pie] --points 160:120;200:240
                                                 # 像素采样（裸帧 → 指定点 RGBA; 顶左坐标）
    engine-editor-cli setup [--workspace DIR]    # 向任意工作区安装 skill + mcp.json
    engine-editor-cli doc [tools|tool 名]        # 内置文档（索引优先）+ 开发工具索引
    engine-editor-cli launch [--port auto|8977]  # 启动引擎并等待就绪（多实例自动选空闲端口）
    engine-editor-cli engines                   # 扫描 8977..9076，列出运行中的编辑器
    engine-editor-cli ports                     # 端口台账: 谁占了端口 / 目的 / 涉及工程

退出码: 0 成功 / 1 引擎或运行时错误 / 2 用法错误。

多引擎: 每个 agent 先 `launch --port auto`，把返回的 port 填到后续调用
（全局 `--port N` 或环境变量 `MGE_EDITOR_MCP_PORT=N`）；不同 agent 使用不同端口。"
"""

from __future__ import annotations

import argparse
import json
import os
import runpy
import shutil
import sys
import time
from pathlib import Path

from . import __version__
from . import agent_docs
from . import ops as op_registry
from .client import (
    EngineClient,
    EngineError,
    capture_png,
    encode_and_save,
    execute_calls,
    fetch_raw_frame,
    send_raw,
    validate_graph_orchestrate,
)
from . import ports as port_ledger
from .launcher import LaunchError, discover_engines, launch_engine

# 全透明帧（引擎标 blank）自动重抓次数 — 上下文刚建/窗口还没画首帧时能自救。
_PROBE_BLANK_RETRIES = 3

_SKILL_DIR_NAME = "engine-editor"
_SKILL_DIR_NAMES = ("engine-editor", "extension-dev")
_SKILL_TARGETS = {
    "github": ".github/skills",
    "claude": ".claude/skills",
    "agents": ".agents/skills",
}


# ── 输出 / 解析小工具 ──


def _out(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _fail(message: str, code: int = 1, error: str = "error", **extra) -> int:
    """失败回执 — **stdout 写结构化 JSON、stderr 写人读信息**。

    设计缘由 (2026-11-01): 以前所有错误只写 stderr，用户为了闭嘴 pydantic 启动警告
    而统一加 `2>$null`，结果 `unknown op` 这类真错误也被一起丢掉，表现为
    “命令成功、输出为空”。现在 stdout 永远有一份机器可读的失败回执：

         {"ok": false, "error": "unknown_op", "op": "graph.get", "suggest": [...]}

    stderr 仍写人读提示（不重复 JSON），可以安全地丢弃。
    """
    payload: dict = {"schema": "engine-cli/error/v1", "ok": False,
                     "error": error, "detail": message.strip()}
    payload.update(extra)
    _out(payload)
    sys.stderr.write(message.rstrip() + "\n")
    return code


def _coerce(value: str):
    """值解析: 先尝试 JSON（数字/bool/数组/对象/引号字符串），失败按纯字符串。"""
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return value


def _parse_kv(pairs: list[str]) -> dict:
    args: dict = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"参数应为 k=v 形式: {pair!r}")
        key, _, raw = pair.partition("=")
        args[key.strip()] = _coerce(raw)
    return args


def _load_json_arg(raw: str) -> dict:
    if raw.startswith("@"):
        with open(raw[1:], "r", encoding="utf-8") as fh:
            return json.load(fh)
    return json.loads(raw)


def _startup_settings(ns) -> dict:
    """launch 的设置参数: --settings JSON/@file + 重复 --set k=v（后者覆盖）。"""
    settings: dict = {}
    if getattr(ns, "settings", None):
        data = _load_json_arg(ns.settings)
        if not isinstance(data, dict):
            raise ValueError("--settings must be a JSON object")
        settings.update(data)
    for pair in getattr(ns, "set", []) or []:
        if "=" not in pair:
            raise ValueError(f"--set expects KEY=VALUE, got {pair!r}")
        key, raw = pair.split("=", 1)
        settings[key.strip()] = _coerce(raw)
    return settings


def _send_checked(name: str, args: dict) -> dict:
    """发送 op（含 prepare_args 适配；返回结果或 {"error"}）。"""
    result, _payload = send_raw(name, op_registry.prepare_args(name, args), timeout=op_registry.call_timeout(name))
    return result


# ── 子命令 ──


def _json_scalar(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_json_scalar(v) for v in value]
    return None


def _arg_manifest(action) -> dict:
    """argparse action → 稳定参数描述（跳过 help/func 等内部项）。"""
    if isinstance(action, argparse._HelpAction) or action.dest in ("func",):
        return {}
    choices = None
    if action.choices:
        choices = sorted(str(c) for c in action.choices)
    type_name = None
    if action.type is not None:
        type_name = getattr(action.type, "__name__", "custom")
    return {
        "dest": action.dest,
        "flags": list(action.option_strings),
        "required": bool(getattr(action, "required", False)),
        "default": _json_scalar(action.default),
        "choices": choices,
        "type": type_name,
        "nargs": action.nargs if isinstance(action.nargs, (str, int, type(None))) else None,
        "help": getattr(action, "help", "") or "",
    }


def _command_manifest(parser: argparse.ArgumentParser) -> list[dict]:
    sub = next((a for a in parser._actions
                if isinstance(a, argparse._SubParsersAction)), None)
    if sub is None:
        return []
    help_map = {a.dest: (a.help or "") for a in sub._choices_actions}
    by_parser: dict[int, dict] = {}
    order: list[dict] = []
    for name, child in sub.choices.items():
        key = id(child)
        if key not in by_parser:
            item = {
                "name": name,
                "aliases": [],
                "summary": help_map.get(name, ""),
                "args": [_arg_manifest(a) for a in child._actions if _arg_manifest(a)],
            }
            by_parser[key] = item
            order.append(item)
        elif name != by_parser[key]["name"]:
            by_parser[key]["aliases"].append(name)
    return order


def build_manifest(include_internal: bool = False) -> dict:
    """engine-cli/manifest/v1 — CLI + op 的机器可读单一事实源。

    消费方: agent 首次发现、MCP/skill 生成、contract 测试。
    """
    return {
        "schema": "engine-cli/manifest/v1",
        "entrypoint": "engine-editor-cli",
        "version": __version__,
        "invocation": "engine-editor-cli <command> ... | engine-editor-cli call <op> k=v ...",
        "exit_codes": {"0": "success", "1": "runtime/op error", "2": "usage error"},
        "error": {
            "stream": "stdout",
            "schema": "engine-cli/error/v1",
            "fields": ["schema", "ok", "error", "detail"],
        },
        "ops": op_registry.manifest_ops(include_internal=include_internal),
        "commands": _command_manifest(build_parser()),
        "aliases": op_registry.manifest_aliases(),
        "topics": sorted(op_registry.TOPIC_HELP),
    }


def cmd_ops(ns) -> int:
    if getattr(ns, "json", False):
        _out(build_manifest(include_internal=bool(getattr(ns, "include_internal", False))))
        return 0
    print(op_registry.format_ops_list())
    return 0


def cmd_help(ns) -> int:
    topic = (ns.topic or "").strip()
    if topic in op_registry.TOPIC_HELP:
        print(op_registry.TOPIC_HELP[topic])
    else:
        print(op_registry.format_op_help(topic))
    return 0


def cmd_doc(ns) -> int:
    """内置文档只读服务 — 三层消费: 索引 (默认) → 章节索引 → 按节内容。

    宽容解析: `doc` / `doc list` = 全主题两级索引; `doc dev|extdev` = 区索引;
    `doc <topic>` = 单主题章节索引; `doc outline|show|search` 为显式动作;
    `doc tools` / `doc tool <名>` = 引擎仓 Utils/Dev 开发工具索引与用法。
    """
    from . import doclib

    a = (ns.action or "").strip()
    t = (ns.target or "").strip()
    try:
        if a in ("", "list"):
            print(doclib.list_all(t))
        elif a == "tools":
            print(doclib.tool_help(t) if t else doclib.list_tools())
        elif a == "tool":
            print(doclib.tool_help(t) if t else doclib.list_tools())
        elif a == "outline":
            print(doclib.outline(t))
        elif a == "search":
            print(doclib.search(t))
        elif a == "show":
            topic, _, section = t.partition("#")
            print(doclib.show(topic, section))
        elif a in doclib.AREAS and not t:
            print(doclib.list_all(a))
        else:  # `doc dev/x` 或裸主题 → 单主题章节索引
            print(doclib.outline(f"{a}/{t}" if t else a))
    except ValueError as e:
        return _fail(f"doc: {e}", 2)
    return 0


def cmd_call(ns) -> int:
    name, defaults = op_registry.resolve(ns.op)
    if not name:
        near = op_registry.suggest_ops(ns.op)
        hint = ("相近: " + ", ".join(near)) if near else "用 `ops` 看全部目录"
        sys.stderr.write(op_registry.format_op_help(ns.op) + "\n")
        return _fail(
            f"unknown op: {ns.op!r} — {hint}", 2,
            error="unknown_op", op=ns.op, suggest=near,
        )
    try:
        kv = _parse_kv(ns.kv)
        if ns.json:
            kv = {**_load_json_arg(ns.json), **kv}
    except (OSError, ValueError) as e:
        return _fail(f"参数解析失败: {e}", 2, error="bad_args", op=name)
    args = dict(defaults)
    args.update(kv)
    result = _send_checked(name, args)
    unknown = op_registry.unknown_args(name, args)
    if unknown and "error" not in result:
        result = dict(result)
        result["_unknown_args"] = unknown
    result = op_registry.trim_result(name, result, ns.detail)
    _out(result)
    return 1 if "error" in result else 0


def cmd_batch(ns) -> int:
    try:
        if ns.file == "-":
            payload = json.load(sys.stdin)
        else:
            with open(ns.file, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
    except (OSError, ValueError) as e:
        return _fail(f"batch 输入读取失败: {e}", 2, error="bad_input")
    if isinstance(payload, dict):
        payload = payload.get("calls")
    if not isinstance(payload, list) or not payload:
        return _fail("batch 输入应为 [{op, args}, ...]（或 {\"calls\": [...]}）", 2,
                     error="bad_input")
    results = execute_calls(payload, ns.continue_)
    _out({"count": len(results), "results": results})
    return 1 if any("error" in r for r in results) else 0


def cmd_exec(ns) -> int:
    script = ns.script
    if script != "-" and not os.path.isfile(script):
        return _fail(f"script not found: {script}", 2)
    client = EngineClient(timeout=ns.timeout)
    init_globals = {
        "engine": client,
        "EngineError": EngineError,
        "json": json,
        "time": time,
        "ops": op_registry,
    }
    old_argv = sys.argv
    sys.argv = [str(script)] + list(ns.args or [])
    try:
        if script == "-":
            code = sys.stdin.read()
            exec(compile(code, "<stdin>", "exec"), {"__name__": "__main__", **init_globals})
        else:
            runpy.run_path(str(script), run_name="__main__", init_globals=init_globals)
        return 0
    except EngineError as e:
        return _fail(f"engine error: {e}", 1)
    except SystemExit as e:
        return int(e.code or 0)
    except Exception:
        import traceback

        traceback.print_exc()
        return 1
    finally:
        sys.argv = old_argv


def cmd_validate(ns) -> int:
    graph = None
    if ns.graph:
        try:
            graph = _load_json_arg(ns.graph)
        except (OSError, ValueError) as e:
            return _fail(f"--graph 解析失败: {e}", 2)
    dt = ns.dt if ns.dt and ns.dt > 0 else (1.0 / ns.fps if ns.fps and ns.fps > 0 else 0.0)
    result = validate_graph_orchestrate(
        source=ns.source,
        graph=graph,
        frames=ns.frames,
        dt=dt,
        verbose=bool(ns.verbose),
        seed=ns.seed,
        realtime=bool(ns.realtime),
        allow_long=bool(ns.allow_long),
        save_path=ns.save,
        timeout_s=ns.timeout,
    )
    report = result.get("report")
    if isinstance(report, dict):
        result = dict(result)
        result["report"] = op_registry.summarize_report(report) if ns.detail == "summary" else report
    _out(result)
    return 1 if "error" in result else 0


def cmd_capture(ns) -> int:
    try:
        frame = fetch_raw_frame(ns.target, ns.timeout)
        path, png_bytes = encode_and_save(ns.target, frame, frame["payload"])
    except EngineError as e:
        return _fail(f"capture failed: {e}", 1, error="capture_failed", target=ns.target)
    out_path = path
    if ns.out:
        abs_out = os.path.abspath(ns.out)
        os.makedirs(os.path.dirname(abs_out), exist_ok=True)
        shutil.copyfile(path, abs_out)
        out_path = abs_out
    result = {"saved": out_path, "bytes": len(png_bytes), "frames_dir": str(Path(path).parent),
              "blank": bool(frame.get("blank")),
              "window_state": frame.get("window_state") or "unknown"}
    _out(result)
    if result["blank"]:
        hint = "（窗口已最小化 — 还原窗口后重试）" if result["window_state"] == "iconified" else ""
        sys.stderr.write(
            f"capture: 整帧全透明 — 目标窗口可能还没画首帧/被最小化或遮挡{hint}"
            "（PNG 已落盘但无内容）。\n")
    return 0


def cmd_launch(ns) -> int:
    """启动独立编辑器实例并等待握手。"""
    try:
        settings = _startup_settings(ns)
        # `cli --port 8978 launch`（全局端口）与 `launch --port 8978` 都接受；
        # 子命令显式指定优先，否则继承全局 --port。
        launch_port = ns.launch_port
        if (launch_port is None or str(launch_port).strip().lower() in ("", "auto")) \
                and getattr(ns, "port", None) is not None:
            launch_port = ns.port
        result = launch_engine(
            engine_root=ns.engine_root,
            port=launch_port,
            language=ns.language,
            settings=settings,
            timeout_s=ns.timeout,
            purpose=ns.purpose,
            owner=ns.owner,
            tags=ns.tag,
            touches=ns.touch,
            notes=ns.note,
        )
    except ValueError as e:
        return _fail(f"launch: {e}", 2)
    except LaunchError as e:
        try:
            payload = json.loads(str(e))
        except ValueError:
            payload = {"ok": False, "error": str(e)}
        _out(payload)
        return 1
    _out(result)
    return 0


def cmd_engines(ns) -> int:
    """扫描端口频段，列出可响应的编辑器实例。"""
    if ns.start > ns.end:
        return _fail("--start must be <= --end", 2)
    found = discover_engines(ns.start, ns.end, ns.timeout)
    _out({"count": len(found), "engines": found, "range": [ns.start, ns.end]})
    return 0


def cmd_ports(ns) -> int:
    """端口台账 — 列出被占用的端口及其「目的 / 归属 / 涉及工程」。

    用途: 启动前先看这个，决定复用已有实例还是另起一个，避免两个 agent 抢同一端口/工程。
    stdout 是结构化 JSON（含每个端口的完整台账条目），stderr 是人读摘要。
    """
    if ns.start > ns.end:
        return _fail("--start must be <= --end", 2)
    rows = port_ledger.scan(ns.start, ns.end, timeout=ns.timeout, include_free=ns.all)
    busy = [row for row in rows if row["state"] != "free"]
    _out({
        "range": [ns.start, ns.end],
        "count": len(busy),
        "ports": rows,
        "ledger": str(port_ledger.ledger_dir()),
    })
    for row in busy:
        sys.stderr.write(f"  {row['port']}  {row['state']:<9} {row['summary']}\n")
    return 0


def cmd_probe(ns) -> int:
    """像素采样 — 裸帧（零 PNG 编码）→ 指定点 RGBA（顶左坐标系）。

    用途: agent 端无图像通道时的像素级断言（配合 renderer.snapshot）。

    全透明帧（`blank`）没有信息量, 常见于上下文刚建/窗口还没画/被遮挡 ——
    自动重抓最多 `_PROBE_BLANK_RETRIES` 次; 仍全透明则在回执里标 `blank=true`
    并在 stderr 给一句原因提示（--no-retry 关闭重试）。
    """
    attempts = 0
    blank = False
    while True:
        attempts += 1
        try:
            frame = fetch_raw_frame(ns.target, ns.timeout)
        except EngineError as e:
            return _fail(f"probe failed: {e}", 1, error="capture_failed", target=ns.target)
        blank = bool(frame.get("blank"))
        if not blank or ns.no_retry or attempts > _PROBE_BLANK_RETRIES:
            break
        time.sleep(0.15)
    width, height, payload = frame["width"], frame["height"], frame["payload"]
    points: list[tuple[int, int]] = []
    for chunk in ns.points.replace(";", " ").split():
        try:
            x_str, y_str = chunk.split(":")
            points.append((int(x_str), int(y_str)))
        except ValueError:
            return _fail(f"--points 格式错误: {chunk!r}（应为 x:y;x:y, 顶左坐标系）", 2)
    if not points:
        return _fail("--points 为空（示例: --points 160:120;200:240）", 2)
    out_pixels = []
    for x, y in points:
        if not (0 <= x < width and 0 <= y < height):
            out_pixels.append({"x": x, "y": y, "rgba": None, "error": "out of bounds"})
            continue
        idx = ((height - 1 - y) * width + x) * 4   # 裸帧 bottom-up → 顶左坐标换算
        r, g, b, a = payload[idx], payload[idx + 1], payload[idx + 2], payload[idx + 3]
        out_pixels.append({"x": x, "y": y, "rgba": [r, g, b, a]})
    _out({"frame": {"target": ns.target, "width": width, "height": height,
                    "blank": blank, "attempts": attempts},
          "pixels": out_pixels})
    if blank:
        sys.stderr.write(
            f"probe: 整帧全透明（{width}x{height}，重试 {attempts} 次）— 目标窗口可能还没画首帧/"
            f"被最小化或遮挡；{ns.target} 采样的点必须落在视口内"
            f"（尺寸见 renderer.snapshot 的 viewport）。\n")
    return 0


_AGENTS_BEGIN = agent_docs.AGENTS_BEGIN
_AGENTS_END = agent_docs.AGENTS_END
_AGENTS_HEADER = "# Agent Notes"


def _skills_root() -> Path:
    return Path(__file__).resolve().parent / "skills"


def _skill_source(name: str = _SKILL_DIR_NAME) -> Path:
    return _skills_root() / name


def _bundled_skill_names() -> list[str]:
    root = _skills_root()
    names = [name for name in _SKILL_DIR_NAMES if (root / name).is_dir()]
    return names or [_SKILL_DIR_NAME]


def _targets_candidates() -> list[Path]:
    here = Path(__file__).resolve().parent
    return [
        here / "agent_targets.json",
        here.parents[3] / "agent" / "targets.json",
    ]


_FALLBACK_TARGETS = {
    "vscode": {
        "label": "VS Code / GitHub Copilot",
        "detect": [".vscode"],
        "mcp": {"path": ".vscode/mcp.json", "root_key": "servers", "type": "stdio"},
        "skills": [".github/skills"],
        "instructions": "AGENTS.md",
    },
    "claude": {
        "label": "Claude Code",
        "detect": [".claude"],
        "mcp": {"path": ".mcp.json", "root_key": "mcpServers", "type": None},
        "skills": [".claude/skills"],
        "instructions": "AGENTS.md",
    },
    "generic": {
        "label": "Generic terminal agent",
        "detect": [],
        "mcp": None,
        "skills": [],
        "instructions": "AGENTS.md",
    },
}


def _load_targets() -> dict:
    for path in _targets_candidates():
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data.get("targets"), dict) and data["targets"]:
            return data
    return {"schema": "flyvibing-agent-targets/v1", "version": 0,
            "default": "auto", "targets": _FALLBACK_TARGETS}


def _resolve_target_names(raw: list[str] | None, ws: Path, targets: dict) -> list[str]:
    requested: list[str] = []
    for item in raw or []:
        requested.extend(x.strip() for x in str(item).split(",") if x.strip())
    if not requested:
        requested = ["auto"]

    names: list[str] = []

    def add(name: str) -> None:
        if name and name not in names:
            names.append(name)

    for name in requested:
        if name == "all":
            for key in targets:
                add(key)
        elif name == "auto":
            for key, spec in targets.items():
                if key == "generic":
                    continue
                for marker in spec.get("detect") or []:
                    if (ws / marker).exists():
                        add(key)
                        break
            add("generic")
        elif name in targets:
            add(name)
        else:
            available = ", ".join(["auto", "all", *targets])
            raise ValueError(f"unknown target {name!r}; 可用: {available}")
    return names


def _legacy_skill_dirs(ns) -> list[str]:
    choice = getattr(ns, "skills", None)
    if not choice or choice == "none":
        return []
    if choice == "all":
        return list(_SKILL_TARGETS.values())
    return [_SKILL_TARGETS[choice]] if choice in _SKILL_TARGETS else []


def _mcp_entry(python_cmd: str, profile: str, port: int | None,
               engine_root: str | None, type_value: str | None) -> dict:
    args = ["-m", "engine_editor_mcp", "--profile", profile]
    if port is not None:
        args += ["--port", str(port)]
    entry = {"command": python_cmd, "args": args}
    if type_value:
        entry["type"] = type_value
    if engine_root:
        entry["env"] = {"MGE_ENGINE_ROOT": os.path.abspath(engine_root)}
    return entry


def _update_mcp_json(path: Path, spec: dict, entry: dict | None,
                     uninstall: bool) -> dict:
    """合并/移除一个 MCP server 条目；返回 path/root_key/entry。"""
    data: dict = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    root_key = str(spec.get("root_key") or "servers")
    servers = data.setdefault(root_key, {})
    if uninstall:
        servers.pop("engine-editor-live", None)
    elif entry is not None:
        servers["engine-editor-live"] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    return {"path": str(path), "root_key": root_key, "entry": entry}


def _agents_block(skill_dirs: list[str]) -> str:
    return agent_docs.render_agents_block(skill_dirs)


def _write_agents_md(path: Path, block: str) -> None:
    if path.is_file():
        text = path.read_text(encoding="utf-8")
    else:
        text = _AGENTS_HEADER + "\n\n"
    if _AGENTS_BEGIN in text and _AGENTS_END in text:
        before, rest = text.split(_AGENTS_BEGIN, 1)
        _, after = rest.split(_AGENTS_END, 1)
        text = before.rstrip() + "\n\n" + block + after
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8")


def _remove_agents_md(path: Path) -> None:
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if _AGENTS_BEGIN not in text or _AGENTS_END not in text:
        return
    before, rest = text.split(_AGENTS_BEGIN, 1)
    _, after = rest.split(_AGENTS_END, 1)
    text = (before.rstrip() + "\n" + after.lstrip()).strip()
    if text in ("", _AGENTS_HEADER):
        path.unlink(missing_ok=True)
    else:
        path.write_text(text + "\n", encoding="utf-8")


def _setup_plan(target_names: list[str], targets: dict,
                legacy_dirs: list[str]) -> dict:
    skill_dirs: list[str] = []
    mcp_items: list[dict] = []
    instructions: list[str] = []
    for name in target_names:
        spec = targets[name]
        for rel in spec.get("skills") or []:
            if rel not in skill_dirs:
                skill_dirs.append(str(rel))
        if spec.get("mcp"):
            mcp_items.append({"target": name, "spec": dict(spec["mcp"])})
        rel = spec.get("instructions")
        if rel and rel not in instructions:
            instructions.append(str(rel))
    for rel in legacy_dirs:
        if rel not in skill_dirs:
            skill_dirs.append(str(rel))
    return {
        "targets": target_names,
        "skill_dirs": skill_dirs,
        "mcp_items": mcp_items,
        "instructions": instructions,
    }


def cmd_setup(ns) -> int:
    ws = Path(ns.workspace or os.getcwd()).expanduser().resolve()
    if not ws.is_dir():
        return _fail(f"workspace does not exist: {ws}", 2)
    data = _load_targets()
    targets = data["targets"]
    try:
        target_names = _resolve_target_names(ns.target, ws, targets)
    except ValueError as e:
        return _fail(f"setup: {e}", 2)

    plan = _setup_plan(target_names, targets, _legacy_skill_dirs(ns))
    skill_names = _bundled_skill_names()
    if not ns.uninstall and plan["skill_dirs"]:
        missing = [str(_skill_source(name)) for name in skill_names
                   if not _skill_source(name).is_dir()]
        if missing:
            return _fail(f"skill payload missing in package: {', '.join(missing)}", 1)

    python_cmd = ns.python or sys.executable
    actions: list[dict] = []
    for name in plan["targets"]:
        spec = targets[name]
        for rel in spec.get("skills") or []:
            for skill_name in skill_names:
                actions.append({"action": "skill", "target": name, "skill": skill_name,
                                "path": str(ws / rel / skill_name)})
        if spec.get("mcp"):
            m = spec["mcp"]
            entry = _mcp_entry(python_cmd, ns.profile, ns.mcp_port, ns.engine_root,
                               m.get("type"))
            actions.append({"action": "mcp", "target": name,
                            "path": str(ws / m["path"]),
                            "root_key": m.get("root_key", "servers"),
                            "entry": entry})
    for rel in plan["skill_dirs"]:
        for skill_name in skill_names:
            path = str(ws / rel / skill_name)
            if not any(a["action"] == "skill" and a["path"] == path for a in actions):
                actions.append({"action": "skill", "target": "legacy", "skill": skill_name,
                                "path": path})
    for rel in plan["instructions"]:
        actions.append({"action": "agents", "path": str(ws / rel)})

    # 多 target 可能命中同一 skill 目录（vscode + github）：按 (action, path) 去重。
    unique: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for action in actions:
        key = (action["action"], action["path"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(action)
    actions = unique

    block = _agents_block(plan["skill_dirs"])
    result = {
        "schema": "engine-setup/v1",
        "workspace": str(ws),
        "targets": plan["targets"],
        "actions": actions,
        "dry_run": bool(ns.dry_run or ns.print),
        "print": bool(ns.print),
        "uninstall": bool(ns.uninstall),
        "written": False,
    }

    if ns.print:
        if ns.json:
            _out(result)
            return 0
        print(f"[workspace] {ws}")
        for name in plan["targets"]:
            print(f"[target] {name} — {targets[name].get('label', name)}")
        for action in actions:
            if action["action"] == "skill":
                print(f"[skill] {action['path']}")
            elif action["action"] == "mcp":
                print(f"[mcp] {action['path']} (root_key={action['root_key']})")
                print(json.dumps(
                    {action["root_key"]: {"engine-editor-live": action["entry"]}},
                    indent=2, ensure_ascii=False))
            elif action["action"] == "agents":
                print(f"[agents] {action['path']}")
                print(block)
        return 0

    if ns.dry_run:
        if ns.json:
            _out(result)
            return 0
        print(f"[workspace] {ws}")
        for action in actions:
            print(f"[dry-run] {action['action']:<6} {action['path']}")
        return 0

    if ns.uninstall:
        for action in actions:
            if action["action"] == "skill":
                shutil.rmtree(Path(action["path"]), ignore_errors=True)
            elif action["action"] == "mcp":
                spec = next(m["spec"] for m in plan["mcp_items"]
                            if m["target"] == action["target"])
                _update_mcp_json(Path(action["path"]), spec, None, uninstall=True)
            elif action["action"] == "agents":
                _remove_agents_md(Path(action["path"]))
    else:
        done: set[str] = set()
        for action in actions:
            if action["action"] == "skill":
                dest = Path(action["path"])
                if action["path"] in done:
                    continue
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(_skill_source(action.get("skill") or _SKILL_DIR_NAME), dest)
                done.add(action["path"])
            elif action["action"] == "mcp":
                spec = next(m["spec"] for m in plan["mcp_items"]
                            if m["target"] == action["target"])
                _update_mcp_json(Path(action["path"]), spec, action["entry"],
                                 uninstall=False)
            elif action["action"] == "agents":
                _write_agents_md(Path(action["path"]), block)

    result["written"] = True
    if ns.json:
        _out(result)
        return 0
    print(f"[workspace] {ws}")
    for name in plan["targets"]:
        print(f"[target] {name} — {targets[name].get('label', name)}")
    for action in actions:
        verb = "remove" if ns.uninstall else "write"
        print(f"[{verb}] {action['action']:<6} {action['path']}")
    print("[note] 重载 IDE 窗口（或 MCP: List Servers 重启）后生效")
    return 0


_RELOAD_SKIP_DIRS = frozenset({
    "__pycache__", ".git", "env", "site-packages", "node_modules",
    "dist", "output", ".mypy_cache", ".pytest_cache", ".ruff_cache",
})


def _is_reload_skip_dir(name: str) -> bool:
    """扫描扩展源码用于热重载监听时跳过的目录名。"""
    if not name:
        return True
    low = name.lower()
    return name in _RELOAD_SKIP_DIRS or low.startswith((".venv", "venv"))


def snapshot_extension_files(ext_dir: str | Path) -> dict[str, tuple[int, int]]:
    """记录扩展目录下所有 `.py` 与 `extension.json` 的 `(mtime_ns, size)` 快照。"""
    root = Path(ext_dir)
    if not root.is_dir():
        return {}
    snap: dict[str, tuple[int, int]] = {}
    for cur, dirs, files in os.walk(str(root)):
        dirs[:] = [d for d in sorted(dirs) if not _is_reload_skip_dir(d)]
        for fn in sorted(files):
            if fn != "extension.json" and not fn.endswith(".py"):
                continue
            full = os.path.join(cur, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            rel = os.path.relpath(full, str(root)).replace("\\", "/")
            snap[rel] = (int(st.st_mtime_ns), int(st.st_size))
    return snap


def detect_file_changes(
    prev: dict[str, tuple[int, int]],
    curr: dict[str, tuple[int, int]],
) -> list[str]:
    """比较前后两次快照，返回新增/修改/删除的相对路径排序列表。"""
    return [k for k in sorted(set(prev) | set(curr)) if prev.get(k) != curr.get(k)]


def run_extension_review(ext_dir: str | Path) -> dict:
    """运行静态扩展审查器 `review_extension`（包未安装时返回 available=False）。"""
    try:
        from flyvibing_extension_kit import review_extension as rev_mod
    except ImportError:
        kit_src = Path(__file__).resolve().parents[3] / "extension-kit" / "src"
        if kit_src.is_dir() and str(kit_src) not in sys.path:
            sys.path.insert(0, str(kit_src))
        try:
            from flyvibing_extension_kit import review_extension as rev_mod
        except ImportError:
            return {
                "available": False, "ok": True, "passes": 0,
                "warns": 0, "fails": 0, "errors": [],
            }
    rep = rev_mod.review_extension(str(ext_dir))
    return {
        "available": True,
        "ok": rep.fails == 0,
        "passes": rep.passes,
        "warns": rep.warns,
        "fails": rep.fails,
        "errors": [ln.strip() for ln in rep.lines if "[FAIL]" in ln],
    }


def _resolve_extension_dir(ext_id: str) -> str | None:
    """向运行中编辑器查询扩展根目录。"""
    res = _send_checked("extension.list", {})
    if "error" in res:
        return None
    for item in res.get("extensions") or []:
        if isinstance(item, dict) and str(item.get("id") or "") == ext_id:
            d = str(item.get("dir") or "").strip()
            return d or None
    return None


def run_reload_once(
    ext_id: str,
    *,
    ext_dir: str | None = None,
    force: bool = False,
    review: bool = False,
    sender=None,
) -> tuple[int, dict]:
    """执行一次可选静态审查 + `extension.reload`；返回 `(exit_code, payload)`。"""
    rev: dict | None = None
    if review and ext_dir:
        rev = run_extension_review(ext_dir)
        if rev.get("available") and not rev.get("ok") and not force:
            return 1, {
                "ok": False,
                "error": "review_failed",
                "id": ext_id,
                "review": rev,
            }
    send = sender or _send_checked
    res = send("extension.reload", {"id": ext_id, "force": bool(force)})
    payload = dict(res) if isinstance(res, dict) else {"raw": res}
    if rev is not None:
        payload["review"] = rev
    if "error" in payload and not payload.get("reloaded"):
        payload.setdefault("ok", False)
        return 1, payload
    reloaded = bool(payload.get("reloaded", False))
    payload.setdefault("ok", reloaded)
    return (0 if reloaded else 1), payload


def cmd_reload(ns) -> int:
    ext_id = str(ns.id or "").strip()
    if not ext_id:
        return _fail("id is required", 2, error="bad_args")
    review = False if ns.no_review else bool(ns.review or ns.watch)
    ext_dir = os.path.abspath(ns.dir) if ns.dir else None
    if ext_dir is None and (review or ns.watch):
        ext_dir = _resolve_extension_dir(ext_id)

    if not ns.watch:
        if review and (not ext_dir or not os.path.isdir(ext_dir)):
            return _fail(
                f"extension dir not found for {ext_id!r} (pass --dir or ensure editor is running)",
                2, error="bad_args", id=ext_id,
            )
        rc, payload = run_reload_once(
            ext_id, ext_dir=ext_dir, force=bool(ns.force), review=review,
        )
        _out(payload)
        return rc

    if not ext_dir or not os.path.isdir(ext_dir):
        return _fail(
            f"extension dir not found for watch mode ({ext_id!r}; pass --dir)",
            2, error="bad_args", id=ext_id,
        )

    interval = max(0.1, float(ns.interval or 0.5))
    prev = snapshot_extension_files(ext_dir)
    sys.stderr.write(
        f"[reload-watch] watching '{ext_id}' at {ext_dir} "
        f"(interval={interval:.2f}s, review={'on' if review else 'off'}; Ctrl+C to stop)\n"
    )
    sys.stderr.flush()
    try:
        while True:
            time.sleep(interval)
            curr = snapshot_extension_files(ext_dir)
            changed = detect_file_changes(prev, curr)
            if not changed:
                continue
            time.sleep(0.15)
            curr = snapshot_extension_files(ext_dir)
            changed = detect_file_changes(prev, curr)
            prev = curr
            rc, payload = run_reload_once(
                ext_id, ext_dir=ext_dir, force=bool(ns.force), review=review,
            )
            payload["changed_files"] = changed
            _out(payload)
            sys.stdout.flush()
            status = payload.get("status") or ("ok" if rc == 0 else "failed")
            sys.stderr.write(f"[reload-watch] {ext_id}: {status} ({', '.join(changed[:4])})\n")
            sys.stderr.flush()
    except KeyboardInterrupt:
        return 0


# ── 入口 ──


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="engine-editor-cli",
        description="FlyVibingEngine 编辑器实时控制 CLI（需编辑器运行中; 默认 127.0.0.1:8977）",
        epilog=("退出码: 0 = 成功；1 = op/连接失败；2 = 用法错误（未知 op / 参数解析失败）。"
                '脚本请判退出码，不要 grep 输出；stdout 是 JSON（失败也有 {"ok": false, ...}），'
                "stderr 只有人读提示，可以丢弃（2>$null）。"),
    )
    parser.add_argument("--version", action="version", version=f"engine-editor-cli {__version__}")
    parser.add_argument("--port", type=int, default=None,
                        help="编辑器监听端口（放在子命令前; 默认 env MGE_EDITOR_MCP_PORT 或 8977）")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ops", help="op 目录（一行一个；--json 输出机器可读 manifest）")
    p.add_argument("--json", action="store_true", help="输出 engine-cli/manifest/v1")
    p.add_argument("--include-internal", action="store_true", help="包含内部 op（默认排除）")
    p.set_defaults(func=cmd_ops)

    p = sub.add_parser("help", help="单 op 详情 / 主题（cli, probe, exitcodes, mcp, skill, capture）")
    p.add_argument("topic", nargs="?", default="",
                   help="op 名 / 旧工具别名 / 主题（cli|probe|exitcodes|capture|mcp|skill）；缺省给 op 目录")
    p.set_defaults(func=cmd_help)

    p = sub.add_parser("call", help="执行一个 op")
    p.add_argument("op")
    p.add_argument("kv", nargs="*", metavar="k=v", help="参数（值先按 JSON 解析，失败按字符串; 数组/对象请加引号）")
    p.add_argument("--json", help="完整 args JSON（或 @file.json）")
    p.add_argument("--detail", choices=("auto", "full"), default="auto")
    p.set_defaults(func=cmd_call)

    p = sub.add_parser("batch", help="顺序执行多个 op（JSON 文件 / stdin）")
    p.add_argument("file", help="JSON 文件路径或 -（stdin）")
    p.add_argument("--continue", dest="continue_", action="store_true", help="出错继续")
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("exec", help="运行脚本（注入全局 engine 客户端）")
    p.add_argument("script", help="脚本路径或 -（stdin）")
    p.add_argument("args", nargs="*", help="传给脚本的 argv")
    p.add_argument("--timeout", type=float, default=15.0)
    p.set_defaults(func=cmd_exec)

    p = sub.add_parser("validate", help="图干跑校验（阻塞编排; 默认 summary）")
    p.add_argument("--source", choices=("canvas", "graph"), default="canvas")
    p.add_argument("--graph", help="graph dict JSON（或 @file.json; source=graph 用）")
    p.add_argument("--frames", type=int, default=360)
    p.add_argument("--dt", type=float, default=0.0, help="显式 fake-time 步长；0=引擎默认（1/60）")
    p.add_argument("--fps", type=float, default=0.0, help="按 fps 指定步长（优先于默认，--dt 优先）")
    p.add_argument("--realtime", action="store_true",
                   help="wall-clock 实速干跑（暴露调度抖动；默认 fake-time）")
    p.add_argument("--allow-long", action="store_true",
                   help="允许 realtime 超过 10 s（默认拒绝）")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--detail", choices=("summary", "full"), default="summary")
    p.add_argument("--save", help="报告落盘（.json/.txt）")
    p.add_argument("--timeout", type=float, default=120.0)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("capture", help="抓帧落盘（只回路径）")
    p.add_argument("target", nargs="?", choices=("editor", "pie"), default="editor")
    p.add_argument("--out", help="另存到指定路径")
    p.add_argument("--timeout", type=float, default=6.0)
    p.set_defaults(func=cmd_capture)

    p = sub.add_parser("probe", help="像素采样（裸帧 → 指定点 RGBA; 顶左坐标系）",
                       epilog=("与 capture 共用同一条抓帧流程（client.fetch_raw_frame）：同一 framebuffer、"
                               "同一缩放、同一顶左坐标系。probe pie 需 PIE 运行中；probe editor 采样点\n"
                               "必须落在编辑器视口内（尺寸见 renderer.snapshot 的 viewport）。"))
    p.add_argument("target", nargs="?", choices=("editor", "pie"), default="editor",
                   help="pie = 验证场景内容（推荐）；editor = 编辑器视口")
    p.add_argument("--points", required=True, help="采样点: x:y[;x:y...]（顶左坐标系；PowerShell 里用空格分隔并加引号）")
    p.add_argument("--timeout", type=float, default=6.0)
    p.add_argument("--no-retry", dest="no_retry", action="store_true",
                   help=f"全透明帧不重试（默认最多重抓 {_PROBE_BLANK_RETRIES} 次）")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("doc", help="内置文档（索引优先: doc [dev|extdev] / doc outline <topic> / doc show <topic>#节 / doc search <kw>）+ 开发工具索引（doc tools / doc tool <名>）")
    p.add_argument("action", nargs="?", default="list",
                   help="list|outline|show|search|tools|tool（缺省=list 两级索引; 也可直接给 dev/extdev 或 <topic>）")
    p.add_argument("target", nargs="?", default="",
                   help="topic[#节序号或标题片段] / 区名 / 搜索词 / 工具名; 例: dev/project_export_protocol#3 或 tool test_runner")
    p.set_defaults(func=cmd_doc)

    p = sub.add_parser("setup", help="向工作区安装 skill + MCP 配置（多平台 target）")
    p.add_argument("--workspace", default=".", help="目标工作区（默认当前目录）")
    p.add_argument("--profile", choices=("lite", "full"), default="lite", help="MCP 档位（默认 lite）")
    p.add_argument("--python", default="", help="MCP 启动用的 Python 解释器（默认当前解释器）")
    p.add_argument("--port", dest="mcp_port", type=int, default=None,
                   help="写入 MCP 配置的固定端口（多 agent 时每个工作区配不同端口）")
    p.add_argument("--engine-root", "--engine", dest="engine_root", default=None,
                   help="写入 MCP 配置的 MGE_ENGINE_ROOT（便于 engine_launch 跨工作区启动）")
    p.add_argument("--target", action="append", default=[],
                   help="平台目标：auto / all / vscode / claude / cursor / github / codex / generic（可重复或逗号分隔）")
    p.add_argument("--skills", choices=("github", "claude", "agents", "all", "none"), default=None,
                   help="兼容旧参数：额外安装 skill 目录（不决定 MCP 目标）")
    p.add_argument("--print", action="store_true",
                   help="只打印配置片段/skill 路径，不写盘（适合未内置支持的客户端）")
    p.add_argument("--json", action="store_true", help="输出 engine-setup/v1 结构化结果")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--uninstall", action="store_true")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("launch", help="启动引擎并等待命令总线就绪（自动端口协商）")
    p.add_argument("--engine-root", "--engine", dest="engine_root", default=None,
                   help="引擎根目录（默认 env MGE_ENGINE_ROOT 或当前目录向上查找）")
    p.add_argument("--port", dest="launch_port", default="auto",
                   help="auto（默认，8977..9076 首个空闲）或固定端口（也可用全局 --port）")
    p.add_argument("--language", choices=("en", "zh"), default=None, help="启动语言")
    p.add_argument("--settings", help="设置 JSON（或 @file.json）；与 Settings 面板同键")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="设置覆盖（可重复，如 --set ui.font_scale=1.15）")
    p.add_argument("--timeout", type=float, default=30.0, help="等待就绪秒数")
    p.add_argument("--purpose", default=None, help="这一实例在做的事（写进端口台账，后来者可见）")
    p.add_argument("--owner", default=None, help="归属（如 agent:codebuddy / 人名）")
    p.add_argument("--tag", action="append", default=[], metavar="TAG", help="标签（可重复）")
    p.add_argument("--touch", action="append", default=[], metavar="PATH",
                   help="这一实例可能写入的目录/文件（可重复；后来者据此避开同目录）")
    p.add_argument("--note", default=None, help="给后来者的提醒（如：别在此实例跑全量测试）")
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("engines", help="扫描端口频段，列出运行中的编辑器")
    p.add_argument("--start", type=int, default=8977)
    p.add_argument("--end", type=int, default=9076)
    p.add_argument("--timeout", type=float, default=0.25)
    p.set_defaults(func=cmd_engines)

    p = sub.add_parser("ports", help="端口台账（谁占了端口 / 目的 / 归属 / 涉及工程）")
    p.add_argument("--start", type=int, default=8977)
    p.add_argument("--end", type=int, default=9076)
    p.add_argument("--all", action="store_true", help="连空闲端口一起列（默认只看被占/预占）")
    p.add_argument("--timeout", type=float, default=0.08, help="单端口探测超时秒数")
    p.set_defaults(func=cmd_ports)

    p = sub.add_parser("reload", help="单扩展热重载（支持 --watch 文件监听 + review_extension 预检）")
    p.add_argument("id", help="扩展 id（如 virtual / my_ext）")
    p.add_argument("--dir", default=None, help="扩展目录路径（省略时在 --review/--watch 下从运行中编辑器查询）")
    p.add_argument("--force", action="store_true", help="跳过 manifest reload.allow=false 与原生模块告警（PIE 运行仍拒绝）")
    p.add_argument("--review", action="store_true", help="重载前先运行静态审查 review_extension")
    p.add_argument("--no-review", dest="no_review", action="store_true", help="跳过自动静态审查（含 --watch 模式）")
    p.add_argument("--watch", action="store_true", help="监听 .py / extension.json 变更并自动审查 + 热重载")
    p.add_argument("--interval", type=float, default=0.5, help="--watch 轮询间隔秒数（默认 0.5）")
    p.set_defaults(func=cmd_reload)

    return parser


def main(argv: list[str] | None = None) -> int:
    try:  # GBK 控制台下不可映射字符 → 替换而非崩溃
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    ns = build_parser().parse_args(argv)
    if getattr(ns, "port", None) is not None:
        os.environ["MGE_EDITOR_MCP_PORT"] = str(ns.port)
    try:
        return int(ns.func(ns) or 0)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
