"""Benchy command line: run / compare / list / coverage for offline L0-L3 suites."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import harness


def _parse_levels(text: str) -> list[int]:
    levels = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        level = int(part)
        if level not in harness.SUPPORTED_LEVELS:
            raise ValueError(
                f"unsupported level: {level} (supported: {','.join(map(str, harness.SUPPORTED_LEVELS))})"
            )
        levels.append(level)
    if not levels:
        raise ValueError("no levels selected")
    return sorted(set(levels))


def _parse_tasks(text: str | None) -> list[str] | None:
    if not text:
        return None
    items = [part.strip() for part in str(text).split(",") if part.strip()]
    return items or None


def _fmt_bytes(value) -> str:
    if value is None:
        return "-"
    value = float(value)
    for unit in ("B", "KB", "MB"):
        if value < 1024 or unit == "MB":
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}B"
        value /= 1024
    return f"{value:.1f}MB"


def _overhead(result: dict) -> str:
    oracle = result.get("oracle")
    if not oracle:
        return "-"
    base = oracle["metrics"]["calls"]
    if not base:
        return "-"
    return f"{result['metrics']['calls'] / base:.2f}x"


def _print_report(report: dict) -> None:
    acp_hdr = report.get("acp")
    if isinstance(acp_hdr, dict):
        print(
            f"ACP preset={acp_hdr.get('preset')} model={acp_hdr.get('observed_model') or acp_hdr.get('requested_model') or '-'} "
            f"mode={acp_hdr.get('mode') or '-'} profile={acp_hdr.get('prompt_profile')} "
            f"cli_calls={acp_hdr.get('cli_calls', 0)}"
        )
    if report.get("quota_aborted"):
        print(f"WARNING quota_aborted: {report.get('quota_error')}")

    print(f"{'LVL':<4} {'TASK':<30} {'OK':<3} {'CALLS':>5} {'OUT':>8} {'TOK':>6} "
          f"{'SEC':>7} {'ERR':>4} {'DUP':>4} {'ESC':>4} {'OVH':>6}")
    for result in report["tasks"]:
        metrics = result["metrics"]
        print(f"{result['level']:<4} {result['id']:<30} {'Y' if result['success'] else 'N':<3} "
              f"{metrics['calls']:>5} {_fmt_bytes(metrics['stdout_bytes']):>8} "
              f"{metrics.get('est_tokens', 0):>6} {metrics['seconds']:>7.3f} "
              f"{metrics['errors']:>4} {metrics.get('duplicate_calls', 0):>4} "
              f"{metrics['escapes']:>4} {_overhead(result):>6}")

    agg = report["aggregate"]
    print("-" * 100)
    rec = (f"{agg['error_recovery_rate'] * 100:.0f}%"
           if agg.get("error_recovery_rate") is not None else "-")
    print(f"BSR {report['success']}/{report['total']} ({report['bsr'] * 100:.1f}%) | "
          f"FTV {agg['first_try_rate'] * 100:.1f}% | REC {rec} | "
          f"calls/ok {agg['calls_per_success'] or '-'} | "
          f"out/ok {_fmt_bytes(agg['bytes_per_success'])} | "
          f"tok/ok {agg.get('tokens_per_success') or '-'} | "
          f"err {agg['errors']} | esc {agg['escapes']}")

    if agg.get("oracle_call_overhead_median") is not None:
        print(f"Oracle overhead (median): "
              f"calls {agg['oracle_call_overhead_median']:.2f}x | "
              f"bytes {agg.get('oracle_bytes_overhead_median') or '-'}x")

    cons = report.get("consistency")
    if cons:
        print(f"Multi-trial (k={cons['trials']}): "
              f"Pass@1 {cons['pass_at_1'] * 100:.1f}% | "
              f"Pass^k {cons['pass_pow_k'] * 100:.1f}% | "
              f"Pass@k {cons['pass_at_k'] * 100:.1f}% | "
              f"All-k {cons['all_k_pass_rate'] * 100:.1f}%")

    failed = [result for result in report["tasks"] if not result["success"]]
    for result in failed:
        reasons = [f"{item['check']['type']}: {item['detail']}"
                   for item in result["checks"] if not item["ok"]]
        if result["missing_trace"]:
            reasons.append("missing trace actions")
        if result["budget_exceeded"]:
            reasons.append(f"budget: {result['budget_exceeded']}")
        acp_info = result.get("acp") or {}
        if acp_info.get("quota_error"):
            reasons.append(f"quota: {acp_info['quota_error']}")
        elif acp_info.get("error"):
            reasons.append(f"acp: {acp_info['error']}")
        print(f"FAIL {result['id']}: " + ("; ".join(reasons) or "no checks ran"))


def cmd_run(args) -> int:
    try:
        levels = _parse_levels(args.levels)
        task_ids = _parse_tasks(args.tasks)
        tasks = harness.load_tasks(levels, task_ids=task_ids)
    except (ValueError, harness.TaskError) as exc:
        print(f"benchy: {exc}", file=sys.stderr)
        return 2

    if args.runner == "trace" and not args.trace:
        print("benchy: --runner trace requires --trace <file>", file=sys.stderr)
        return 2

    acp_config = None
    if args.runner == "acp":
        system_prompt = ""
        if args.system_prompt_file:
            try:
                system_prompt = Path(args.system_prompt_file).read_text(encoding="utf-8")
            except OSError as exc:
                print(f"benchy: {exc}", file=sys.stderr)
                return 2
        acp_config = {
            "preset": args.acp_preset,
            "command": args.acp_cmd,
            "args": args.acp_args,
            "model": args.acp_model,
            "mode": args.acp_mode,
            "prompt_profile": args.prompt_profile,
            "system_prompt": system_prompt,
            "timeout": args.acp_timeout,
            "max_calls": args.acp_max_calls,
        }
    try:
        report = harness.run_suite(
            tasks, runner=args.runner, trace=args.trace, python=args.python,
            baseline=(args.runner != "oracle" and not args.no_baseline),
            keep=args.keep, acp_config=acp_config)
    except (harness.TaskError, OSError, json.JSONDecodeError) as exc:
        print(f"benchy: {exc}", file=sys.stderr)
        return 2

    _print_report(report)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        print(f"json: {path}")
    if report.get("quota_aborted"):
        return 3
    return 0 if report["success"] == report["total"] else 1


def cmd_compare(args) -> int:
    try:
        base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        cand = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
        diff = harness.compare_reports(
            base, cand,
            max_bytes_regression=args.max_bytes_regression,
            max_calls_regression=args.max_calls_regression,
            max_seconds_regression=args.max_seconds_regression,
        )
    except (OSError, json.JSONDecodeError, harness.TaskError, KeyError) as exc:
        print(f"benchy: {exc}", file=sys.stderr)
        return 2

    md = harness.format_compare_markdown(diff)
    print(md, end="")
    if args.md_out:
        path = Path(args.md_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(md, encoding="utf-8")
        print(f"md: {path}")
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(diff, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        print(f"json: {path}")
    if args.fail_on_regression and not diff["passed"]:
        return 1
    return 0


def cmd_list(args) -> int:
    try:
        tasks = harness.load_tasks(_parse_levels(args.levels))
    except (ValueError, harness.TaskError) as exc:
        print(f"benchy: {exc}", file=sys.stderr)
        return 2
    for task in tasks:
        caps = ",".join(task.get("capabilities") or [])
        print(f"{task['id']:<30} L{task['level']}  [{caps}]  {task['prompt']}")
    return 0


def cmd_coverage(args) -> int:
    try:
        tasks = harness.load_tasks(_parse_levels(args.levels))
    except (ValueError, harness.TaskError) as exc:
        print(f"benchy: {exc}", file=sys.stderr)
        return 2
    payload = harness.coverage(tasks)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
        print(f"json: {path}")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchy")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run tasks and grade artifacts")
    run.add_argument("--levels", default="0,1,2,3", help="comma-separated levels (default 0,1,2,3)")
    run.add_argument("--tasks", default="", help="comma-separated task ids filter")
    run.add_argument("--runner", choices=("oracle", "trace", "noop", "acp"), default="oracle")
    run.add_argument("--trace", action="append",
                     help="trace JSON for --runner trace (repeat for multi-trial pass^k)")
    run.add_argument("--acp-preset", default="qodercli",
                     help="ACP preset (qodercli|codebuddy|opencode|custom)")
    run.add_argument("--acp-cmd", default="", help="custom ACP executable path override")
    run.add_argument("--acp-args", default="", help="custom ACP executable arguments override")
    run.add_argument("--acp-model", default="", help="ACP model id to select strictly")
    run.add_argument("--acp-mode", default="", help="ACP permission/approval mode override")
    run.add_argument("--prompt-profile", choices=("bare", "flyvibing", "flyvibing_v2"), default="bare",
                     help="prompt bootstrap profile for --runner acp")
    run.add_argument("--system-prompt-file", default="",
                     help="custom prompt preamble text file overriding --prompt-profile")
    run.add_argument("--acp-timeout", type=float, default=120.0,
                     help="per-task timeout seconds for --runner acp (default 120)")
    run.add_argument("--acp-max-calls", type=int, default=25,
                     help="per-task max tool calls budget for --runner acp (default 25)")
    run.add_argument("--python", default=sys.executable, help="Python used for CLI calls")
    run.add_argument("--json", dest="json_out", help="write full report JSON")
    run.add_argument("--keep", action="store_true", help="keep per-task temp workspaces")
    run.add_argument("--no-baseline", action="store_true",
                     help="skip oracle baseline for non-oracle runners")
    run.set_defaults(func=cmd_run)

    comp = sub.add_parser("compare", help="compare baseline vs candidate JSON reports")
    comp.add_argument("baseline", help="baseline benchy report JSON")
    comp.add_argument("candidate", help="candidate benchy report JSON")
    comp.add_argument("--json", dest="json_out", help="write machine diff JSON")
    comp.add_argument("--md", dest="md_out", help="write Markdown comparison report")
    comp.add_argument("--fail-on-regression", action="store_true",
                      help="exit 1 if regressions exceed thresholds")
    comp.add_argument("--max-bytes-regression", type=float, default=0.10,
                      help="allowed stdout_bytes growth ratio (default 0.10)")
    comp.add_argument("--max-calls-regression", type=float, default=0.10,
                      help="allowed calls growth ratio (default 0.10)")
    comp.add_argument("--max-seconds-regression", type=float, default=0.25,
                      help="allowed wall-time growth ratio (default 0.25)")
    comp.set_defaults(func=cmd_compare)

    listing = sub.add_parser("list", help="list tasks")
    listing.add_argument("--levels", default="0,1,2,3")
    listing.set_defaults(func=cmd_list)

    cover = sub.add_parser("coverage", help="capability coverage from task tags")
    cover.add_argument("--levels", default="0,1,2,3")
    cover.add_argument("--json", dest="json_out", help="write JSON to a file")
    cover.set_defaults(func=cmd_coverage)

    args = parser.parse_args(argv)
    return args.func(args)
