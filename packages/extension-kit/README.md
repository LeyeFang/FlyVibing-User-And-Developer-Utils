# ExtensionKit — 扩展开发者工具集

> 提供静态审查器、合规脚手架生成器与无头 ImGui 测试入口，无需引擎运行，零依赖。

## 静态审查器（`flyvibing-review`）

```powershell
# 已安装工具包时（任意目录，建议在引擎仓库根执行）
flyvibing-review Application/Functions/SerialParallelDevice
flyvibing-review --all

# 结构化 JSON 输出（适合 Agent / CI 消费）
flyvibing-review Application/Functions/SerialParallelDevice --json
flyvibing-review --all --json

# 或直接运行源码模块
python -m flyvibing_extension_kit.review_extension Application/Functions/SerialParallelDevice --json
```

检查 manifest（M1–M10）/ 代码静态（C1–C13：UIExtensionBase / on_ui_event / close_policy /
ops 前缀 / monkey-patch / import 白名单 / **imgui 文本字形安全** /
**imgui 窗口栈配对纪律**（C8 gated `begin_child` → FAIL；C9 无条件 `end_combo` → WARN；
C10 顶层创建 imgui context/窗口/GL → FAIL）/ **C11 全局 imgui 状态禁令**（`create/destroy_context`、
`set_ini_filename`、`io/style` 赋值 → FAIL）/ C12 解释器协议 / C13 裸 Thread 检查）/ 文件（TODO.md）。
退出码：0 = 无 FAIL；1 = 存在 FAIL；2 = 用法或路径错误（可接 CI）。

`--json` 输出结构：

```json
{
  "ok": true,
  "summary": {"extensions": 1, "pass": 17, "warn": 0, "fail": 0},
  "extensions": [
    {
      "path": "...",
      "id": "my_ext",
      "ok": true,
      "summary": {"pass": 17, "warn": 0, "fail": 0},
      "findings": [
        {"rule": "M1", "severity": "PASS", "message": "...", "file": "extension.json", "line": null}
      ]
    }
  ]
}
```

## 扩展脚手架生成器（`flyvibing-scaffold`）

```powershell
# 生成最小 ops 扩展（默认 --caps ops）
flyvibing-scaffold my_tool --out Application/Functions

# 生成完整 ops + nodes + ui 扩展并输出 JSON 摘要
flyvibing-scaffold my_sensor --name "My Sensor" --caps ops,nodes,ui --out Application/Functions --json

# 覆盖已有目录
flyvibing-scaffold my_sensor --caps ops,ui --out Application/Functions --force
```

生成内容包含合规的 `extension.json`（通过 M1–M10）、`extension.py`（通过 C1–C13）、
`node_pack.py`（当含 `nodes` 能力时）、`AGENT.md`、`TODO.md` 以及可直接运行的 `tests/test_<ext_id>.py`
（含 `ui` 能力时自动包含基于 `headless_imgui()` 的无头渲染回归测试）。
退出码：0 = 成功；2 = 非法 `ext_id` / 非法参数 / 目标目录已存在（未传 `--force`）。

规范依据：`Doc/ExtDev/extension_dev_protocol.md`（§4 manifest / §7 UI 完备性·文本安全·
窗口栈配对 / §12 测试 / §14 检查单）。栈配对静态守卫见
`Test/Application/Editor/test_imgui_stack_pairing.py`。

## imgui_headless.py — 无头 imgui 上下文（唯一入口）

```python
from flyvibing_extension_kit.imgui_headless import headless_imgui
with headless_imgui() as h:                       # 自动禁用布局持久化（不产生 imgui.ini）
    h.frames([(1280, 720), (0, 0), (1, 1), (1280, 720)], draw=my_panel_draw)
```

**为什么必须用它**：裸 `imgui.create_context()` 会在 `destroy_context()` 时把 `imgui.ini`
写进**当前工作目录**（扩展自测最常踩）；且 `set_ini_filename(None)` 会让进程**原生崩溃**
（exit `0xC0000005`）。细节与实测见 `Doc/Dev/ui_protocol.md` §2.14。
