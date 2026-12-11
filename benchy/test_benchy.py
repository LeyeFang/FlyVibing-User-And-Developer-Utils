"""Offline self-tests for Benchy harness, metrics, multi-trial pass^k, and comparator."""

from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

TOOLS_ROOT = Path(__file__).resolve().parents[1]
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

from benchy import acp_runner, cli, harness  # noqa: E402

_failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'OK' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        _failures.append(name)


def test_task_loading_and_coverage() -> None:
    tasks = harness.load_tasks([0, 1, 2, 3])
    check("load L0-L3 yields 20 tasks", len(tasks) == 20, f"got {len(tasks)}")
    cov = harness.coverage(tasks)
    check("coverage levels 0..3 present",
          set(cov["levels"].keys()) == {"0", "1", "2", "3"}, str(cov["levels"]))
    check("neuro paradigm capabilities tagged",
          all(c in cov["capabilities"] for c in (
              "paradigm.ssvep", "paradigm.motor_imagery", "paradigm.cue_window",
              "error.recovery", "safety.optimistic_lock")),
          str(sorted(cov["capabilities"])))


def test_token_estimator() -> None:
    check("empty string -> 0 tokens", harness.estimate_tokens("") == 0)
    ascii_tok = harness.estimate_tokens("a" * 40)
    cjk_tok = harness.estimate_tokens("神经工程" * 10)
    check("ascii 40 chars -> 10 tokens", ascii_tok == 10, f"got {ascii_tok}")
    check("cjk 40 chars -> 60 tokens", cjk_tok == 60, f"got {cjk_tok}")


def test_oracle_and_noop_baselines() -> None:
    tasks = harness.load_tasks([0, 1, 2, 3])
    oracle = harness.run_suite(tasks, runner="oracle")
    check("oracle schema v2", oracle["schema"] == "benchy/run/v2")
    check("oracle passes 20/20", oracle["success"] == 20 and oracle["bsr"] == 1.0,
          f"{oracle['success']}/{oracle['total']}")
    agg = oracle["aggregate"]
    check("oracle zero escapes", agg["escapes"] == 0)
    check("oracle error_recovery_rate == 1.0", agg["error_recovery_rate"] == 1.0,
          str(agg["error_recovery_rate"]))
    check("oracle est_tokens > 0", agg["est_tokens"] > 0, str(agg["est_tokens"]))

    noop = harness.run_suite(tasks, runner="noop", baseline=False)
    check("noop passes 0/20", noop["success"] == 0 and noop["bsr"] == 0.0,
          f"{noop['success']}/{noop['total']}")


def test_multi_trial_pass_pow_k() -> None:
    tasks = harness.load_tasks([0])[:2]
    t0, t1 = tasks[0], tasks[1]
    # Trial 1: both pass; Trial 2: t0 passes, t1 fails
    trial1 = {t0["id"]: t0["oracle"], t1["id"]: t1["oracle"]}
    trial2 = {t0["id"]: t0["oracle"], t1["id"]: []}
    with tempfile.TemporaryDirectory() as td:
        p1 = Path(td) / "t1.json"
        p2 = Path(td) / "t2.json"
        p1.write_text(json.dumps(trial1), encoding="utf-8")
        p2.write_text(json.dumps(trial2), encoding="utf-8")
        rep = harness.run_suite(tasks, runner="trace", trace=[str(p1), str(p2)], baseline=True)
    cons = rep.get("consistency") or {}
    check("multi-trial k=2", cons.get("trials") == 2, str(cons))
    # t0: p=1.0, p^2=1.0; t1: p=0.5, p^2=0.25 -> mean pass@1=0.75, pass^2=0.625, all_k=0.5
    check("pass@1 == 0.75", cons.get("pass_at_1") == 0.75, str(cons))
    check("pass^k == 0.625", cons.get("pass_pow_k") == 0.625, str(cons))
    check("pass@k == 1.0", cons.get("pass_at_k") == 1.0, str(cons))
    check("all_k == 0.5", cons.get("all_k_pass_rate") == 0.5, str(cons))
    check("oracle bytes overhead populated",
          rep["aggregate"].get("oracle_bytes_overhead_median") is not None)


def test_compare_reports_and_regression_gate() -> None:
    tasks = harness.load_tasks([0])[:2]
    base = harness.run_suite(tasks, runner="oracle")
    cand_ok = copy.deepcopy(base)
    diff_ok = harness.compare_reports(base, cand_ok)
    check("identical compare passes", diff_ok["passed"] is True and not diff_ok["regressions"])

    # Simulate context bloat (+50%) + task failure regression
    cand_bad = copy.deepcopy(base)
    cand_bad["tasks"][0]["success"] = False
    cand_bad["tasks"][1]["metrics"]["stdout_bytes"] *= 2
    cand_bad["tasks"][1]["metrics"]["escapes"] = 1
    diff_bad = harness.compare_reports(base, cand_bad)
    check("regression detected", diff_bad["passed"] is False)
    check("task regression listed", tasks[0]["id"] in diff_bad["task_regressions"])
    md = harness.format_compare_markdown(diff_bad)
    check("markdown contains table & regressions",
          "| BSR (Pass@1) |" in md and "Regressions detected:" in md)

    with tempfile.TemporaryDirectory() as td:
        bp = Path(td) / "base.json"
        cp = Path(td) / "cand.json"
        bp.write_text(json.dumps(base), encoding="utf-8")
        cp.write_text(json.dumps(cand_bad), encoding="utf-8")
        rc = cli.main(["compare", str(bp), str(cp), "--fail-on-regression"])
        check("cli compare --fail-on-regression returns 1", rc == 1, f"got {rc}")


def _write_mock_acp_script(path: Path) -> None:
    script = '''
import json
import os
import subprocess
import sys
from pathlib import Path

mode = sys.argv[1] if len(sys.argv) > 1 else "valid"

def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\\n")
    sys.stdout.flush()

def recv():
    line = sys.stdin.readline()
    if not line:
        return None
    return json.loads(line)

cwd = os.getcwd()
for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    msg = json.loads(line)
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": 1, "agentInfo": {"name": "mock-acp", "version": "1.0"}}})
    elif method == "session/new":
        cwd = params.get("cwd") or cwd
        send({"jsonrpc": "2.0", "id": mid, "result": {
            "sessionId": "sess-mock-1",
            "models": {"currentModelId": "m-default", "availableModels": [{"modelId": "m-default"}, {"modelId": "m-free"}]},
            "modes": {"currentModeId": "default", "availableModes": [{"id": "default"}, {"id": "yolo"}]},
        }})
    elif method == "session/set_model":
        send({"jsonrpc": "2.0", "id": mid, "result": {}})
    elif method == "session/set_mode":
        send({"jsonrpc": "2.0", "id": mid, "result": {}})
    elif method == "session/prompt":
        sid = params.get("sessionId")
        if mode == "quota":
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": "HTTP 429 Too Many Requests: quota exceeded"}})
            continue

        # Request permission first
        send({
            "jsonrpc": "2.0",
            "id": 9001,
            "method": "session/request_permission",
            "params": {
                "sessionId": sid,
                "toolCall": {"toolCallId": "tc1", "title": "Run command", "kind": "execute"},
                "options": [{"optionId": "allow_once", "kind": "allow_once", "name": "Allow"}],
            },
        })
        perm_reply = recv()
        if not perm_reply or perm_reply.get("result", {}).get("outcome", {}).get("outcome") != "selected":
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32001, "message": "permission rejected"}})
            continue

        scene_candidates = sorted(Path(cwd).glob("*.scene"))
        scene_file = scene_candidates[0] if scene_candidates else Path(cwd) / "scene.scene"
        if mode == "escape" and scene_file.is_file():
            data = json.loads(scene_file.read_text(encoding="utf-8"))
            data["scene"]["node_graph"]["nodes"]["204"]["props"]["value"] = 90
            scene_file.write_text(json.dumps(data), encoding="utf-8")
            send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
                "sessionUpdate": "tool_call", "toolCallId": "tc_esc", "title": f"Edit {scene_file.name}",
                "kind": "edit", "status": "completed",
                "rawInput": {"filePath": str(scene_file)},
                "locations": [{"path": str(scene_file)}],
            }}})
            send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
                "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "Updated directly"}
            }}})
            send({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "end_turn"}})
            continue

        if scene_file.is_file():
            ops_file = Path(cwd) / "ops.json"
            ops_file.write_text(json.dumps([{"op": "set_props", "node": "@one", "props": {"value": 90}}]), encoding="utf-8")
            cmd = [sys.executable, "-m", "flyvibing_node_editor.cli", "apply-ops", "--scene", str(scene_file), "--ops", str(ops_file), "--write"]
            proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
            send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
                "sessionUpdate": "tool_call", "toolCallId": "tc_cli", "title": "Run CLI apply-ops",
                "kind": "execute", "status": "completed" if proc.returncode == 0 else "failed",
                "rawInput": {"command": " ".join(cmd)},
                "rawOutput": proc.stdout,
            }}})
            answer = "已通过 CLI 将 @one 修改为 90。"
        else:
            cmd = [sys.executable, "-m", "flyvibing_node_editor.cli", "rules", "Connection Rules"]
            proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
            send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
                "sessionUpdate": "tool_call", "toolCallId": "tc_cli", "title": "Run CLI rules",
                "kind": "execute", "status": "completed" if proc.returncode == 0 else "failed",
                "rawInput": {"command": " ".join(cmd)},
                "rawOutput": proc.stdout,
            }}})
            answer = "exec 与 data 不能交叉连接，单个输入引脚只允许一个来源。"

        send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
            "sessionUpdate": "usage_update", "totalTokens": 120
        }}})
        send({"jsonrpc": "2.0", "method": "session/update", "params": {"sessionId": sid, "update": {
            "sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": answer}
        }}})
        send({"jsonrpc": "2.0", "id": mid, "result": {"stopReason": "end_turn"}})
'''
    path.write_text(script.strip() + "\n", encoding="utf-8")


def test_mock_acp_runner_and_guards() -> None:
    with tempfile.TemporaryDirectory() as td:
        mock_py = Path(td) / "mock_acp.py"
        _write_mock_acp_script(mock_py)

        tasks = harness.load_tasks([0, 2], task_ids=["l0-rules-connection", "l2-set-constant"])
        valid_rep = harness.run_suite(
            tasks,
            runner="acp",
            baseline=True,
            acp_config={
                "preset": "custom",
                "command": sys.executable,
                "args": [str(mock_py), "valid"],
                "model": "m-free",
                "mode": "yolo",
                "prompt_profile": "flyvibing",
            },
        )
        check("mock ACP valid passes 2/2",
              valid_rep["success"] == 2 and valid_rep["bsr"] == 1.0,
              str(valid_rep))
        check("mock ACP zero escapes", valid_rep["aggregate"]["escapes"] == 0)
        check("mock ACP recorded cli_calls >= 2",
              valid_rep["acp"]["cli_calls"] >= 2, str(valid_rep["acp"]))
        check("mock ACP active model verified",
              valid_rep["acp"]["observed_model"] == "m-free", str(valid_rep["acp"]))

        l2_task = harness.load_tasks([2], task_ids=["l2-set-constant"])
        esc_rep = harness.run_suite(
            l2_task,
            runner="acp",
            baseline=False,
            acp_config={
                "preset": "custom",
                "command": sys.executable,
                "args": [str(mock_py), "escape"],
                "prompt_profile": "bare",
            },
        )
        check("mock ACP detects raw .scene escape",
              esc_rep["aggregate"]["escapes"] >= 1, str(esc_rep["aggregate"]))

        comp_diff = harness.compare_reports(valid_rep, esc_rep)
        check("compare_reports flags ACP escape increase",
              comp_diff["passed"] is False and any("escapes" in r for r in comp_diff["regressions"]),
              str(comp_diff["regressions"]))

        quota_rep = harness.run_suite(
            tasks,
            runner="acp",
            baseline=False,
            acp_config={
                "preset": "custom",
                "command": sys.executable,
                "args": [str(mock_py), "quota"],
                "prompt_profile": "bare",
            },
        )
        check("mock ACP quota aborts immediately on task 1",
              quota_rep.get("quota_aborted") is True
              and quota_rep["acp"]["completed_tasks"] == 1
              and quota_rep["success"] == 0,
              str(quota_rep))


def test_patch_ops_reference_and_v2_profile() -> None:
    from flyvibing_node_editor import rule_sections

    out = rule_sections.outline()
    check("rules outline stays under 4000 bytes",
          len(out.encode("utf-8")) < 4000, f"bytes={len(out.encode('utf-8'))}")
    sec = rule_sections.section("Patch Ops Reference") or ""
    check("Patch Ops Reference covers add_node/set_props/add_group/mode=pin",
          all(k in sec for k in ("add_node", "set_props", "add_group", "pin")),
          f"len={len(sec)}")
    v2 = acp_runner.PROMPT_PROFILES.get("flyvibing_v2") or ""
    check("flyvibing_v2 profile exists and cites IN PLACE + Patch Ops Reference",
          "flyvibing_v2" in acp_runner.PROMPT_PROFILES
          and "IN PLACE" in v2 and "Patch Ops Reference" in v2,
          f"len={len(v2)}")


def test_ergonomics_and_harness_fixes() -> None:
    mi_task = harness.load_tasks([3], task_ids=["l3-paradigm-mi-build-sim"])[0]
    res = harness.run_task(mi_task, runner="noop", keep=True)
    try:
        wd = Path(res["workdir"])
        check("MI task stages fixture as mi_lab.scene", (wd / "mi_lab.scene").is_file(), str(list(wd.iterdir())))
    finally:
        shutil.rmtree(res["workdir"], ignore_errors=True)

    ro_cases = [
        'python -m flyvibing_node_editor.cli rules "Patch Ops Reference"',
        "python -m flyvibing_node_editor.cli patch --help",
        "python -m flyvibing_node_editor.cli apply --help",
        "python -m flyvibing_node_editor.cli patch --scene lab.scene --patch ops.json",
    ]
    for cmd in ro_cases:
        tc = {"title": cmd, "kind": "execute", "rawInput": {"command": cmd}}
        check(f"non-mutating CLI call: {cmd.split('cli ', 1)[1]}",
              not acp_runner._is_mutating_cli_call(tc), cmd)

    rw_cases = [
        "python -m flyvibing_node_editor.cli patch --scene lab.scene --patch ops.json --write",
        "python -m flyvibing_node_editor.cli apply --scene mi_lab.scene --graph g.json",
    ]
    for cmd in rw_cases:
        tc = {"title": cmd, "kind": "execute", "rawInput": {"command": cmd}}
        check(f"mutating CLI call: {cmd.split('cli ', 1)[1]}",
              acp_runner._is_mutating_cli_call(tc), cmd)

    tasks = harness.load_tasks([0])[:2]
    base = harness.run_suite(tasks, runner="oracle")
    cand = copy.deepcopy(base)
    base["tasks"][0]["success"] = False
    cand["tasks"][0]["success"] = True
    diff = harness.compare_reports(base, cand)
    md = harness.format_compare_markdown(diff)
    check("compare markdown prints Improvements line",
          f"**Improvements:** {tasks[0]['id']}" in md, md)


def main() -> int:
    print("=== Benchy Self-Test ===")
    test_task_loading_and_coverage()
    test_token_estimator()
    test_oracle_and_noop_baselines()
    test_multi_trial_pass_pow_k()
    test_compare_reports_and_regression_gate()
    test_mock_acp_runner_and_guards()
    test_patch_ops_reference_and_v2_profile()
    test_ergonomics_and_harness_fixes()
    print(f"=== Result: {'ALL PASS' if not _failures else f'{len(_failures)} FAILED'} ===")
    return 1 if _failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
