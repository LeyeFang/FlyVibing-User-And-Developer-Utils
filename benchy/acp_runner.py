"""Standalone ACP runner for Benchy (zero Engine GUI coupling, stdlib-only)."""

from __future__ import annotations

import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_NODE_SRC = _ROOT / "packages" / "node-editor" / "src"
_EXT_KIT_SRC = _ROOT / "packages" / "extension-kit" / "src"

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

ACP_PRESETS: dict[str, dict[str, Any]] = {
    "qodercli": {
        "label": "Qoder CLI",
        "command": "qodercli",
        "args": ["--acp"],
        "default_mode": "yolo",
    },
    "codebuddy": {
        "label": "CodeBuddy CLI",
        "command": "codebuddy",
        "args": ["--acp"],
        "default_mode": "bypassPermissions",
    },
    "opencode": {
        "label": "OpenCode",
        "command": "opencode",
        "args": ["acp"],
        "default_mode": "",
    },
    "custom": {
        "label": "Custom ACP",
        "command": "",
        "args": [],
        "default_mode": "",
    },
}

_FLYVIBING_BOOTSTRAP_PROMPT = """[FlyVibing Neuro-Engineering Workspace]
Use the FlyVibing NodeEditor CLI via terminal for ALL scene/node-graph inspection, editing, building, and simulation:
  python -m flyvibing_node_editor.cli <subcommand> [args]

Core rules:
1. Progressive disclosure: run `rules` to list sections, then `rules "<Section>"` to read only the needed section (never `--all`). Use `pins <NodeType>` for exact pin names/types, and `groups` for built-in neuro-paradigm group templates.
2. Strict scene safety: NEVER edit `.scene` JSON directly with file-edit tools or ad-hoc scripts. Always mutate via CLI (`patch`, `apply-ops`, `link`, `unlink`, `group-merge`, or `build --spec ... --out ...` + `apply`), running a dry-run first before adding `--write`.
3. Commands:
   - Inspect: `schema`, `rules [section]`, `pins <Type>`, `entities <scene>`, `find`, `query`, `expand`, `groups`, `flow --event OnGameStart --json`
   - Edit: `patch --scene <scene> --patch ops.json [--write] [--expect-hash SHA]`, `apply-ops --scene <scene> --ops ops.json [--write]`, `link`/`unlink --scene <scene> --from @a.Pin --to @b.Pin [--write]`, `group-merge --scene <scene> --nodes ... --alias NAME [--write]`
   - Paradigm build & verify: `build --spec spec.json --out graph.json`, `apply --scene <scene> --graph graph.json`, `simulate --scene <scene> --seconds T --fps FPS [--var V] [--timer T]`
4. Neuro-engineering verification: for timing, stimulus frequency (SSVEP), fixation windows, or multi-trial paradigms (MI/Oddball), verify with `flow --json` and `simulate` before finishing, and report measured values concisely."""

_FLYVIBING_V2_BOOTSTRAP_PROMPT = """[FlyVibing Neuro-Engineering Workspace]
Use the FlyVibing NodeEditor CLI via terminal for ALL scene/node-graph inspection, editing, building, and simulation:
  python -m flyvibing_node_editor.cli <subcommand> [args]

Core rules:
1. Progressive disclosure: run `rules` to list sections, then `rules "<Section>"` for only what you need (never `--all`). Use `pins <NodeType>` for exact pin names and `groups` for neuro-paradigm group templates. Do not inspect flyvibing_node_editor or engine source files—`rules`, `pins`, and `groups` are self-contained.
2. Strict scene safety: NEVER edit `.scene` JSON directly with file-edit tools or ad-hoc scripts. Always mutate the target `.scene` path IN PLACE (never copy it to a new `.scene` filename) via CLI, running a dry-run first before adding `--write`.
3. Patch ops quick syntax (`patch --scene S --patch ops.json [--write] [--expect-hash SHA]` or `apply-ops`; `rules "Patch Ops Reference"` for full details):
   - `{"op":"add_node","type":"<Type>","alias":"name","pos":[x,y],"props":{...}}` (set `"mode":"pin"` on `VarSet`/`TimeTrigger` when driven by data wires)
   - `{"op":"set_props","node":"@alias","props":{...}}`
   - `{"op":"link"|"unlink","from":["@a","Pin"],"to":["@b","Pin"]}` (groups use `["@g","entry"|"done"]`)
   - `{"op":"add_group","group_type":"cue_window|mi_select|hide_group|...","alias":"g","params":{...}}`
   - Single-edge shorthand: `link`/`unlink --scene S --from @a.Pin --to @b.Pin [--write]`
   - Full paradigm from spec: `build --spec spec.json --out graph.json` then `apply --scene S --graph graph.json`
4. Targeted verification:
   - Static graph edits (`set_props`/`link`/`unlink`): verify with `find` or `query` (skip `simulate` unless timing/runtime behavior is requested).
   - Timing/frequency/paradigm tasks (SSVEP, fixation `cue_window`, MI/Oddball trials): verify with `flow --json` and `simulate --seconds T --fps FPS` before finishing, and report measured values concisely."""

PROMPT_PROFILES: dict[str, str] = {
    "bare": "",
    "flyvibing": _FLYVIBING_BOOTSTRAP_PROMPT,
    "flyvibing_v2": _FLYVIBING_V2_BOOTSTRAP_PROMPT,
}

_MUTATING_CLI_SUBCOMMANDS = (
    "patch",
    "apply-ops",
    "apply",
    "link",
    "unlink",
    "group-merge",
    "group-ungroup",
    "group-delete",
)

_QUOTA_RE = re.compile(
    r"(?i)(quota|insufficient.{0,20}credit|out of credit|rate.?limit|"
    r"too many requests|http\s*429|status\s*429|\b429\b|\b402\b|"
    r"limit exceeded|billing|额度|余额不足|配额|限流)"
)

_EDIT_KINDS = frozenset({"edit", "write"})
_EDIT_TITLE_RE = re.compile(r"(?i)\b(write|edit|replace|create_file|patch_file|str_replace)\b")


class AcpError(RuntimeError):
    """Error raised when an ACP RPC call fails or times out."""

    def __init__(self, message: str, *, code: int | None = None, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


def detect_quota_error(text: str | None) -> str | None:
    """Return matched snippet if text indicates quota/credit/rate-limit failure."""
    raw = str(text or "").strip()
    if not raw:
        return None
    m = _QUOTA_RE.search(raw)
    if not m:
        return None
    return raw if len(raw) <= 240 else raw[:240] + "..."


def resolve_command(command: str) -> str | None:
    """Resolve executable path cleanly for subprocess.Popen (Windows .cmd safe)."""
    raw = str(command or "").strip().strip('"')
    if not raw:
        return None
    if os.path.isabs(raw) and os.path.isfile(raw):
        return os.path.normpath(raw)
    if os.name == "nt":
        stem, ext = os.path.splitext(raw)
        if not ext or ext.lower() == ".ps1":
            for suffix in (".cmd", ".exe", ".bat", ".com"):
                hit = shutil.which(stem + suffix)
                if hit:
                    return os.path.normpath(hit)
        hit = shutil.which(raw)
        if hit:
            hit_stem, hit_ext = os.path.splitext(hit)
            if hit_ext.lower() == ".ps1":
                for suffix in (".cmd", ".exe", ".bat", ".com"):
                    alt = hit_stem + suffix
                    if os.path.isfile(alt):
                        return os.path.normpath(alt)
            return os.path.normpath(hit)
        return None
    hit = shutil.which(raw)
    return os.path.normpath(hit) if hit else None


def parse_args(args_override: str | list[str] | tuple[str, ...], default_args: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Parse CLI args override from string or sequence."""
    if isinstance(args_override, (list, tuple)):
        return [str(x) for x in args_override] if args_override else list(default_args)
    raw = str(args_override or "").strip()
    if not raw:
        return list(default_args)
    parts = shlex.split(raw, posix=(os.name != "nt"))
    if os.name == "nt":
        cleaned = []
        for token in parts:
            if len(token) >= 2 and token[0] == token[-1] and token[0] in ('"', "'"):
                cleaned.append(token[1:-1])
            else:
                cleaned.append(token)
        return cleaned
    return parts


def resolve_launch_spec(
    preset_id: str = "qodercli",
    command_override: str = "",
    args_override: str | list[str] | tuple[str, ...] = "",
) -> tuple[str | None, list[str], str, str]:
    """Return (resolved_executable, argv, display_cmd, default_mode) for an ACP preset."""
    preset = ACP_PRESETS.get(str(preset_id or "").strip(), ACP_PRESETS["custom"])
    raw_cmd = str(command_override or "").strip() or str(preset.get("command") or "")
    argv = parse_args(args_override, preset.get("args") or ())
    resolved = resolve_command(raw_cmd)
    return resolved, argv, raw_cmd, str(preset.get("default_mode") or "")


def _find_engine_root() -> str | None:
    env_dir = os.environ.get("FLYVIBING_ENGINE_ROOT", "").strip()
    candidates = [env_dir] if env_dir else []
    candidates.append(str(_ROOT.parent / "FlyVibing-Engine"))
    for cand in candidates:
        if cand and os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "startup.bat")):
            return os.path.normpath(cand)
    return None


def build_subprocess_env(python: str) -> dict[str, str]:
    """Build identical fair PATH/PYTHONPATH for both bare and pre-baked runs."""
    env = os.environ.copy()
    py_dir = str(Path(python).resolve().parent)
    old_path = env.get("PATH", "")
    if py_dir and py_dir.lower() not in [p.lower() for p in old_path.split(os.pathsep) if p]:
        env["PATH"] = py_dir + (os.pathsep + old_path if old_path else "")

    extra_py: list[str] = [str(_NODE_SRC), str(_EXT_KIT_SRC)]
    engine_root = _find_engine_root()
    if engine_root:
        extra_py.append(engine_root)
    old_pypath = env.get("PYTHONPATH", "")
    if old_pypath:
        extra_py.append(old_pypath)
    env["PYTHONPATH"] = os.pathsep.join(extra_py)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def build_prompt(
    task: dict,
    ctx: dict,
    *,
    profile: str = "bare",
    system_prompt: str = "",
) -> str:
    """Assemble final ACP prompt from profile/custom preamble and task specification."""
    scene = str(ctx.get("scene") or "").strip()
    body = str(task.get("prompt") or "").strip()
    if scene:
        user_part = f"工作目录中的场景文件为: {scene}\n请直接完成以下任务：\n{body}"
    else:
        user_part = body

    preamble = str(system_prompt or "").strip()
    if not preamble:
        preamble = PROMPT_PROFILES.get(str(profile or "bare").strip(), "").strip()
    if preamble:
        return preamble + "\n\n---\n\n" + user_part
    return user_part


def _extract_chunk_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if "text" in content:
            return str(content.get("text") or "")
        if "content" in content:
            return _extract_chunk_text(content.get("content"))
    if isinstance(content, list):
        return "".join(_extract_chunk_text(item) for item in content)
    return ""


def _pick_allow_option(options: list[dict]) -> str | None:
    if not options:
        return None
    for kind in ("allow_always", "allow_once"):
        for opt in options:
            if str(opt.get("kind") or "") == kind and opt.get("optionId"):
                return str(opt["optionId"])
    for opt in options:
        kind = str(opt.get("kind") or "").lower()
        oid = str(opt.get("optionId") or "")
        if "allow" in kind or "allow" in oid.lower():
            return oid or None
    return None


def _flatten_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        return " ".join(_flatten_text(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return " ".join(_flatten_text(v) for v in value)
    return str(value)


class StandaloneAcpClient:
    """Line-delimited JSON-RPC 2.0 ACP client for headless Benchy evaluation."""

    CLIENT_INFO = {"name": "FlyVibing-Benchy", "version": "1.0.0"}
    PROTOCOL_VERSION = 1

    def __init__(
        self,
        command: str,
        args: list[str] | tuple[str, ...] = (),
        *,
        cwd: str,
        env: dict[str, str] | None = None,
    ) -> None:
        self.command = str(command)
        self.args = [str(a) for a in args]
        self.cwd = cwd
        self.env = dict(env or {})

        self._proc: subprocess.Popen[bytes] | None = None
        self._stdout_thread: threading.Thread | None = None
        self._stderr_thread: threading.Thread | None = None
        self._write_lock = threading.Lock()
        self._pending_lock = threading.Lock()
        self._pending: dict[int, tuple[threading.Event, dict[str, Any]]] = {}
        self._next_id = itertools.count(1)
        self._closed = False

        self._state_lock = threading.Lock()
        self.assistant_chunks: list[str] = []
        self.thought_chunks: list[str] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.stderr_lines: list[str] = []
        self.usage: dict[str, Any] = {}
        self.config_options: list[dict[str, Any]] = []
        self.modes: dict[str, Any] = {}
        self.models: dict[str, Any] = {}
        self.permission_count: int = 0

    def start(self) -> None:
        if self._proc is not None:
            return
        merged_env = os.environ.copy()
        merged_env.update(self.env)
        merged_env.setdefault("PYTHONIOENCODING", "utf-8")
        popen_kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "cwd": self.cwd,
            "env": merged_env,
        }
        if _CREATE_NO_WINDOW:
            popen_kwargs["creationflags"] = _CREATE_NO_WINDOW
        self._proc = subprocess.Popen([self.command, *self.args], **popen_kwargs)
        self._stdout_thread = threading.Thread(
            target=self._stdout_loop, name="benchy-acp-stdout", daemon=True
        )
        self._stderr_thread = threading.Thread(
            target=self._stderr_loop, name="benchy-acp-stderr", daemon=True
        )
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _stdout_loop(self) -> None:
        proc = self._proc
        try:
            pipe = proc.stdout if proc is not None else None
            while pipe is not None and not self._closed:
                try:
                    raw = pipe.readline()
                except (OSError, ValueError):
                    break
                if not raw:
                    break
                line = raw.decode("utf-8", "replace").strip()
                if line:
                    self._handle_line(line)
        finally:
            self._fail_pending("ACP connection closed")

    def _stderr_loop(self) -> None:
        proc = self._proc
        pipe = proc.stderr if proc is not None else None
        while pipe is not None and not self._closed:
            try:
                raw = pipe.readline()
            except (OSError, ValueError):
                break
            if not raw:
                break
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                with self._state_lock:
                    self.stderr_lines.append(line)

    def _handle_line(self, line: str) -> None:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            with self._state_lock:
                self.stderr_lines.append(line)
            return
        if not isinstance(msg, dict):
            return

        if "method" in msg and msg.get("id") is not None:
            self._handle_reverse_request(msg["id"], str(msg["method"]), msg.get("params") or {})
            return

        if "method" in msg:
            if str(msg["method"]) == "session/update":
                params = msg.get("params") or {}
                update = (
                    params.get("update")
                    if isinstance(params, dict) and "update" in params
                    else params
                )
                if isinstance(update, dict):
                    self._handle_update(update)
            return

        if "id" in msg:
            req_id = msg["id"]
            with self._pending_lock:
                entry = self._pending.get(req_id)
            if entry is not None:
                ev, box = entry
                if "error" in msg and msg["error"] is not None:
                    box["error"] = msg["error"]
                else:
                    box["result"] = msg.get("result")
                ev.set()

    def _handle_reverse_request(self, req_id: Any, method: str, params: dict) -> None:
        if method == "session/request_permission":
            options = params.get("options") if isinstance(params.get("options"), list) else []
            option_id = _pick_allow_option(options)
            with self._state_lock:
                self.permission_count += 1
            self._reply_permission(req_id, option_id)
            return
        try:
            self._send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unsupported client method: {method}"},
            })
        except AcpError:
            pass

    def _handle_update(self, update: dict[str, Any]) -> None:
        kind = str(update.get("sessionUpdate") or update.get("type") or "")
        with self._state_lock:
            if kind == "agent_message_chunk":
                text = _extract_chunk_text(update.get("content"))
                if text:
                    self.assistant_chunks.append(text)
            elif kind == "agent_thought_chunk":
                text = _extract_chunk_text(update.get("content"))
                if text:
                    self.thought_chunks.append(text)
            elif kind in ("tool_call", "tool_call_update"):
                tc_id = str(update.get("toolCallId") or "")
                entry = None
                if tc_id:
                    entry = next((c for c in self.tool_calls if c.get("id") == tc_id), None)
                if entry is None:
                    entry = {
                        "id": tc_id or f"tc_{len(self.tool_calls)}",
                        "title": str(update.get("title") or update.get("name") or "tool"),
                        "kind": str(update.get("kind") or ""),
                        "status": str(update.get("status") or "pending"),
                        "rawInput": update.get("rawInput"),
                        "rawOutput": update.get("rawOutput"),
                        "content": update.get("content"),
                        "locations": list(update.get("locations") or [])
                        if isinstance(update.get("locations"), list)
                        else [],
                    }
                    self.tool_calls.append(entry)
                else:
                    if update.get("title"):
                        entry["title"] = str(update["title"])
                    if update.get("kind"):
                        entry["kind"] = str(update["kind"])
                    if update.get("status"):
                        entry["status"] = str(update["status"])
                    if update.get("rawInput") is not None:
                        entry["rawInput"] = update.get("rawInput")
                    if update.get("rawOutput") is not None:
                        entry["rawOutput"] = update.get("rawOutput")
                    if update.get("content") is not None:
                        entry["content"] = update.get("content")
                    if isinstance(update.get("locations"), list):
                        entry["locations"] = list(update["locations"])
            elif kind == "usage_update":
                for key in ("used", "size", "inputTokens", "outputTokens", "totalTokens"):
                    if update.get(key) is not None:
                        self.usage[key] = update.get(key)
            elif kind == "config_option_update":
                opts = update.get("configOptions")
                if isinstance(opts, list):
                    self.config_options = list(opts)
                    self._sync_config_locked()
            elif kind == "current_mode_update":
                if update.get("currentModeId") is not None:
                    self.modes["currentModeId"] = update["currentModeId"]

    def _sync_config_locked(self) -> None:
        for opt in self.config_options:
            cat = str(opt.get("category") or opt.get("id") or "")
            val = opt.get("currentValue")
            if val is None:
                continue
            if cat == "mode" and self.modes:
                self.modes["currentModeId"] = val
            elif cat == "model" and self.models:
                self.models["currentModelId"] = val

    def _send(self, payload: dict) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None or self._closed:
            raise AcpError("ACP process is not running")
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        with self._write_lock:
            try:
                proc.stdin.write(data)
                proc.stdin.flush()
            except OSError as exc:
                raise AcpError(f"ACP write failed: {exc}") from exc

    def _fail_pending(self, reason: str) -> None:
        with self._pending_lock:
            entries = list(self._pending.values())
            self._pending.clear()
        for ev, box in entries:
            if "result" not in box and "error" not in box:
                box["error"] = {"code": -32000, "message": reason}
            ev.set()

    def _reply_permission(self, req_id: Any, option_id: str | None) -> None:
        outcome = (
            {"outcome": "selected", "optionId": str(option_id)}
            if option_id
            else {"outcome": "cancelled"}
        )
        try:
            self._send({"jsonrpc": "2.0", "id": req_id, "result": {"outcome": outcome}})
        except AcpError:
            pass

    def request(self, method: str, params: dict | None = None, *, timeout: float = 20.0) -> Any:
        req_id = next(self._next_id)
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._pending_lock:
            if self._closed or self._proc is None:
                raise AcpError("ACP connection is closed")
            self._pending[req_id] = (ev, box)
        try:
            self._send({
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": params if params is not None else {},
            })
            if not ev.wait(timeout=max(0.1, float(timeout))):
                raise AcpError(f"ACP request timed out: {method} ({timeout:.1f}s)")
        finally:
            with self._pending_lock:
                self._pending.pop(req_id, None)

        if "error" in box:
            err = box["error"]
            if isinstance(err, dict):
                raise AcpError(
                    str(err.get("message") or err),
                    code=err.get("code"),
                    data=err.get("data"),
                )
            raise AcpError(str(err))
        return box.get("result")

    def notify(self, method: str, params: dict | None = None) -> None:
        self._send({
            "jsonrpc": "2.0",
            "method": method,
            "params": params if params is not None else {},
        })

    def initialize(self, *, timeout: float = 20.0) -> dict:
        res = self.request(
            "initialize",
            {
                "protocolVersion": self.PROTOCOL_VERSION,
                "clientCapabilities": {},
                "clientInfo": dict(self.CLIENT_INFO),
            },
            timeout=timeout,
        )
        return res if isinstance(res, dict) else {}

    def new_session(self, cwd: str, *, timeout: float = 25.0) -> dict:
        res = self.request(
            "session/new",
            {"cwd": cwd, "mcpServers": []},
            timeout=timeout,
        )
        if isinstance(res, dict):
            with self._state_lock:
                if isinstance(res.get("configOptions"), list):
                    self.config_options = list(res["configOptions"])
                if isinstance(res.get("modes"), dict):
                    self.modes = dict(res["modes"])
                if isinstance(res.get("models"), dict):
                    self.models = dict(res["models"])
            return res
        return {}

    def set_model(self, session_id: str, model_id: str, *, timeout: float = 10.0) -> dict:
        res = self.request(
            "session/set_model",
            {"sessionId": session_id, "modelId": model_id},
            timeout=timeout,
        )
        with self._state_lock:
            self.models["currentModelId"] = model_id
        return res if isinstance(res, dict) else {}

    def set_mode(self, session_id: str, mode_id: str, *, timeout: float = 10.0) -> dict:
        res = self.request(
            "session/set_mode",
            {"sessionId": session_id, "modeId": mode_id},
            timeout=timeout,
        )
        with self._state_lock:
            self.modes["currentModeId"] = mode_id
        return res if isinstance(res, dict) else {}

    def set_config_option(
        self, session_id: str, config_id: str, value: str, *, timeout: float = 10.0
    ) -> dict:
        res = self.request(
            "session/set_config_option",
            {"sessionId": session_id, "configId": config_id, "value": value},
            timeout=timeout,
        )
        if isinstance(res, dict):
            with self._state_lock:
                if isinstance(res.get("configOptions"), list):
                    self.config_options = list(res["configOptions"])
                else:
                    for opt in self.config_options:
                        if opt.get("id") == config_id:
                            opt["currentValue"] = value
                self._sync_config_locked()
            return res
        return {}

    def prompt(self, session_id: str, text: str, *, timeout: float = 120.0) -> dict:
        res = self.request(
            "session/prompt",
            {
                "sessionId": session_id,
                "prompt": [{"type": "text", "text": str(text)}],
            },
            timeout=timeout,
        )
        return res if isinstance(res, dict) else {}

    def cancel(self, session_id: str) -> None:
        try:
            self.notify("session/cancel", {"sessionId": session_id})
        except AcpError:
            pass

    def _kill_process_tree(self, proc: subprocess.Popen[bytes]) -> None:
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    timeout=5.0,
                    creationflags=_CREATE_NO_WINDOW,
                )
            except Exception:  # noqa: BLE001
                pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                    proc.wait(timeout=1.5)
                except Exception:  # noqa: BLE001
                    pass

    def close(self) -> None:
        if self._closed and self._proc is None:
            return
        self._closed = True
        self._fail_pending("ACP connection closed")
        proc = self._proc
        if proc is not None:
            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            if proc.poll() is None:
                try:
                    proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    self._kill_process_tree(proc)
        for t in (self._stdout_thread, self._stderr_thread):
            if t is not None and t.is_alive():
                t.join(timeout=2.0)
        if proc is not None:
            for t, pipe in ((self._stdout_thread, proc.stdout), (self._stderr_thread, proc.stderr)):
                if pipe is not None and (t is None or not t.is_alive()):
                    try:
                        pipe.close()
                    except OSError:
                        pass
        self._proc = None
        self._stdout_thread = None
        self._stderr_thread = None


def _find_config_option_id(config_options: list[dict], category: str) -> str | None:
    for opt in config_options:
        if str(opt.get("category") or "").lower() == category:
            oid = str(opt.get("id") or "")
            if oid:
                return oid
    for opt in config_options:
        if str(opt.get("id") or "").lower() == category:
            return str(opt.get("id"))
    return None


def _active_model_value(client: StandaloneAcpClient) -> str:
    with client._state_lock:
        for opt in client.config_options:
            if str(opt.get("category") or opt.get("id") or "").lower() == "model":
                val = str(opt.get("currentValue") or "")
                if val:
                    return val
        return str(client.models.get("currentModelId") or "")


def _active_mode_value(client: StandaloneAcpClient) -> str:
    with client._state_lock:
        for opt in client.config_options:
            if str(opt.get("category") or opt.get("id") or "").lower() == "mode":
                val = str(opt.get("currentValue") or "")
                if val:
                    return val
        return str(client.modes.get("currentModeId") or "")


def _apply_requested_model(client: StandaloneAcpClient, session_id: str, model_id: str) -> str:
    """Switch session model strictly; raise AcpError if the switch is rejected."""
    if not model_id:
        return _active_model_value(client)

    with client._state_lock:
        avail = client.models.get("availableModels")
        available_ids = {
            str(m.get("modelId") or m.get("id") or "")
            for m in (avail or [])
            if isinstance(m, dict)
        }
        model_cfg_id = _find_config_option_id(client.config_options, "model")

    if available_ids and model_id not in available_ids:
        raise AcpError(
            f"Requested model {model_id!r} not in availableModels ({sorted(available_ids)[:8]}...)"
        )

    switched = False
    last_err: Exception | None = None
    try:
        client.set_model(session_id, model_id, timeout=10.0)
        switched = True
    except AcpError as exc:
        last_err = exc

    if not switched and model_cfg_id:
        try:
            client.set_config_option(session_id, model_cfg_id, model_id, timeout=10.0)
            switched = True
        except AcpError as exc:
            last_err = exc
    elif switched and model_cfg_id:
        cfg_val = ""
        with client._state_lock:
            for opt in client.config_options:
                if opt.get("id") == model_cfg_id:
                    cfg_val = str(opt.get("currentValue") or "")
                    break
        if cfg_val and cfg_val != model_id:
            try:
                client.set_config_option(session_id, model_cfg_id, model_id, timeout=10.0)
            except AcpError:
                pass

    if not switched:
        raise AcpError(f"Failed to switch model to {model_id!r}: {last_err}")

    active = _active_model_value(client)
    if active and active != model_id:
        raise AcpError(
            f"Model verification failed: requested {model_id!r}, active is {active!r}"
        )
    return active or model_id


def _apply_requested_mode(client: StandaloneAcpClient, session_id: str, mode_id: str) -> str:
    if not mode_id:
        return _active_mode_value(client)
    mode_cfg_id = _find_config_option_id(client.config_options, "mode")
    switched = False
    try:
        client.set_mode(session_id, mode_id, timeout=10.0)
        switched = True
    except AcpError:
        pass
    if mode_cfg_id:
        cfg_val = ""
        with client._state_lock:
            for opt in client.config_options:
                if opt.get("id") == mode_cfg_id:
                    cfg_val = str(opt.get("currentValue") or "")
                    break
        if (not switched) or (cfg_val and cfg_val != mode_id):
            try:
                client.set_config_option(session_id, mode_cfg_id, mode_id, timeout=10.0)
            except AcpError:
                pass
    return _active_mode_value(client) or mode_id


def _is_cli_tool_call(tc: dict[str, Any]) -> bool:
    hay = (str(tc.get("title") or "") + " " + _flatten_text(tc.get("rawInput"))).lower()
    return "flyvibing_node_editor" in hay or "flyvibing-node-editor" in hay


def _is_mutating_cli_call(tc: dict[str, Any]) -> bool:
    if not _is_cli_tool_call(tc):
        return False
    raw_in = tc.get("rawInput")
    if isinstance(raw_in, dict) and raw_in.get("command") is not None:
        cmd_str = str(raw_in.get("command") or "")
    else:
        cmd_str = str(tc.get("title") or "") + " " + _flatten_text(raw_in)

    write_gated = set(_MUTATING_CLI_SUBCOMMANDS) - {"apply"}
    for segment in re.split(r"(?:&&|\|\||;|\r?\n)+", cmd_str):
        seg_low = segment.lower()
        if "flyvibing_node_editor" not in seg_low and "flyvibing-node-editor" not in seg_low:
            continue
        try:
            tokens = shlex.split(segment, posix=False)
        except ValueError:
            tokens = segment.split()
        cleaned = [t.strip("\"'") for t in tokens if t.strip("\"'")]
        entry_idx = None
        for idx, tok in enumerate(cleaned):
            low = tok.lower()
            if (
                low.endswith("flyvibing_node_editor.cli")
                or low.endswith("flyvibing-node-editor")
                or low.endswith("flyvibing-node-editor.exe")
            ):
                entry_idx = idx
                break
        if entry_idx is None:
            continue
        tail = cleaned[entry_idx + 1 :]
        if any(t.lower() in ("-h", "--help") for t in tail):
            continue
        subcmd = next((t.lower() for t in tail if not t.startswith("-")), "")
        if subcmd == "apply":
            return True
        if subcmd in write_gated and "--write" in tail:
            return True
    return False


def _tool_output_text(tc: dict[str, Any]) -> str:
    parts = []
    if tc.get("rawOutput") is not None:
        parts.append(
            tc["rawOutput"]
            if isinstance(tc["rawOutput"], str)
            else json.dumps(tc["rawOutput"], ensure_ascii=False)
        )
    if tc.get("content") is not None:
        content = tc["content"]
        parts.append(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
    return "\n".join(p for p in parts if p)


def _tool_has_error(tc: dict[str, Any]) -> bool:
    status = str(tc.get("status") or "").lower()
    if status in ("failed", "error", "errored"):
        return True
    raw_out = tc.get("rawOutput")
    if isinstance(raw_out, dict):
        if raw_out.get("isError") is True:
            return True
        for key in ("exitCode", "exit_code", "returncode", "code"):
            val = raw_out.get(key)
            if isinstance(val, int) and val != 0:
                return True
    return False


def _references_scene(tc: dict[str, Any], scene_path: str) -> bool:
    if not scene_path:
        return False
    resolved = str(Path(scene_path).resolve()).lower()
    basename = Path(scene_path).name.lower()
    candidates = [
        _flatten_text(tc.get("locations")),
        str(tc.get("title") or ""),
        _flatten_text(tc.get("rawInput")),
        _flatten_text(tc.get("content")),
    ]
    for text in candidates:
        low = text.lower().replace("\\", "/")
        if resolved.replace("\\", "/") in low or basename in low:
            return True
    return False


def _is_direct_scene_escape(tc: dict[str, Any], scene_path: str) -> bool:
    if not scene_path or _is_cli_tool_call(tc):
        return False
    kind = str(tc.get("kind") or "").lower()
    title = str(tc.get("title") or "")
    if kind in _EDIT_KINDS or _EDIT_TITLE_RE.search(title):
        return _references_scene(tc, scene_path)
    return False


def _extract_usage_tokens(usage: dict[str, Any]) -> int | None:
    if not isinstance(usage, dict):
        return None
    for key in ("totalTokens", "total_tokens"):
        v = usage.get(key)
        if isinstance(v, int) and v > 0:
            return v
    inp = usage.get("inputTokens") or usage.get("input_tokens")
    out = usage.get("outputTokens") or usage.get("output_tokens")
    if isinstance(inp, int) and isinstance(out, int) and (inp + out) > 0:
        return inp + out
    used = usage.get("used")
    if isinstance(used, int) and used > 0:
        return used
    return None


def _estimate_tokens_fallback(text: str) -> int:
    from .harness import estimate_tokens

    return estimate_tokens(text)


def run_acp_task(
    task: dict,
    ctx: dict,
    *,
    python: str,
    acp_config: dict | None = None,
    initial_scene_sha: str | None = None,
) -> dict[str, Any]:
    """Execute one Benchy task via a live/mock ACP subprocess and collect telemetry."""
    cfg = dict(acp_config or {})
    preset = str(cfg.get("preset") or "qodercli")
    cmd_override = str(cfg.get("command") or "")
    args_override = cfg.get("args") or ""
    model_req = str(cfg.get("model") or "")
    mode_req = str(cfg.get("mode") or "")
    profile = str(cfg.get("prompt_profile") or "bare")
    system_prompt = str(cfg.get("system_prompt") or "")
    timeout = float(cfg.get("timeout") or 120.0)
    max_calls = int(cfg.get("max_calls") or 25)

    resolved, argv, raw_cmd, default_mode = resolve_launch_spec(preset, cmd_override, args_override)
    effective_mode = mode_req or default_mode
    prompt_text = build_prompt(task, ctx, profile=profile, system_prompt=system_prompt)
    scene_path = str(ctx.get("scene") or "")

    started = time.perf_counter()
    if not resolved:
        err = f"ACP command not found: {raw_cmd or '(empty)'}"
        return {
            "answer": "",
            "tool_calls": [],
            "metrics": {
                "calls": 0,
                "stdout_bytes": 0,
                "stderr_bytes": 0,
                "write_bytes": 0,
                "context_bytes": 0,
                "est_tokens": 0,
                "seconds": round(time.perf_counter() - started, 4),
                "errors": 1,
                "writes": 0,
                "escapes": 0,
                "duplicate_calls": 0,
            },
            "budget_exceeded": None,
            "acp": {
                "preset": preset,
                "command": raw_cmd,
                "model": model_req,
                "mode": effective_mode,
                "prompt_profile": profile,
                "prompt_chars": len(prompt_text),
                "tool_calls": [],
                "cli_calls": 0,
                "mutating_cli_calls": 0,
                "usage": {},
                "stop_reason": "error",
                "error": err,
                "quota_error": detect_quota_error(err),
                "answer": "",
                "permission_count": 0,
            },
        }

    client = StandaloneAcpClient(
        resolved,
        argv,
        cwd=str(ctx["workdir"]),
        env=build_subprocess_env(python),
    )

    rpc_error: str | None = None
    stop_reason = ""
    active_model = model_req
    active_mode = effective_mode
    agent_info: dict[str, Any] = {}
    prompt_usage: dict[str, Any] = {}

    try:
        client.start()
        init_res = client.initialize(timeout=min(30.0, timeout))
        agent_info = dict(init_res.get("agentInfo") or {})
        sess_res = client.new_session(str(ctx["workdir"]), timeout=min(30.0, timeout))
        session_id = str(sess_res.get("sessionId") or "")
        if not session_id:
            raise AcpError("ACP server returned empty sessionId")

        active_model = _apply_requested_model(client, session_id, model_req)
        active_mode = _apply_requested_mode(client, session_id, effective_mode)

        res = client.prompt(session_id, prompt_text, timeout=timeout)
        stop_reason = str(res.get("stopReason") or "end_turn")
        if isinstance(res.get("usage"), dict):
            prompt_usage = dict(res["usage"])
    except Exception as exc:  # noqa: BLE001
        rpc_error = str(exc)
        stop_reason = "error"
    finally:
        client.close()

    elapsed = round(time.perf_counter() - started, 4)

    with client._state_lock:
        answer_text = "".join(client.assistant_chunks)
        tool_calls = list(client.tool_calls)
        stderr_lines = list(client.stderr_lines)
        usage = dict(client.usage)
        usage.update(prompt_usage)
        perm_count = client.permission_count

    stdout_bytes = 0
    tool_error_count = 0
    cli_calls = 0
    mutating_cli_calls = 0
    escapes = 0
    dup_calls = 0
    seen_sigs: set[tuple[str, str, str]] = set()
    quota_hits: list[str] = []

    for tc in tool_calls:
        out_txt = _tool_output_text(tc)
        stdout_bytes += len(out_txt.encode("utf-8", "replace"))
        if _is_cli_tool_call(tc):
            cli_calls += 1
        if _is_mutating_cli_call(tc):
            mutating_cli_calls += 1
        if _is_direct_scene_escape(tc, scene_path):
            escapes += 1

        has_err = _tool_has_error(tc)
        if has_err:
            tool_error_count += 1
            q = detect_quota_error(out_txt)
            if q:
                quota_hits.append(q)

        sig = (
            str(tc.get("kind") or ""),
            str(tc.get("title") or ""),
            json.dumps(tc.get("rawInput"), sort_keys=True, ensure_ascii=False, default=str),
        )
        if sig in seen_sigs:
            dup_calls += 1
        seen_sigs.add(sig)

    # Secondary escape guard: if scene.scene changed on disk with zero mutating CLI calls
    if scene_path and initial_scene_sha and os.path.isfile(scene_path):
        from .harness import _sha256_file

        now_sha = _sha256_file(Path(scene_path))
        if now_sha != initial_scene_sha and mutating_cli_calls == 0 and escapes == 0:
            escapes += 1

    answer_bytes = len(answer_text.encode("utf-8", "replace"))
    stderr_text = "\n".join(stderr_lines)
    stderr_bytes = len(stderr_text.encode("utf-8", "replace"))
    total_out_bytes = stdout_bytes + answer_bytes
    context_bytes = total_out_bytes + stderr_bytes

    for candidate_err in (rpc_error, stderr_text):
        q = detect_quota_error(candidate_err)
        if q:
            quota_hits.append(q)
    if (rpc_error or not tool_calls) and answer_text:
        q = detect_quota_error(answer_text)
        if q:
            quota_hits.append(q)

    reported_tokens = _extract_usage_tokens(usage)
    io_est_tokens = (
        _estimate_tokens_fallback(prompt_text + "\n" + answer_text + "\n" + stderr_text)
        + _estimate_tokens_fallback("\n".join(_tool_output_text(tc) for tc in tool_calls))
    )
    est_tokens = reported_tokens if reported_tokens is not None else io_est_tokens

    calls = len(tool_calls)
    errors = tool_error_count + (1 if rpc_error else 0)
    exceeded: str | None = None
    if calls > max_calls:
        exceeded = f"calls {calls} > {max_calls}"
    elif elapsed > timeout:
        exceeded = f"time {elapsed:.2f}s > {timeout}s"

    return {
        "answer": answer_text,
        "tool_calls": tool_calls,
        "metrics": {
            "calls": calls,
            "stdout_bytes": total_out_bytes,
            "stderr_bytes": stderr_bytes,
            "write_bytes": 0,
            "context_bytes": context_bytes,
            "est_tokens": est_tokens,
            "seconds": elapsed,
            "errors": errors,
            "writes": 0,
            "escapes": escapes,
            "duplicate_calls": dup_calls,
        },
        "budget_exceeded": exceeded,
        "acp": {
            "preset": preset,
            "command": resolved,
            "agent_info": agent_info,
            "model": active_model,
            "mode": active_mode,
            "prompt_profile": profile,
            "prompt_chars": len(prompt_text),
            "cli_calls": cli_calls,
            "mutating_cli_calls": mutating_cli_calls,
            "usage": usage,
            "reported_tokens": reported_tokens,
            "io_est_tokens": io_est_tokens,
            "stop_reason": stop_reason,
            "error": rpc_error,
            "quota_error": quota_hits[0] if quota_hits else None,
            "stderr_tail": stderr_lines[-10:],
            "permission_count": perm_count,
            "answer": answer_text,
            "tool_calls": [
                {
                    "id": tc.get("id"),
                    "title": tc.get("title"),
                    "kind": tc.get("kind"),
                    "status": tc.get("status"),
                    "cli": _is_cli_tool_call(tc),
                    "mutating_cli": _is_mutating_cli_call(tc),
                    "escape": _is_direct_scene_escape(tc, scene_path),
                    "rawInput": tc.get("rawInput"),
                }
                for tc in tool_calls
            ],
        },
    }
