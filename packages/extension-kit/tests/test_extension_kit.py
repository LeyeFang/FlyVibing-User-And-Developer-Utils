"""Unit tests for flyvibing-extension-kit (scaffold + review --json)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from types import SimpleNamespace

import pytest

from flyvibing_extension_kit.review_extension import (
    main as review_main,
    review_extension,
)
from flyvibing_extension_kit.scaffold import main as scaffold_main


@pytest.mark.parametrize(
    ("ext_id", "caps_arg", "expected_caps"),
    [
        ("demo_ops", "ops", ["ops"]),
        ("demo_ui", "ops,ui", ["ops", "ui"]),
        ("demo_nodes", "ops,nodes", ["ops", "nodes"]),
        ("demo_full", "ops,nodes,ui", ["ops", "nodes", "ui"]),
    ],
)
def test_scaffold_and_review_all_cap_combos(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    ext_id: str,
    caps_arg: str,
    expected_caps: list[str],
) -> None:
    rc = scaffold_main([
        "flyvibing-scaffold",
        ext_id,
        "--out",
        str(tmp_path),
        "--caps",
        caps_arg,
        "--json",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["id"] == ext_id
    assert payload["caps"] == expected_caps

    ext_dir = pathlib.Path(payload["path"])
    assert ext_dir.is_dir()
    assert (ext_dir / "extension.json").is_file()
    assert (ext_dir / "extension.py").is_file()
    assert (ext_dir / "AGENT.md").is_file()
    assert (ext_dir / "TODO.md").is_file()
    assert (ext_dir / "tests" / f"test_{ext_id}.py").is_file()
    assert (ext_dir / "node_pack.py").is_file() == ("nodes" in expected_caps)

    # 1. Python API review_extension
    rep = review_extension(str(ext_dir))
    assert rep.fails == 0, f"Unexpected FAILs: {rep.lines}"
    assert rep.warns == 0, f"Unexpected WARNs: {rep.lines}"
    rep_dict = rep.to_dict()
    assert rep_dict["ok"] is True
    assert rep_dict["id"] == ext_id
    assert rep_dict["summary"]["fail"] == 0
    assert rep_dict["summary"]["warn"] == 0
    assert rep_dict["summary"]["pass"] == rep.passes

    # 2. CLI review_extension --json
    rc_review = review_main(["flyvibing-review", "--json", str(ext_dir)])
    assert rc_review == 0
    review_json = json.loads(capsys.readouterr().out)
    assert review_json["ok"] is True
    assert review_json["summary"]["extensions"] == 1
    assert review_json["summary"]["fail"] == 0
    assert review_json["summary"]["warn"] == 0
    assert review_json["summary"]["pass"] == rep.passes
    assert len(review_json["extensions"]) == 1

    ext_entry = review_json["extensions"][0]
    assert ext_entry["id"] == ext_id
    assert ext_entry["ok"] is True
    assert ext_entry["path"] == str(ext_dir)
    assert ext_entry["summary"] == {"pass": rep.passes, "warn": 0, "fail": 0}
    assert len(ext_entry["findings"]) == rep.passes
    for finding in ext_entry["findings"]:
        assert set(finding.keys()) == {"rule", "severity", "message", "file", "line"}
        assert finding["severity"] == "PASS"

    # 3. Backwards-compatible non-JSON output
    rc_text = review_main(["flyvibing-review", str(ext_dir)])
    assert rc_text == 0
    text_out = capsys.readouterr().out
    assert "SUMMARY: 1 extension(s), fails=0" in text_out
    assert "OK" in text_out

    # 4. Generated extension & node_pack are runnable
    if str(ext_dir) not in sys.path:
        sys.path.insert(0, str(ext_dir))
    try:
        spec = importlib.util.spec_from_file_location(f"test_mod_{ext_id}", ext_dir / "extension.py")
        assert spec is not None and spec.loader is not None
        ext_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ext_mod)
        ext = ext_mod.create_extension()

        ops_reg: dict = {}
        win_reg: list = []
        pack_reg: list = []
        ctx = SimpleNamespace(
            ops=SimpleNamespace(register=lambda name, fn, summary="": ops_reg.__setitem__(name, fn)),
            ui=SimpleNamespace(register_window=lambda *a, **kw: win_reg.append((a, kw))),
            nodes=SimpleNamespace(register_pack=lambda pack: pack_reg.append(pack)),
            log=lambda _msg: None,
        )
        ext.on_load(ctx)

        if "ops" in expected_caps:
            assert ops_reg["info"]({})["id"] == ext_id
        if "nodes" in expected_caps:
            assert len(pack_reg) == 1
            assert pack_reg[0]["nodes"][0]["type"] == f"ext.{ext_id}.Echo"
        if "ui" in expected_caps:
            assert len(win_reg) == 1
            assert win_reg[0][1]["close_policy"] == "hide"
            ext.on_ui_event("closed", ext.name)
    finally:
        if str(ext_dir) in sys.path:
            sys.path.remove(str(ext_dir))
        sys.modules.pop("node_pack", None)


def test_scaffold_ui_headless_draw(tmp_path: pathlib.Path) -> None:
    imgui_bundle = pytest.importorskip("imgui_bundle")
    from flyvibing_extension_kit.imgui_headless import headless_imgui

    rc = scaffold_main([
        "flyvibing-scaffold",
        "ui_smoke",
        "--out",
        str(tmp_path),
        "--caps",
        "ops,ui",
    ])
    assert rc == 0
    ext_dir = tmp_path / "UiSmoke"
    spec = importlib.util.spec_from_file_location("test_mod_ui_smoke", ext_dir / "extension.py")
    assert spec is not None and spec.loader is not None
    ext_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ext_mod)
    ext = ext_mod.create_extension()

    def _draw_in_window() -> None:
        imgui_bundle.imgui.begin("ScaffoldSmoke")
        try:
            ext._draw_panel()
        finally:
            imgui_bundle.imgui.end()

    with headless_imgui() as h:
        h.frames([(1280, 720), (0, 0), (1, 1), (1280, 720)], draw=_draw_in_window)


@pytest.mark.parametrize("bad_id", ["BadId", "123abc", "my-ext", "_leading", "has space"])
def test_scaffold_invalid_id_returns_exit_2(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
    bad_id: str,
) -> None:
    rc = scaffold_main(["flyvibing-scaffold", bad_id, "--out", str(tmp_path), "--json"])
    assert rc == 2
    err_payload = json.loads(capsys.readouterr().out)
    assert err_payload["ok"] is False
    assert "error" in err_payload


def test_scaffold_force_behavior(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc1 = scaffold_main(["flyvibing-scaffold", "dup_ext", "--out", str(tmp_path), "--json"])
    assert rc1 == 0
    _ = capsys.readouterr()

    # Second run without --force -> exit 2
    rc2 = scaffold_main(["flyvibing-scaffold", "dup_ext", "--out", str(tmp_path), "--json"])
    assert rc2 == 2
    err_payload = json.loads(capsys.readouterr().out)
    assert err_payload["ok"] is False

    # Third run with --force -> exit 0
    rc3 = scaffold_main([
        "flyvibing-scaffold",
        "dup_ext",
        "--out",
        str(tmp_path),
        "--caps",
        "ops,ui",
        "--force",
        "--json",
    ])
    assert rc3 == 0
    ok_payload = json.loads(capsys.readouterr().out)
    assert ok_payload["ok"] is True
    assert ok_payload["caps"] == ["ops", "ui"]


def test_review_json_fail_and_error_exit_codes(
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Missing directory -> exit 2
    rc_missing = review_main(["flyvibing-review", "--json", str(tmp_path / "does_not_exist")])
    assert rc_missing == 2
    missing_payload = json.loads(capsys.readouterr().out)
    assert missing_payload["ok"] is False

    # Empty directory (missing extension.json) -> exit 1 with M1 FAIL
    bad_dir = tmp_path / "empty_ext"
    bad_dir.mkdir()
    rc_fail = review_main(["flyvibing-review", "--json", str(bad_dir)])
    assert rc_fail == 1
    fail_payload = json.loads(capsys.readouterr().out)
    assert fail_payload["ok"] is False
    assert fail_payload["summary"]["fail"] >= 1
    assert fail_payload["extensions"][0]["findings"][0]["rule"] == "M1"
    assert fail_payload["extensions"][0]["findings"][0]["severity"] == "FAIL"
