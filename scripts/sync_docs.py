"""Doc CLI 化 — 迁移正文到 docs_content + 生成引擎侧指针 stub (工具仓脚本)。

用法（在工具仓根运行）:
  python scripts/sync_docs.py dev/ui_protocol dev/i18n_protocol   # 迁移指定主题
  python scripts/sync_docs.py --check                             # 校验 stub <-> 内容 一致（含章节行）
  python scripts/sync_docs.py --sync-chapters                     # 仅更新所有现有 stub 的 `章节：` 行（保留手写表格/速查表）
  python scripts/sync_docs.py --restub dev/x                      # 仅用内容重生成 stub（模板更新后）
  python scripts/sync_docs.py --dry dev/x                         # 预览不写盘

引擎仓根解析: --engine-root 参数 > FVE_ENGINE_ROOT / MGE_ROOT 环境变量 > 同级 FlyVibing-Engine 目录。
迁移 = ①正文原样复制到 packages/editor-mcp/src/engine_editor_mcp/docs_content/<area>/<name>.md
      ②引擎仓 Doc/<Area>/<name>.md 改写为指针 stub (面对什么问题 / 去哪获得内容)。

stub 格式由 doclib 提取器驱动 (_doc_title/_purpose/_sections) — 与 CLI 索引同源，保证一致。
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(TOOLS_ROOT, "packages", "editor-mcp", "src")
sys.path.insert(0, SRC_DIR)

from engine_editor_mcp import doclib  # noqa: E402

CONTENT_DIR = doclib.DATA_DIR
AREA_DOCS = {"dev": "Doc/Dev", "extdev": "Doc/ExtDev"}
DEFAULT_ENGINE = os.path.join(os.path.dirname(TOOLS_ROOT), "FlyVibing-Engine")

STUB_TMPL = """# {title}

> ★ 本页正文已 CLI 化（{date}）。markdown 只做**大方向指引** —— 回答"这份文档面对什么问题 /
> 内容去哪获得"；具体内容按节走 CLI（避免整篇加载）。方案与进度：`Doc/Dev/doc_cli_plan.md`。

## 面对什么问题

{purpose}

## 去哪获得内容（逐级深入 —— 先索引后内容）

```powershell
engine-editor-cli doc                                   # 全部主题两级索引（先在这找）
engine-editor-cli doc outline {topic}                   # 本章节索引（标题 + 一行预览）
engine-editor-cli doc show {topic}#<节号|标题片段>      # 单节内容
engine-editor-cli doc search <关键词>                    # 跨主题检索
```

章节：{sections}

内容权威（唯一）：工具仓 `packages/editor-mcp/src/engine_editor_mcp/docs_content/{topic}.md`。
"""


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def make_stub(topic: str, text: str, date: str) -> str:
    title = doclib._doc_title(text, topic)
    purpose = doclib._purpose(text, topic)
    joined = doclib.format_h2_chapters(text)
    return STUB_TMPL.format(title=title, date=date, purpose=purpose,
                            topic=topic, sections=joined)


def migrate(engine_root: str, topic: str, dry: bool) -> None:
    area, _, name = topic.partition("/")
    if area not in AREA_DOCS or not name:
        raise SystemExit(f"bad topic: {topic!r} (expect dev/<name> or extdev/<name>)")
    src = os.path.join(engine_root, AREA_DOCS[area], name + ".md")
    if not os.path.isfile(src):
        raise SystemExit(f"missing engine doc: {src}")
    text = _read(src)
    n_lines = text.count("\n") + 1
    content_dst = os.path.join(CONTENT_DIR, area, name + ".md")
    if "本页正文已 CLI 化" in text:
        raise SystemExit(
            f"{topic}: engine doc is already a stub — refusing to migrate "
            f"(would clobber content). Use --restub to refresh the stub.")
    stub = make_stub(topic, text, datetime.date.today().isoformat())
    if dry:
        print(f"[dry] {topic}: {n_lines} lines -> content; stub {len(stub)} chars")
        return
    _write(content_dst, text)
    _write(src, stub)
    print(f"[ok] {topic}: {n_lines} lines -> docs_content; stub {len(stub)} chars")


def restub(engine_root: str, topic: str, dry: bool) -> None:
    """仅从 docs_content 重生成引擎侧 stub（模板/提取器更新后用）。"""
    area, _, name = topic.partition("/")
    if area not in AREA_DOCS or not name:
        raise SystemExit(f"bad topic: {topic!r} (expect dev/<name> or extdev/<name>)")
    content_src = os.path.join(CONTENT_DIR, area, name + ".md")
    if not os.path.isfile(content_src):
        raise SystemExit(f"no content file: {content_src}")
    stub = make_stub(topic, _read(content_src), datetime.date.today().isoformat())
    dst = os.path.join(engine_root, AREA_DOCS[area], name + ".md")
    if dry:
        print(f"[dry] restub {topic}: stub {len(stub)} chars")
        return
    _write(dst, stub)
    print(f"[ok] restub {topic}: stub {len(stub)} chars")


def sync_chapters(engine_root: str, dry: bool = False) -> int:
    """仅同步现有引擎 stub 的 `章节：` 行，保留人工维护的速查表/说明。"""
    updated = 0
    for topic, content_path in doclib._iter_topics():
        area, _, name = topic.partition("/")
        stub_path = os.path.join(engine_root, AREA_DOCS[area], name + ".md")
        expected = f"章节：{doclib.format_h2_chapters(_read(content_path))}"
        if not os.path.isfile(stub_path):
            stub = make_stub(topic, _read(content_path), datetime.date.today().isoformat())
            if dry:
                print(f"[dry] create stub {topic}")
            else:
                _write(stub_path, stub)
                print(f"[create] {topic}")
            updated += 1
            continue
        stub_text = _read(stub_path)
        lines = stub_text.splitlines(keepends=True)
        replaced = False
        new_lines: list[str] = []
        for ln in lines:
            if not replaced and ln.lstrip().startswith("章节："):
                eol = "\r\n" if ln.endswith("\r\n") else ("\n" if ln.endswith("\n") else "")
                if ln.strip() == expected:
                    new_lines.append(ln)
                else:
                    new_lines.append(expected + eol)
                    updated += 1
                    print(f"[{'dry' if dry else 'sync'}] {topic}")
                replaced = True
            else:
                new_lines.append(ln)
        if not replaced:
            sep = "\n" if stub_text.endswith("\n") else "\n\n"
            new_text = stub_text + sep + expected + "\n"
            updated += 1
            print(f"[{'dry' if dry else 'append'}] {topic}")
        else:
            new_text = "".join(new_lines)
        if not dry and new_text != stub_text:
            _write(stub_path, new_text)
    print(f"sync_chapters: {updated} updated")
    return 0


def check(engine_root: str) -> int:
    fails: list[str] = []
    topics = list(doclib._iter_topics())
    for topic, content_path in topics:
        area, _, name = topic.partition("/")
        stub_path = os.path.join(engine_root, AREA_DOCS[area], name + ".md")
        if not os.path.isfile(stub_path):
            fails.append(f"{topic}: engine stub missing")
            continue
        stub_text = _read(stub_path)
        if f"doc show {topic}" not in stub_text:
            fails.append(f"{topic}: stub lacks 'doc show {topic}' pointer")
        expected = f"章节：{doclib.format_h2_chapters(_read(content_path))}"
        chap_lines = [ln.strip() for ln in stub_text.splitlines() if ln.strip().startswith("章节：")]
        if expected not in chap_lines:
            fails.append(f"{topic}: stub chapters mismatch (expected {expected!r})")
    for f in fails:
        print("FAIL:", f)
    print(f"checked {len(topics)} topics, {len(fails)} fail")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("topics", nargs="*", help="dev/<name> | extdev/<name>")
    ap.add_argument("--check", action="store_true", help="仅校验 stub 与内容一致性")
    ap.add_argument("--sync-chapters", action="store_true",
                    help="仅同步全部现有 stub 的 `章节：` 行（保留自定义内容）")
    ap.add_argument("--dry", action="store_true", help="预览模式 (不写盘)")
    ap.add_argument("--restub", action="store_true",
                    help="仅从 docs_content 重生成 stub (模板更新后)")
    ap.add_argument("--engine-root",
                    default=os.environ.get("FVE_ENGINE_ROOT")
                    or os.environ.get("MGE_ROOT", DEFAULT_ENGINE))
    ns = ap.parse_args()
    engine_root = os.path.abspath(ns.engine_root)
    if ns.check:
        return check(engine_root)
    if ns.sync_chapters:
        return sync_chapters(engine_root, dry=ns.dry)
    if not ns.topics:
        ap.print_help()
        return 2
    fn = restub if ns.restub else migrate
    for topic in ns.topics:
        fn(engine_root, topic, ns.dry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
