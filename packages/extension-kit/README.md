# ExtensionKit — 扩展开发者工具集

> 提供静态审查器与无头 ImGui 测试入口，无需引擎运行，零依赖。

## 静态审查器（`flyvibing-review`）

```powershell
# 已安装工具包时（任意目录，建议在引擎仓库根执行）
flyvibing-review Application/Functions/SerialParallelDevice
flyvibing-review --all

# 或直接运行源码模块
python -m flyvibing_extension_kit.review_extension Application/Functions/SerialParallelDevice
```

检查 manifest（M1–M9）/ 代码静态（C1–C11：UIExtensionBase / on_ui_event / close_policy /
ops 前缀 / monkey-patch / import 白名单 / **imgui 文本字形安全** /
**imgui 窗口栈配对纪律**（C8 gated `begin_child` → FAIL；C9 无条件 `end_combo` → WARN；
C10 顶层创建 imgui context/窗口/GL → FAIL）/ **C11 全局 imgui 状态禁令**（`create/destroy_context`、
`set_ini_filename`、`io/style` 赋值 → FAIL））/ 文件（TODO.md）。
退出码：0 = 无 FAIL；1 = 存在 FAIL（可接 CI）。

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
