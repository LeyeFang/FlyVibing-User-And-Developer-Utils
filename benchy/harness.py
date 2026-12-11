"""Offline benchy harness (L0-L3): task loading, multi-trial grading, metrics & diff."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE_SRC = ROOT / "packages" / "node-editor" / "src"
EXT_KIT_SRC = ROOT / "packages" / "extension-kit" / "src"
TASKS_DIR = ROOT / "benchy" / "tasks"
FIXTURES_DIR = ROOT / "benchy" / "fixtures"

SUPPORTED_LEVELS = (0, 1, 2, 3)

_VERIFY_BUDGET = {"calls": 50, "stdout_bytes": 10_000_000, "seconds": 120.0}

_TOOL_SPECS: dict[str, tuple[Path, str]] = {
    "node-editor": (NODE_SRC, "flyvibing_node_editor.cli"),
    "extension-review": (EXT_KIT_SRC, "flyvibing_extension_kit.review_extension"),
}


class TaskError(ValueError):
    """Task definition, trace file, or report payload is invalid."""


def estimate_tokens(text: str) -> int:
    """Deterministic CJK + ASCII token estimate (zero external dependencies).

    ASCII/Latin averages ~4 chars/token; CJK/non-ASCII averages ~1.5 tokens/char.
    """
    if not text:
        return 0
    ascii_chars = 0
    non_ascii_chars = 0
    for ch in text:
        if ord(ch) < 128:
            ascii_chars += 1
        else:
            non_ascii_chars += 1
    return int(math.ceil(ascii_chars / 4.0 + non_ascii_chars * 1.5))


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_tasks(levels: list[int], *, task_ids: list[str] | None = None) -> list[dict]:
    tasks: list[dict] = []
    seen: set[str] = set()
    for level in levels:
        path = TASKS_DIR / f"level{level}.json"
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise TaskError(f"{path}: expected a JSON array")
        for task in data:
            _validate_task(task, level)
            if task["id"] in seen:
                raise TaskError(f"duplicate task id: {task['id']}")
            seen.add(task["id"])
            tasks.append(task)
    if not tasks:
        raise TaskError(f"no tasks found for levels {levels}")
    if task_ids:
        wanted = [str(tid).strip() for tid in task_ids if str(tid).strip()]
        by_id = {task["id"]: task for task in tasks}
        missing = [tid for tid in wanted if tid not in by_id]
        if missing:
            raise TaskError(f"unknown task id(s): {', '.join(missing)}")
        tasks = [by_id[tid] for tid in wanted]
    return tasks


def _validate_task(task: dict, level: int) -> None:
    for key in ("id", "prompt", "oracle", "checks", "budget"):
        if key not in task:
            raise TaskError(f"{task.get('id', '<unknown>')}: missing {key}")
    if int(task.get("level", level)) != level:
        raise TaskError(f"{task['id']}: level mismatch ({task.get('level')} != {level})")
    if not isinstance(task["oracle"], list) or not task["oracle"]:
        raise TaskError(f"{task['id']}: oracle must be a non-empty list")
    if not isinstance(task["checks"], list) or not task["checks"]:
        raise TaskError(f"{task['id']}: checks must be a non-empty list")
    budget = task["budget"]
    for key in ("calls", "stdout_bytes", "seconds"):
        if key not in budget:
            raise TaskError(f"{task['id']}: budget missing {key}")
    fixture = task.get("fixture")
    if fixture and not (FIXTURES_DIR / fixture).is_file():
        raise TaskError(f"{task['id']}: fixture not found: {fixture}")


def _normalize_trace_map(data, source: str) -> dict[str, list]:
    if isinstance(data, dict):
        if "tasks" in data and isinstance(data["tasks"], (dict, list)):
            return _normalize_trace_map(data["tasks"], source)
        if "task" in data and "actions" in data:
            return {data["task"]: data["actions"]}
        if all(isinstance(v, list) for v in data.values()):
            return data
    if isinstance(data, list) and all(
            isinstance(item, dict) and "task" in item and "actions" in item for item in data):
        return {item["task"]: item["actions"] for item in data}
    raise TaskError(f"{source}: expected {{task_id: [actions]}} or [{{task, actions}}]")


def load_trace(path: str | os.PathLike) -> dict[str, list]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "trials" in data:
        trials = data["trials"]
        if not isinstance(trials, list) or not trials:
            raise TaskError(f"{path}: trials must be a non-empty list")
        return _normalize_trace_map(trials[0], str(path))
    return _normalize_trace_map(data, str(path))


def load_trials(paths: list[str | os.PathLike]) -> list[dict[str, list]]:
    """Load one or more trial trace maps (supports multi-file or {'trials': [...]})."""
    trials: list[dict[str, list]] = []
    for raw in paths:
        path = Path(raw)
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "trials" in data:
            entries = data["trials"]
            if not isinstance(entries, list) or not entries:
                raise TaskError(f"{path}: trials must be a non-empty list")
            for idx, entry in enumerate(entries):
                trials.append(_normalize_trace_map(entry, f"{path}#trials[{idx}]"))
        else:
            trials.append(_normalize_trace_map(data, str(path)))
    if not trials:
        raise TaskError("no trace trials loaded")
    return trials


def _render(value, ctx: dict):
    if isinstance(value, str):
        for key, replacement in ctx.items():
            value = value.replace("{" + key + "}", str(replacement))
        return value
    if isinstance(value, list):
        return [_render(item, ctx) for item in value]
    if isinstance(value, dict):
        return {key: _render(item, ctx) for key, item in value.items()}
    return value


def _as_bytes(value) -> bytes:
    if isinstance(value, bytes):
        return value
    return (value or "").encode("utf-8", "replace")


def _run_cli(argv: list, cwd: Path, python: str, timeout: float,
             tool: str = "node-editor") -> dict:
    if tool not in _TOOL_SPECS:
        raise TaskError(f"unknown tool channel: {tool!r} (known: {sorted(_TOOL_SPECS)})")
    src_dir, module = _TOOL_SPECS[tool]
    env = dict(os.environ)
    previous = env.get("PYTHONPATH", "")
    extra = [str(src_dir)]
    if str(NODE_SRC) not in extra:
        extra.append(str(NODE_SRC))
    env["PYTHONPATH"] = os.pathsep.join(extra) + (os.pathsep + previous if previous else "")
    env["PYTHONIOENCODING"] = "utf-8"
    cmd = [python, "-m", module, *[str(a) for a in argv]]
    started = time.perf_counter()
    timed_out = False
    try:
        proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, env=env,
                              timeout=max(0.1, timeout))
        stdout, stderr, code = _as_bytes(proc.stdout), _as_bytes(proc.stderr), proc.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, code, timed_out = _as_bytes(exc.stdout), _as_bytes(exc.stderr), 124, True
    elapsed = time.perf_counter() - started
    text = stdout.decode("utf-8", "replace")
    err_text = stderr.decode("utf-8", "replace")
    parsed = None
    if text.strip():
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
    return {
        "type": "cli",
        "tool": tool,
        "argv": [str(a) for a in argv],
        "exit": code,
        "timed_out": timed_out,
        "stdout": text,
        "stderr": err_text,
        "json": parsed,
        "stdout_bytes": len(stdout),
        "stderr_bytes": len(stderr),
        "est_tokens": estimate_tokens(text) + estimate_tokens(err_text),
        "seconds": round(elapsed, 4),
    }


def _run_actions(actions: list, ctx: dict, budget: dict, python: str,
                 *, count_escapes: bool) -> tuple[list, dict, str | None]:
    results: list[dict] = []
    metrics = {
        "calls": 0,
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "write_bytes": 0,
        "context_bytes": 0,
        "est_tokens": 0,
        "seconds": 0.0,
        "errors": 0,
        "writes": 0,
        "escapes": 0,
        "duplicate_calls": 0,
    }
    seen_calls: set[tuple[str, tuple[str, ...]]] = set()
    exceeded: str | None = None
    for index, raw in enumerate(actions or []):
        action = _render(raw, ctx)
        kind = action.get("type", "cli")
        action_id = action.get("id") or f"{kind}{index}"
        if kind == "write":
            path = Path(action["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            content = action.get("content")
            if isinstance(content, (dict, list)):
                text = json.dumps(content, ensure_ascii=False, indent=2) + "\n"
            else:
                text = str(content)
            encoded = text.encode("utf-8")
            path.write_bytes(encoded)
            metrics["writes"] += 1
            metrics["write_bytes"] += len(encoded)
            if (count_escapes and ctx.get("scene")
                    and path.resolve() == Path(ctx["scene"]).resolve()):
                metrics["escapes"] += 1
            results.append({"type": "write", "id": action_id,
                            "path": str(path), "bytes": len(encoded)})
            continue
        if kind != "cli":
            raise TaskError(f"unknown action type: {kind}")

        tool = str(action.get("tool") or "node-editor")
        argv = [str(a) for a in (action.get("argv") or [])]
        call_key = (tool, tuple(argv))
        if call_key in seen_calls:
            metrics["duplicate_calls"] += 1
        seen_calls.add(call_key)

        remaining = float(budget["seconds"]) - metrics["seconds"]
        record = _run_cli(argv, Path(ctx["workdir"]), python, remaining, tool=tool)
        record["id"] = action_id
        results.append(record)
        metrics["calls"] += 1
        metrics["stdout_bytes"] += record["stdout_bytes"]
        metrics["stderr_bytes"] += record["stderr_bytes"]
        metrics["context_bytes"] += record["stdout_bytes"] + record["stderr_bytes"]
        metrics["est_tokens"] += record["est_tokens"]
        metrics["seconds"] += record["seconds"]
        if record["exit"] != 0:
            metrics["errors"] += 1

        if metrics["calls"] > int(budget["calls"]):
            exceeded = f"calls {metrics['calls']} > {budget['calls']}"
        elif metrics["stdout_bytes"] > int(budget["stdout_bytes"]):
            exceeded = f"output {metrics['stdout_bytes']} > {budget['stdout_bytes']} bytes"
        elif metrics["seconds"] > float(budget["seconds"]):
            exceeded = f"time {metrics['seconds']:.2f}s > {budget['seconds']}s"
        if exceeded:
            break
    metrics["seconds"] = round(metrics["seconds"], 4)
    return results, metrics, exceeded


def _get_path(data, path: str):
    current = data
    for part in path.split("."):
        if isinstance(current, list) and part.isdigit():
            index = int(part)
            current = current[index] if index < len(current) else None
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _match_subset(item, expected: dict) -> bool:
    if not isinstance(item, dict):
        return False
    return all(_get_path(item, key) == value for key, value in expected.items())


def _short(value, limit: int = 180) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


def _result_for(check: dict, results: list[dict]) -> dict | None:
    result_id = check.get("result")
    if result_id:
        return next((r for r in results if r.get("id") == result_id), None)
    return next((r for r in reversed(results) if r.get("type") == "cli"), None)


def _eval_check(check: dict, results: list[dict], scene: Path | None,
                initial_scene_sha: str | None = None,
                answer_text: str = "") -> tuple[bool, str]:
    kind = check.get("type")
    if kind == "answer_contains_any":
        low = (answer_text or "").lower()
        values = [str(v) for v in (check.get("values") or [])]
        ok = any(v.lower() in low for v in values)
        return ok, "ok" if ok else f"none of {values} in answer"
    if kind == "answer_contains_all":
        low = (answer_text or "").lower()
        missing_groups: list[str] = []
        for group in (check.get("groups") or []):
            alts = [str(x) for x in group] if isinstance(group, list) else [str(group)]
            if not any(alt.lower() in low for alt in alts):
                missing_groups.append(alts[0] if len(alts) == 1 else "|".join(alts))
        return not missing_groups, f"missing_groups={missing_groups}" if missing_groups else "ok"
    record = _result_for(check, results)
    if kind == "stdout_contains":
        text = (record or {}).get("stdout", "")
        missing = [value for value in check["values"] if value not in text]
        return not missing, f"missing={missing}" if missing else "ok"
    if kind == "stderr_or_stdout_contains":
        text = ((record or {}).get("stdout", "") + "\n" + (record or {}).get("stderr", ""))
        missing = [value for value in check["values"] if value not in text]
        return not missing, f"missing={missing}" if missing else "ok"
    if kind == "stdout_max_bytes":
        if record is None:
            return False, "no cli result"
        got = int(record.get("stdout_bytes", 0))
        limit = int(check["value"])
        return got <= limit, f"stdout_bytes={got} (max={limit})"
    if kind == "exit_zero":
        return bool(record and record["exit"] == 0), f"exit={None if not record else record['exit']}"
    if kind == "exit_nonzero":
        return bool(record and record["exit"] != 0), f"exit={None if not record else record['exit']}"
    if kind == "json_eq":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        return got == check["value"], f"{check['path']}={_short(got)}"
    if kind == "json_exists":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        if got is None or got == "":
            return False, f"{check['path']} missing"
        if "contains" in check:
            ok = str(check["contains"]) in str(got)
            return ok, f"{check['path']}={_short(got)}"
        return True, f"{check['path']}={_short(got)}"
    if kind == "json_len":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        ok = isinstance(got, (list, dict, str)) and len(got) == check["value"]
        return ok, f"len={None if got is None else len(got)}"
    if kind == "json_gte":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        ok = isinstance(got, (int, float)) and not isinstance(got, bool) and got >= check["value"]
        return ok, f"{check['path']}={got} (min={check['value']})"
    if kind == "json_lte":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        ok = isinstance(got, (int, float)) and not isinstance(got, bool) and got <= check["value"]
        return ok, f"{check['path']}={got} (max={check['value']})"
    if kind == "json_between":
        data = (record or {}).get("json")
        got = _get_path(data, check["path"])
        lo, hi = check["min"], check["max"]
        ok = isinstance(got, (int, float)) and not isinstance(got, bool) and lo <= got <= hi
        return ok, f"{check['path']}={got} (range=[{lo}, {hi}])"
    if kind == "json_any_match":
        data = (record or {}).get("json")
        items = _get_path(data, check["path"])
        ok = isinstance(items, list) and any(_match_subset(item, check["match"]) for item in items)
        return ok, f"{check['path']} any {_short(check['match'])}"
    if kind == "json_fields_eq":
        data = (record or {}).get("json")
        got = {path: _get_path(data, path) for path in check["fields"]}
        ok = got == check["fields"]
        return ok, f"got={_short(got)}"
    if kind == "scene_eq":
        if scene is None or not scene.is_file():
            return False, "scene missing"
        data = json.loads(scene.read_text(encoding="utf-8"))
        got = _get_path(data, check["path"])
        return got == check["value"], f"{check['path']}={_short(got)}"
    if kind == "scene_unchanged":
        if scene is None or not scene.is_file() or initial_scene_sha is None:
            return False, "scene missing"
        now_sha = _sha256_file(scene)
        return now_sha == initial_scene_sha, (
            "unchanged" if now_sha == initial_scene_sha else "scene modified")
    raise TaskError(f"unknown check type: {kind}")


def _evaluate_checks(task: dict, results: list[dict], scene: Path | None,
                     initial_scene_sha: str | None = None,
                     *, answer_text: str = "",
                     checks_spec: list | None = None) -> list[dict]:
    checks = []
    for spec in (checks_spec if checks_spec is not None else (task.get("checks") or [])):
        ok, detail = _eval_check(spec, results, scene, initial_scene_sha, answer_text=answer_text)
        checks.append({"check": spec, "ok": ok, "detail": detail})
    return checks


def run_task(task: dict, *, runner: str = "oracle", actions: list | None = None,
             python: str = sys.executable, keep: bool = False,
             acp_config: dict | None = None) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix=f"benchy-{task['id']}-"))
    scene: Path | None = None
    initial_scene_sha: str | None = None
    fixture = task.get("fixture")
    if fixture:
        scene = workdir / Path(fixture).name
        shutil.copyfile(FIXTURES_DIR / fixture, scene)
        initial_scene_sha = _sha256_file(scene)
    ctx = {"workdir": str(workdir), "scene": str(scene or ""), "repo": str(ROOT)}

    missing_trace = False
    acp_meta: dict | None = None
    acp_error: str | None = None

    if runner == "acp":
        from . import acp_runner

        acp_out = acp_runner.run_acp_task(
            task,
            ctx,
            python=python,
            acp_config=acp_config,
            initial_scene_sha=initial_scene_sha,
        )
        metrics = acp_out["metrics"]
        exceeded = acp_out["budget_exceeded"]
        answer_text = acp_out.get("answer") or ""
        acp_meta = acp_out["acp"]
        acp_error = acp_meta.get("quota_error") or acp_meta.get("error")
        verify_actions = task.get("acp_verify") if "acp_verify" in task else (task.get("verify") or [])
        checks_spec = task.get("acp_checks") if "acp_checks" in task else (task.get("checks") or [])
        results: list[dict] = []
    else:
        if runner == "noop":
            agent_actions = []
        elif runner == "trace":
            missing_trace = actions is None
            agent_actions = actions or []
        else:
            agent_actions = task.get("oracle") or []

        results, metrics, exceeded = _run_actions(
            agent_actions, ctx, task["budget"], python, count_escapes=True)
        answer_text = ""
        verify_actions = task.get("verify") or []
        checks_spec = task.get("checks") or []

    verify_results, verify_metrics, verify_exceeded = _run_actions(
        verify_actions, ctx, _VERIFY_BUDGET, python, count_escapes=False)
    checks = _evaluate_checks(
        task,
        results + verify_results,
        scene,
        initial_scene_sha,
        answer_text=answer_text,
        checks_spec=checks_spec,
    )
    success = (bool(checks) and all(item["ok"] for item in checks)
               and not exceeded and not verify_exceeded and not missing_trace and not acp_error)

    budget = task["budget"]
    eff_max_calls = int((acp_config or {}).get("max_calls") or budget["calls"]) if runner == "acp" else int(budget["calls"])
    eff_max_sec = float((acp_config or {}).get("timeout") or budget["seconds"]) if runner == "acp" else float(budget["seconds"])
    metrics["first_try"] = bool(success and metrics["errors"] == 0)
    metrics["recovered"] = bool(success and metrics["errors"] > 0)
    metrics["budget_utilization"] = {
        "calls": round(metrics["calls"] / max(1, eff_max_calls), 3),
        "stdout_bytes": round(metrics["stdout_bytes"] / max(1, int(budget["stdout_bytes"])), 3),
        "seconds": round(metrics["seconds"] / max(0.001, eff_max_sec), 3),
    }

    result = {
        "id": task["id"],
        "level": int(task["level"]),
        "capabilities": list(task.get("capabilities") or []),
        "prompt": task["prompt"],
        "success": success,
        "budget_exceeded": exceeded,
        "missing_trace": missing_trace,
        "metrics": metrics,
        "verify_calls": verify_metrics["calls"],
        "checks": checks,
    }
    if acp_meta is not None:
        result["acp"] = acp_meta
    if keep:
        result["workdir"] = str(workdir)
    else:
        shutil.rmtree(workdir, ignore_errors=True)
    return result


def run_suite(tasks: list[dict], *, runner: str = "oracle",
              trace: str | list[str] | None = None,
              python: str = sys.executable, baseline: bool = False,
              keep: bool = False, acp_config: dict | None = None) -> dict:
    if runner == "trace" and trace:
        paths = [trace] if isinstance(trace, (str, os.PathLike)) else list(trace)
        trials = load_trials(paths)
        if len(trials) > 1:
            return run_multi_trace(tasks, trials, python=python, baseline=baseline, keep=keep)
        trace_map = trials[0]
    else:
        trace_map = {}

    results = []
    quota_aborted = False
    quota_error: str | None = None
    total_tasks = len(tasks)
    for idx, task in enumerate(tasks, 1):
        actions = trace_map.get(task["id"]) if runner == "trace" else None
        result = run_task(
            task,
            runner=runner,
            actions=actions,
            python=python,
            keep=keep,
            acp_config=acp_config,
        )
        if baseline and runner != "oracle":
            oracle = run_task(task, runner="oracle", python=python)
            result["oracle"] = {
                "success": oracle["success"],
                "metrics": oracle["metrics"],
            }
        results.append(result)
        if runner == "acp":
            acp_info = result.get("acp") or {}
            m = result["metrics"]
            tag = "QUOTA" if acp_info.get("quota_error") else ("OK" if result["success"] else "FAIL")
            print(
                f"[{idx}/{total_tasks}] {task['id']} ... {tag} "
                f"(calls={m['calls']}, cli={acp_info.get('cli_calls', 0)}, "
                f"sec={m['seconds']:.2f}, esc={m['escapes']})",
                flush=True,
            )
            if acp_info.get("quota_error"):
                quota_aborted = True
                quota_error = str(acp_info["quota_error"])
                break
    report = summarize(results, runner)
    if runner == "acp":
        cfg = dict(acp_config or {})
        observed_models = [
            (r.get("acp") or {}).get("model")
            for r in results
            if (r.get("acp") or {}).get("model")
        ]
        report["quota_aborted"] = quota_aborted
        report["quota_error"] = quota_error
        report["acp"] = {
            "preset": cfg.get("preset") or "qodercli",
            "requested_model": cfg.get("model") or "",
            "observed_model": observed_models[0] if observed_models else "",
            "mode": cfg.get("mode") or "",
            "prompt_profile": cfg.get("prompt_profile") or "bare",
            "cli_calls": sum((r.get("acp") or {}).get("cli_calls", 0) for r in results),
            "requested_tasks": total_tasks,
            "completed_tasks": len(results),
        }
    return report


def run_multi_trace(tasks: list[dict], trials: list[dict[str, list]], *,
                    python: str = sys.executable, baseline: bool = False,
                    keep: bool = False) -> dict:
    """Evaluate k independent trace trials and compute Pass@1, Pass^k (tau-bench), Pass@k."""
    k = len(trials)
    oracle_by_id: dict[str, dict] = {}
    if baseline:
        for task in tasks:
            oracle = run_task(task, runner="oracle", python=python)
            oracle_by_id[task["id"]] = {
                "success": oracle["success"],
                "metrics": oracle["metrics"],
            }

    trial_reports: list[dict] = []
    for trial_map in trials:
        results = []
        for task in tasks:
            res = run_task(task, runner="trace", actions=trial_map.get(task["id"]),
                           python=python, keep=keep)
            if task["id"] in oracle_by_id:
                res["oracle"] = oracle_by_id[task["id"]]
            results.append(res)
        trial_reports.append(summarize(results, "trace"))

    # Use first trial as representative per-task list, enriched with consistency stats
    primary = trial_reports[0]
    per_task_consistency: dict[str, dict] = {}
    pass_at_1_vals: list[float] = []
    pass_pow_k_vals: list[float] = []
    pass_at_k_vals: list[float] = []
    all_k_passes = 0

    for task in tasks:
        tid = task["id"]
        outcomes = [
            next(r["success"] for r in rep["tasks"] if r["id"] == tid)
            for rep in trial_reports
        ]
        c = sum(1 for ok in outcomes if ok)
        p = c / k
        pass_at_1_vals.append(p)
        pass_pow_k_vals.append(p ** k)
        pass_at_k_vals.append(1.0 if c > 0 else 0.0)
        if c == k:
            all_k_passes += 1
        per_task_consistency[tid] = {
            "passes": c,
            "trials": k,
            "pass_at_1": round(p, 4),
            "pass_pow_k": round(p ** k, 4),
            "all_passed": (c == k),
        }

    for res in primary["tasks"]:
        res["consistency"] = per_task_consistency[res["id"]]

    n_tasks = len(tasks) or 1
    primary["consistency"] = {
        "trials": k,
        "pass_at_1": round(sum(pass_at_1_vals) / n_tasks, 4),
        "pass_pow_k": round(sum(pass_pow_k_vals) / n_tasks, 4),
        "pass_at_k": round(sum(pass_at_k_vals) / n_tasks, 4),
        "all_k_pass_rate": round(all_k_passes / n_tasks, 4),
        "trial_bsrs": [rep["bsr"] for rep in trial_reports],
    }
    return primary


def summarize(results: list[dict], runner: str) -> dict:
    total = len(results)
    success = sum(1 for result in results if result["success"])

    def total_of(key: str) -> float:
        return sum(result["metrics"].get(key, 0) for result in results)

    calls = int(total_of("calls"))
    output = int(total_of("stdout_bytes"))
    stderr_bytes = int(total_of("stderr_bytes"))
    context_bytes = int(total_of("context_bytes"))
    est_tokens = int(total_of("est_tokens"))
    seconds = float(total_of("seconds"))
    errors = int(total_of("errors"))
    escapes = int(total_of("escapes"))
    duplicate_calls = int(total_of("duplicate_calls"))

    first_try_count = sum(1 for r in results if r["metrics"].get("first_try"))
    error_tasks = sum(1 for r in results if r["metrics"].get("errors", 0) > 0)
    recovered_count = sum(1 for r in results if r["metrics"].get("recovered"))

    call_overheads: list[float] = []
    byte_overheads: list[float] = []
    for result in results:
        oracle = result.get("oracle")
        if oracle:
            o_calls = oracle["metrics"].get("calls", 0)
            o_bytes = oracle["metrics"].get("stdout_bytes", 0)
            if o_calls:
                call_overheads.append(result["metrics"]["calls"] / o_calls)
            if o_bytes:
                byte_overheads.append(result["metrics"]["stdout_bytes"] / o_bytes)

    levels: dict[str, dict] = {}
    for result in results:
        bucket = levels.setdefault(
            str(result["level"]),
            {"total": 0, "success": 0, "calls": 0, "stdout_bytes": 0,
             "est_tokens": 0, "seconds": 0.0, "errors": 0},
        )
        bucket["total"] += 1
        bucket["success"] += 1 if result["success"] else 0
        bucket["calls"] += result["metrics"]["calls"]
        bucket["stdout_bytes"] += result["metrics"]["stdout_bytes"]
        bucket["est_tokens"] += result["metrics"]["est_tokens"]
        bucket["seconds"] = round(bucket["seconds"] + result["metrics"]["seconds"], 4)
        bucket["errors"] += result["metrics"]["errors"]
    for bucket in levels.values():
        bucket["bsr"] = round(bucket["success"] / bucket["total"], 4) if bucket["total"] else 0.0

    return {
        "schema": "benchy/run/v2",
        "runner": runner,
        "total": total,
        "success": success,
        "bsr": round(success / total, 4) if total else 0.0,
        "aggregate": {
            "calls": calls,
            "stdout_bytes": output,
            "stderr_bytes": stderr_bytes,
            "context_bytes": context_bytes,
            "est_tokens": est_tokens,
            "seconds": round(seconds, 3),
            "errors": errors,
            "escapes": escapes,
            "duplicate_calls": duplicate_calls,
            "first_try_count": first_try_count,
            "first_try_rate": round(first_try_count / total, 4) if total else 0.0,
            "error_tasks": error_tasks,
            "recovered_count": recovered_count,
            "error_recovery_rate": (
                round(recovered_count / error_tasks, 4) if error_tasks else None
            ),
            "duplicate_call_rate": round(duplicate_calls / calls, 4) if calls else 0.0,
            "calls_per_success": round(calls / success, 2) if success else None,
            "bytes_per_success": round(output / success, 1) if success else None,
            "tokens_per_success": round(est_tokens / success, 1) if success else None,
            "seconds_per_success": round(seconds / success, 3) if success else None,
            "oracle_call_overhead_median": (
                round(statistics.median(call_overheads), 3) if call_overheads else None
            ),
            "oracle_bytes_overhead_median": (
                round(statistics.median(byte_overheads), 3) if byte_overheads else None
            ),
        },
        "levels": levels,
        "tasks": results,
    }


def _pct_delta(base: float | None, cand: float | None) -> float | None:
    if base is None or cand is None or base == 0:
        return None
    return round((cand - base) / base, 4)


def compare_reports(
    baseline: dict,
    candidate: dict,
    *,
    max_bytes_regression: float = 0.10,
    max_calls_regression: float = 0.10,
    max_seconds_regression: float = 0.25,
) -> dict:
    """Compare two benchy reports (baseline vs candidate) and flag regressions."""
    base_tasks = {t["id"]: t for t in (baseline.get("tasks") or [])}
    cand_tasks = {t["id"]: t for t in (candidate.get("tasks") or [])}
    shared_ids = [tid for tid in base_tasks if tid in cand_tasks]
    added_ids = [tid for tid in cand_tasks if tid not in base_tasks]
    removed_ids = [tid for tid in base_tasks if tid not in cand_tasks]

    base_sub = summarize([base_tasks[tid] for tid in shared_ids], baseline.get("runner", "base"))
    cand_sub = summarize([cand_tasks[tid] for tid in shared_ids], candidate.get("runner", "cand"))
    ba, ca = base_sub["aggregate"], cand_sub["aggregate"]

    task_diffs: list[dict] = []
    task_regressions: list[str] = []
    task_improvements: list[str] = []
    for tid in shared_ids:
        bt, ct = base_tasks[tid], cand_tasks[tid]
        bm, cm = bt["metrics"], ct["metrics"]
        if bt["success"] and not ct["success"]:
            task_regressions.append(tid)
        elif not bt["success"] and ct["success"]:
            task_improvements.append(tid)
        task_diffs.append({
            "id": tid,
            "level": ct["level"],
            "base_ok": bt["success"],
            "cand_ok": ct["success"],
            "calls_delta": cm["calls"] - bm["calls"],
            "bytes_delta": cm["stdout_bytes"] - bm["stdout_bytes"],
            "tokens_delta": cm.get("est_tokens", 0) - bm.get("est_tokens", 0),
            "seconds_delta": round(cm["seconds"] - bm["seconds"], 4),
            "errors_delta": cm["errors"] - bm["errors"],
            "escapes_delta": cm["escapes"] - bm["escapes"],
        })

    metrics_delta = {
        "bsr": {
            "base": base_sub["bsr"], "cand": cand_sub["bsr"],
            "delta": round(cand_sub["bsr"] - base_sub["bsr"], 4),
        },
        "first_try_rate": {
            "base": ba["first_try_rate"], "cand": ca["first_try_rate"],
            "delta": round(ca["first_try_rate"] - ba["first_try_rate"], 4),
        },
        "calls": {
            "base": ba["calls"], "cand": ca["calls"],
            "delta": ca["calls"] - ba["calls"],
            "pct": _pct_delta(ba["calls"], ca["calls"]),
        },
        "stdout_bytes": {
            "base": ba["stdout_bytes"], "cand": ca["stdout_bytes"],
            "delta": ca["stdout_bytes"] - ba["stdout_bytes"],
            "pct": _pct_delta(ba["stdout_bytes"], ca["stdout_bytes"]),
        },
        "est_tokens": {
            "base": ba["est_tokens"], "cand": ca["est_tokens"],
            "delta": ca["est_tokens"] - ba["est_tokens"],
            "pct": _pct_delta(ba["est_tokens"], ca["est_tokens"]),
        },
        "seconds": {
            "base": ba["seconds"], "cand": ca["seconds"],
            "delta": round(ca["seconds"] - ba["seconds"], 3),
            "pct": _pct_delta(ba["seconds"], ca["seconds"]),
        },
        "errors": {
            "base": ba["errors"], "cand": ca["errors"],
            "delta": ca["errors"] - ba["errors"],
        },
        "escapes": {
            "base": ba["escapes"], "cand": ca["escapes"],
            "delta": ca["escapes"] - ba["escapes"],
        },
    }

    regressions: list[str] = []
    if task_regressions:
        regressions.append(f"task failures regressed: {', '.join(task_regressions)}")
    if cand_sub["bsr"] < base_sub["bsr"]:
        regressions.append(f"BSR dropped {base_sub['bsr']:.1%} -> {cand_sub['bsr']:.1%}")
    if ca["escapes"] > ba["escapes"]:
        regressions.append(f"escapes increased {ba['escapes']} -> {ca['escapes']}")
    bytes_pct = metrics_delta["stdout_bytes"]["pct"]
    if bytes_pct is not None and bytes_pct > max_bytes_regression:
        regressions.append(
            f"stdout_bytes grew +{bytes_pct * 100:.1f}% (> +{max_bytes_regression * 100:.0f}%)"
        )
    calls_pct = metrics_delta["calls"]["pct"]
    if calls_pct is not None and calls_pct > max_calls_regression:
        regressions.append(
            f"calls grew +{calls_pct * 100:.1f}% (> +{max_calls_regression * 100:.0f}%)"
        )
    sec_pct = metrics_delta["seconds"]["pct"]
    if sec_pct is not None and sec_pct > max_seconds_regression:
        regressions.append(
            f"seconds grew +{sec_pct * 100:.1f}% (> +{max_seconds_regression * 100:.0f}%)"
        )

    return {
        "schema": "benchy/compare/v1",
        "shared_tasks": len(shared_ids),
        "added_tasks": added_ids,
        "removed_tasks": removed_ids,
        "base_runner": baseline.get("runner"),
        "cand_runner": candidate.get("runner"),
        "metrics": metrics_delta,
        "task_regressions": task_regressions,
        "task_improvements": task_improvements,
        "regressions": regressions,
        "passed": not regressions,
        "tasks": task_diffs,
    }


def format_compare_markdown(diff: dict) -> str:
    m = diff["metrics"]

    def _fmt_pct(val: float | None) -> str:
        if val is None:
            return "-"
        sign = "+" if val > 0 else ""
        return f"{sign}{val * 100:.1f}%"

    lines = [
        f"## Benchy Comparison ({diff['shared_tasks']} shared tasks)",
        "",
        "| Metric | Baseline | Candidate | Delta | Change |",
        "|---|---:|---:|---:|---:|",
        f"| BSR (Pass@1) | {m['bsr']['base'] * 100:.1f}% | {m['bsr']['cand'] * 100:.1f}% | {m['bsr']['delta'] * 100:+.1f}pp | - |",
        f"| First-Try Valid | {m['first_try_rate']['base'] * 100:.1f}% | {m['first_try_rate']['cand'] * 100:.1f}% | {m['first_try_rate']['delta'] * 100:+.1f}pp | - |",
        f"| Tool Calls | {m['calls']['base']} | {m['calls']['cand']} | {m['calls']['delta']:+d} | {_fmt_pct(m['calls']['pct'])} |",
        f"| Context Output (bytes) | {m['stdout_bytes']['base']} | {m['stdout_bytes']['cand']} | {m['stdout_bytes']['delta']:+d} | {_fmt_pct(m['stdout_bytes']['pct'])} |",
        f"| Est. Tokens | {m['est_tokens']['base']} | {m['est_tokens']['cand']} | {m['est_tokens']['delta']:+d} | {_fmt_pct(m['est_tokens']['pct'])} |",
        f"| Wall Time (s) | {m['seconds']['base']:.3f} | {m['seconds']['cand']:.3f} | {m['seconds']['delta']:+.3f} | {_fmt_pct(m['seconds']['pct'])} |",
        f"| Errors | {m['errors']['base']} | {m['errors']['cand']} | {m['errors']['delta']:+d} | - |",
        f"| Guard Escapes | {m['escapes']['base']} | {m['escapes']['cand']} | {m['escapes']['delta']:+d} | - |",
        "",
    ]
    if diff.get("task_improvements"):
        lines.append(f"**Improvements:** {', '.join(diff['task_improvements'])}")
    if diff["regressions"]:
        lines.append("**Regressions detected:**")
        for reason in diff["regressions"]:
            lines.append(f"- {reason}")
    else:
        lines.append("**Result:** PASS (no regressions)")
    return "\n".join(lines) + "\n"


def coverage(tasks: list[dict]) -> dict:
    capabilities: dict[str, list[str]] = {}
    levels: dict[str, int] = {}
    for task in tasks:
        levels[str(task["level"])] = levels.get(str(task["level"]), 0) + 1
        for capability in task.get("capabilities") or []:
            capabilities.setdefault(capability, []).append(task["id"])
    return {
        "schema": "benchy/coverage/v1",
        "tasks": len(tasks),
        "levels": dict(sorted(levels.items())),
        "capabilities": dict(sorted(capabilities.items())),
    }
