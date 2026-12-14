# UI 设计开发协议（Application/Editor/UI）

> 适用：编辑器面板、节点卡控件（Widget）、样式、Add 菜单、文件对话框、UI 交互测试。
> 业务逻辑（求值/设备/约束规则）不属于本文档 → 见 `node_editor_protocol.md` / `device_io_protocol.md`。

---

## 1. 文件地图（改 UI 先定位）

| 文件 | 职责 |
|---|---|
| `Application/Editor/UI/UIManager.py` | 主菜单栏（File/Edit/View/**Extensions**/Help）— **实际渲染路径**、DockSpace 布局、状态栏；菜单回调 → FileDialog 非阻塞对话框；File ▸ Open Example 扫描 `Examples/`（优先）与 `Test/TestProject/Examples/` 的顶层或一级子目录 `.myproj` |
| `Application/Editor/Extensions/ExtensionMenu.py` | `Extensions` 菜单（扩展列表/启停/broken 展示/Rescan）；`draw_extensions_menu()` 供 UIManager 调用；与 `extension.*` ops 同路径（协议见 `Doc/ExtDev/extension_dev_protocol.md`） |
| `Application/Editor/Extensions/ExtensionUI.py` | 扩展 UI 桥 — `ctx.ui.register_window` 实装（ExtensionPanel 异常隔离/重名防护/purge 保险丝；扩展窗口经此进出 UIManager） |
| `Application/Editor/UI/panels/SettingsPanel.py` | **设置面板**（Edit ▸ Preferences…；左页面列表 + 右内容；页注册表 core/扩展同级 — 见 §13） |
| `Application/Editor/EditorSettings.py` | **编辑器设置服务**（单一读写入口：键表/钳制/枚举/落盘/pending 应用 — 见 §13） |
| `Application/Editor/I18n.py` | **UI 文案表服务**（目录驱动：`t(key)` 当前语言 → en → 键名；`register_catalog` 扩展语言包）— 协议 `Doc/Dev/i18n_protocol.md` |
| `Application/Editor/Locale/*.json` | **语言目录**（单一事实源；`en` = 源语言；非 en 需 `ui_complete=true` 才进设置选项）— 同上协议 |
| `Application/Editor/UI/panels/MenuBarPanel.py` | 主菜单栏面板（**当前未注册**，保留文件 — 见 `GUI_STRUCTURE.md`）；View 菜单 = 面板开关 + Show Grid（`toggle_grid_visible` 动作单点 → `Grid.set_visible`，与 `view.set_grid` op 同路径）；Extensions 段与 UIManager 共用 `ExtensionMenu.draw_extensions_menu` |
| `Application/Editor/UI/panels/node_editor/panel.py` | `NodeEditorPanel`：画布渲染、Add 菜单、连线创建、Delete 删除（含级联）、组感知 Rearrange、Find Node 查询窗口、Groups 嵌套组窗口、Import/Export（经 `Application/Core/NodeGraph/graph_io` 与 agent ops 同源） |
| `Application/Editor/UI/panels/node_editor/group_layout.py` | 纯数据组布局：组成员/父子关系、组框包围盒、递归组布局；无 imgui 依赖 |
| `Application/Editor/UI/panels/node_editor/widgets/` | 节点内联控件包 — 注册表在 `core.py`（`@register`）；子模块 flow_io / entity_comp / device_siggen / device_pool / epoch / algorithm，**import 即注册**；设备共用助手在 `device_common.py` |
| `Application/Editor/UI/panels/node_editor/visible_pins.py` | 引脚可见性规则注册表（`@rule(node_type)`） |
| `Application/Editor/UI/panels/node_editor/styling.py` | `MENU_SECTIONS`（Add 菜单数据）、`LINK_COLORS`（按 data_type 着色）、node style 颜色 |
| `Application/Editor/UI/FileDialog.py` | 异步文件/目录选择（回调写 props） |
| `Application/Editor/UI/PanelStyle.py` | 全局色板（`ERROR_RED` / `TEXT_DISABLED` 等） |
| `Test/Application/Editor/测试需知.md` | UI 交互测试规范（`InputPipeline`，**禁止**直接注册 GLFW 回调） |

---

## 2. 硬性约定

1. **Widget 只编辑 `inst.props`，不做 IO、不做重计算、不 import 业务/设备层重量级模块**
   （允许读静态常量，如 `VirtualDevice` 的选项表；禁止打开设备/文件）。
2. **props 必须可 JSON 序列化**（int/float/str/bool/list/dict）。`NodeCanvas.to_dict()` 会把
   props 写进 `.scene`；写入 numpy 数组/对象引用 → 导出损坏。
3. **控件 ID 唯一**：所有控件 label 必须带 `##..._{nid}` 后缀（例：`f"Buffer##siggen_buf_{nid}"`）。
   同 label 的两个节点会因 imgui ID 冲突互相串值。
4. **节点卡内下拉框一律用 `_ne_combo`**（BeginCombo 实现）。`imgui.combo` 在 node editor
   坐标下弹窗会偏移；`_ne_combo` 已封装正确行为。
5. **默认值在首次绘制时补齐**（幂等，见 `InitSigGenDevice` 的设备名、`ComponentAdd` 的组件下拉）；
   不要每帧无条件改写 props。
6. **不适用输入用灰显**：`imgui.begin_disabled()/end_disabled()`（例：滤波器截止频率按其类型
   灰显），与求值器的"不生效"语义保持一致。
7. **菜单标签 = 节点卡片标题**（`NodeTypeDef.label`），点选后所见即所得；
   菜单条目必须对应已注册类型。
8. **跨节点删除联动不要写进 UI 渲染逻辑**：规则集中在
   `Application/Core/NodeGraph/graph_constraints.py`，由 `panel._handle_deletion` 调用（见下）。
9. 字符串/文本：中文注释与日志可用；**UI 标签尽量 ASCII**，不要用字体可能缺失的符号（emoji 等）。
10. `_draw_menu_item` 里连续两次 `imgui.close_current_popup()` 是级联菜单定位所必需，
    **不要"顺手修复"**。
11. **动作单点（Action Single-Point）**：新增/修改 GUI 动作时，业务逻辑必须收敛为一个可被
    agent op 复用的 Controller/类方法（正例：`MenuBarPanel.toggle_grid_visible`、
    `SelectionController`、`SceneBrowserController.add_entity`）；禁止"只存在于面板回调里"。
    完成后再更新 §10 映射表 — 守卫测试强制三方一致
    （`Test/Application/Editor/test_action_contract.py`）。
12. **禁止静默吞错**：UI/控制器路径中的 `except` 必须打印显式告警（教训 2026-10-08：
    `select_with_gizmo` 的 NameError 被裸 except 吞掉 → MCP 选中长期无 gizmo）。
13. **imgui 窗口栈配对纪律**（2026-10-12 — 最小化崩溃根治）：`begin_child/end_child`
    **无条件配对** —— 宿主窗口被完全裁剪（最小化 0×0）时 `BeginChild` 返回 False，
    仍必须调用 `EndChild`（官方 demo 的 `if begin: ... end` 模式在此场景腐蚀窗口栈，
    最终 `end_panel` 断言杀掉渲染循环；两处官方扩展示例已改 `try/finally` 无条件配对）。
    相反规则：`begin_combo` / `begin_tab_item` **仅返回 True 时** end（无条件 end 会
    "EndPopup too many times"）；`begin_table` 按其返回值配对。
14. **稳定 ID 纪律（2026-10-21 — Find Node 撞 ID 事故）**：
    `selectable` / `menu_item` / `small_button` / `button` 等可交互控件的 **ID 必须来自稳定键**，
    不能只用显示文本。列表/搜索结果/报告条目中显示文本可能合法重复（例如多个未命名 Branch），
    必须追加隐藏后缀 `##<nid|gid|idx>`；节点用 nid、组用 gid、报告条目用序号。
    节点 alias 是**人类标签**，不是唯一键；即使 alias 重复也不得导致 `Dear ImGui: conflicting ID`。
    查询窗口显示 `#<nid>`，让未命名/同名节点仍可区分。
    **静态拦截**（2026-10-12）：`Test/Application/Editor/test_imgui_stack_pairing.py`
    （core — 反模式自检 + 主应用与 `Application/Functions/**` 同源扫描 + 早退补偿的配对计数），
    扩展侧同一规则由审查器 C8/C9/C10 执行；运行期回归以扩展自测（headless imgui 裸绘制帧）为准，
    配对检查见 `Test/Application/Editor/test_imgui_stack_pairing.py` 与工具仓 `review_extension.py`（C8–C10）。
15. **imgui 布局持久化永久禁用**（2026-10-12 实测裁决）：引擎侧 `EditorImguiLayer.OnAttach`
    以空串禁用 ini（`io.set_ini_filename("")`）—— 实测删文件 → 完整启停编辑器 → 文件不重现，
    即**第三方 ini 对我们完全惰性**（既不读也不写）。配套规则：
    - 需要裸 imgui 上下文的测试/扩展自测**必须**走 `FlyVibing-User-And-Developer-Utils/packages/extension-kit/imgui_headless.py`
      的 `headless_imgui()`（自动禁用 ini）—— 裸 `create_context()` 会在 `destroy_context()`
      时把 `imgui.ini` 写进 CWD（2026-10-12 实测：扩展自测在仓库根留下 `imgui.ini`）；
    - **`set_ini_filename(None)` 会让进程原生崩溃**（exit `0xC0000005`，可复现）—— 禁用一律用空串；
    - 守卫：`Test/Application/Editor/test_imgui_hygiene.py`（功能 + 静态 + 防回归），
      扩展侧同族约束见审查器 **C11**（不得触碰宿主全局 imgui 状态）；
    - 若将来要"记住布局"，只能**宿主自管**：`save_ini_settings_to_memory()` → 净化（丢未知
      section / 夹取 Pos·Size / schema 版本不匹配即丢 / 扩展窗口几何永不落盘）→ 写
      `%APPDATA%/FlyVibingEngine/layout/`（**绝不写 CWD**）+ `View ▸ Reset Layout` 复位；
      开放持久化前必须先把这套规范落成协议。

---

## 3. Add 菜单（MENU_SECTIONS）约定

- 顶级页按建图工作流排序：`Event → Flow → Basic → Variable → Math → Time → Scene → Debug → IO`。
- 页内 ≤3 项平铺；更多按语义分组（组头不可点击，仅视觉分区）。
- 新增节点：在对应分组追加 `("标签", "类型名")`；兼容保留的旧节点**不出现**在菜单
  （在节点定义文件内注释说明，例：`node_types/math.py`、`node_types/entity.py`）。
- **菜单完备性自检**（曾在真实项目中漏掉 Event 页与 EntitySetRenderVisible）：
  新增/重构后跑一次"注册表 vs 菜单"核对（遍历 `_TYPES`，除 legacy 名单外都必须可达）。

---

## 4. 自动布局（Rearrange）与卡片高度

`panel._auto_layout` 现在委托 `group_layout.GroupLayoutEngine`：

- 顶层组是一个布局单元；组内直接节点 + 子组递归布局（子组先量尺寸，父组再分配空间）。
- 外部节点连到组时，组与节点按拓扑层级相邻排开；旧“只排节点”算法会把组挤到节点之间，已废弃。
- 组框位置/尺寸由 `group_bounds()` 从成员包围盒推导；拖动组框平移整棵成员子树。
- `Rearrange Group` 只重排该组，然后回流父组/祖先；`Fit Group` 用 `navigate_to_selection` 只框住该组。
- 卡片高度估算仍在 `group_layout.node_size()`：`V_HEADER + pins*V_PER_PIN (+V_WIDGET_EXTRA)`。
- **新增带内联控件的节点类型，必须同步 `group_layout.WIDGET_TYPES`**，否则 Rearrange 后卡片重叠。
- 卡片高度 ≈ pin 行数 × 24px 与控件高度取大者；控件行数多（如 `InitSigGenDevice`）时宁可留白。

节点查询窗口（2026-10-21）:

- 工具栏 `Find Node` 与 `Add Node` 同级；窗口顶部搜索栏、中部结果列表、底部 `Go To` / `Delete`。
- 搜索匹配 alias / type / label / description；结果按 alias 前缀优先排序。
- `Go To` 调用 `center_node_on_screen`（缺失时回退 `navigate_to_selection`）；`Delete` 删除节点及其连线。
- 场景守卫：`Test/Application/Editor/scenarios/node_editor_find.py`。

节点多选与组操作（2026-10-21）:

- `Shift + 左键` 累加选择；Shift 状态优先读 `Application.Core.Input.InputState`，ImGui
  注入回退到 `io.key_shift`，选择在 `ne.end()` 后重新提交，避免被原生选择覆盖。
- 框选由面板按 `canvas_to_screen` 自算矩形，只选择真实节点；组框 NodeId 会被主动剔除。
- 右键多选节点/背景 → `Merge into Group`；右键组框 → `Ungroup` / `Delete Group`。
- `Groups` 窗口提供 `Ungroup` / `Delete Group`；删除只删组元数据，成员节点保留。
- 场景守卫：`Test/Application/Editor/scenarios/node_group_actions.py`。

---

## 5. 删除交互与级联

- Delete 键删除选中节点/连线；节点删除调用 `device_cascade_deletes(canvas, ids)` 先做级联扩展
  （当前规则：SigGen `InitSigGenDevice ⇄ KillSigGenDevice` 强制成对；规则函数保持纯数据、无 imgui）。
- 级联删除必须打印 `[Delete] Cascade ...` 日志，便于排查。

---

## 6. 文件/目录选择

- 统一用 `FileDialog.open_directory(cb, start_dir=...)` / `open_json` / `open_text` /
  `open_export_dir`（导出专用父目录选择），回调里写 props（异步，不阻塞帧）。
- 主菜单新增项：逻辑回调放 `UIManager._on_* / _do_*`（模式参照 File ▸ Export...）；
  工程/导出类操作不直接写盘，统一交 `ProjectManager`（见 `project_export_protocol.md`）。
- 展示长路径时截断（`...` + 尾段），完整路径不占卡片宽度。

---

## 7. 数据结构联动（引用型 props）

- 引用其它节点的 props（变量名 / Timer 名 / 设备 / 设备池 / epoch 数据集 / BCI 模型）用**画布扫描 + 下拉框**模式：
  `_collect_var_names`、`_collect_timer_names`（widgets.py）。
- 设备引用节点（Start/Stop/Kill/Get）= **池 + 设备二级下拉**（`_device_name_field`）：
  数据源 `graph_constraints.device_inventory`（画布 Init 节点 × 池分配，与校验器同一套键规则）；
  `(Auto)` = 空名 → 运行时池内唯一设备自动绑定；当前值不在列表保留 `(unlisted)` 项。
- 设备池节点：Create = 池名输入框；Add / Kill = `_draw_pool_picker`（Add 禁 Auto、Kill 允许）。
- 绑定目标消失时的行为要明确：Timer 回退 `global`；设备引用显示 `(unlisted)` 保留配置
  （不阻断编辑，运行时由求值器报错）。

---

## 8. 测试

- UI 交互测试需要 GL 窗口；鼠标/键盘统一走 `InputPipeline`（见 `Test/Application/Editor/测试需知.md`）。
- **业务正确性不要依赖 UI 测试**：把逻辑放进 evaluators / 设备层，用 MCP 干跑与无头单元测试覆盖
  （`Test/Application/Functions/test_siggen_device.py` 是范例）。
- 场景化 UI 回归：`python Test/Application/Editor/ui_scenario.py scenarios/<name>.py`
  （真实面板 + 输入注入 + PNG 快照，含完整 ImGui 界面；`--preview` 交互预览）。
- 批量运行 / 档位（core/gui/heavy/live）/ 沙箱与输出契约：`Doc/Dev/test_protocol.md`
  （`python Utils/Dev/test_runner.py`）。

---

## 9. PIE 窗口设置（Settings 面板 ▸ Export 页）

> **2026-10-12 迁移**：原 ScenePanel `Settings` 按钮 + `pie_settings_popup` 弹层已删除；
> 选项迁入 **Settings 面板 `Export` 页**（与 `Common` 同级，见 §13）。迁移动机：设置类控件
> 归属设置面板 — ScenePanel 回归"场景信息 + 运行控制"单一职责。

- **位置**：Edit ▸ Preferences… ▸ 左列表 `Export`；**下次 Run 生效**。
- **选项按场景类型差异化**（ScenePanel 的 3D/2D/Overlay 按钮 = 同一信源
  `SceneBrowserController.get_game_type()`；画像由 `SimulationController.get_window_profile(gt)` 给出）：

  | 场景类型 | 可选模式 | 尺寸控件 | 说明 |
  |---|---|---|---|
  | 3D / 2D | 窗口化 / 无边框全屏 / 独占全屏 | 窗口化时可用（预设 1280×720 / 1600×900 / 1920×1080 + 宽高输入） | 常规形态 |
  | Overlay | **固定无边框全屏**（无下拉、无尺寸控件） | 无 | 覆盖层：标题栏必须隐藏 + 铺满显示器 |

- **Overlay 为什么只给一种**：独占全屏不支持透明帧缓冲（透明与输入穿透会失效，`glfwWindow` 有
  WARNING），窗口化会露出标题栏且不铺满屏幕；故 `SimulationController._OVERLAY_MODE = "borderless"`，
  配置里的模式/尺寸对 Overlay 一律忽略。
- **持久化**：`Application/Editor/Config/PIE.json`（`{"mode", "width", "height"}` — 2D/3D 用；
  懒加载 + 修改即存；缺失/损坏 → 默认值不报错）。
  ⚠ 手写该文件用无 BOM UTF-8（PS 5.1 `Set-Content -Encoding UTF8` 带 BOM → JSON 解析失败回默认值）。
- **应用链**：`SimulationController._apply_pie_window_prefs(game_type)`（Play 消费时、
  `GameRuntime.start` 之前）→ `RuntimeWindow.apply_start_preferences(mode, w, h, overlay=...)`
  （`_window_mode` + `_default_size_override`；`overlay=True` 或 `mode="overlay"` → 强制 BORDERLESS）
  → `Window._compute_default_size` 读取覆盖。
- **无边框几何（覆盖层必须真铺满）**：`glfwWindow._create_window` / `set_window_mode` 的顺序是
  **先 `_win32_strip_chrome`（剥标题栏/边框）→ 再 `_win32_fill_rect(hwnd, 0, 0, 屏宽, 屏高)`**。
  反过来做（先定位尺寸再剥 chrome）客户区会带 chrome 偏移：实测 `-8,-31 1936×1100 @1920×1080`
  （左上溢出屏外、右下留缝）。
- **输入穿透（命中判定）**：`glfwWindow._update_click_through_state` 每帧用**真实光标**
  （`glfw.get_cursor_pos`，窗口坐标）推进 pick 采样点（`_sync_pick_cursor` → `renderer.update_pick_mouse`，
  按 framebuffer/window 比例换算像素），再由 `_is_click_through_target` 决定 `WS_EX_TRANSPARENT`。
  ⚠ 穿透窗口在透明处**收不到 `WM_MOUSEMOVE`**，只靠事件路径（`MouseMoveEvent`）会把采样点冻在旧位置。
- **导出成品同语义**：`game.json` 的 `{"window": {"mode", "width", "height"}}` 由
  `PlayerBootstrap.run` 交给同一个 `apply_start_preferences`（`mode=overlay` 或 overlay 场景 → 无边框全屏）。
- **agent 侧**：无专 op（设置面板 ≠ agent op 面；见 §13.5）。
- **实机自检**：`python Utils/Dev/overlay_probe.py --content <x,y> --blank <x,y>`
  （Win32 断言：整屏 + 无标题栏/边框 + LAYERED/TOPMOST；真实光标下 `WS_EX_TRANSPARENT`
  在有内容处关闭、透明处打开）。`Test/_runs/` 下可复现截图与像素采样。
- **测试**：`Test/Application/Editor/test_pie_settings.py`（core；持久化/钳位/映射/Overlay 强制 borderless/profile/导出窗口字段）；
  `Test/Application/Core/test_window_click_through.py`（core；铺满顺序 + 穿透命中源，无 GL）。

---

## 10. Action 契约（GUI ↔ agent op 映射）

> 单一权威表：每个 op ↔ 对应 UI 入口（同路径）↔ 触发的 GUI 状态联动。
> 守卫：`Test/Application/Editor/test_action_contract.py` 强制本表 ↔ `engine_editor_mcp.ops.OPS`
> ↔ `LiveCommandServer._register_ops()` 三方集合相等；新增/删除 op 必须同步本表。

**同步机制图例**

| 代号 | 含义 |
|---|---|
| `D` | 数据层直读 — Immediate-mode 面板每帧从同一数据源读取（SceneManager / Grid / SimulationController / canvas），op 写数据层即自动同步 |
| `C` | 回调/失效链 — 必须显式触发（`SelectionController` 回调通知、`EditorGizmoLayer.invalidate_*`、`TransformGizmo` 状态机） |
| `Q` | 命令队列 — `enqueue` → 渲染线程 StartFrame 执行（GPU 资源/显隐/高亮） |

| op | UI 入口（同路径；`—` = 诊断/内部/无面板入口） | GUI 状态联动 | 机制 |
|---|---|---|---|
| `sim.play` | Scene Information ▸ ▶ Run | Run/Pause/Stop 按钮态、状态行文本、PIE 窗口设置生效 | D + Q |
| `sim.stop` | ■ Stop | 按钮态、状态行、PIE overlay 复位 | D + Q |
| `sim.state` | 状态行文本（Stopped/Running） | — | D |
| `view.set_mode` | Scene Type 3D/2D/Overlay 按钮 | 按钮高亮、编辑器视口相机投影、`scene.game_type`（决定 PIE 相机） | D + C |
| `view.set_grid` | View 菜单 ▸ Show Grid | 菜单勾选态、视口网格显隐 | D + Q |
| `ui.panels` | View 菜单（面板列表本体） | —（只读快照） | D |
| `ui.panel` | View 菜单 ▸ 面板勾选 | 面板 窗口显隐（与菜单勾选同一 `panel.visible` 数据层；扩展窗口同样适用）；Node Editor 额外返回 view 诊断（节点/组框/组标题屏幕矩形、`group_boxes`、`group_io`（GroupStart/GroupEnd 节点与真实 pin）、`group_title_texts`、`group_descriptions`、框选状态）。诊断只读纯 Python 快照；**不得在渲染帧外调用 node-editor 原生 `get_selected_nodes()`**（无 editor context 会崩溃） | D |
| `ui.mouse` / `ui.mouse_button` | 鼠标（真实光标 + ImGui 事件） | hover / 按钮态 / 点击命中 | D |
| `ui.click` / `ui.drag` | 鼠标点击 / 拖拽（逐帧） | hover / 选中 / 拖拽链路 | D |
| `ui.wheel` / `ui.key` | 滚轮 / 键盘 | 画布缩放 / 快捷键 | D |
| `camera.get` | Inspector 选中摄像机实体 | — | D |
| `camera.set` | Inspector Camera 字段 | Inspector 回显、视口/PIE 相机生效 | D + Q |
| `renderer.snapshot` | —（渲染器诊断） | — | — |
| `threads.snapshot` | —（线程诊断；`Utils/Dev/thread_probe.py` 同数据源） | — | — |
| `perf.profile` | —（分相计时开关；`Doc/Dev/phase_profiling_protocol.md`） | — | — |
| `perf.phases` | —（分相统计；同 `PerfStatsLayer` 数据源） | — | — |
| `path.roots` | —（路径根与宏；`extdev/paths_and_macros.md`） | — | — |
| `entity.list` | Entities 树 | — | D |
| `entity.get` | Inspector 检视区 | — | D |
| `entity.add` | 工具条 + New / 空区右键 New Entity | 树新增行；**自动选中**（高亮 + Inspector + 轮廓 + gizmo 隐藏） | D + C |
| `entity.rename` | Inspector 名称框 | 树条目文本 | D |
| `entity.delete` | 工具条 🗑 / 右键 Delete | 树删除；scope: one/tree/list（默认 tree；one 子实体重挂）；**选中级联清理**（自身或祖先被删 → 轮廓/gizmo 同步清除） | D + C |
| `entity.transform` | Inspector Transform / gizmo 拖拽 | Inspector 数值、gizmo 位置、轮廓位置 | D + C |
| `entity.visible` | 行首眼图标（editor）+ Inspector Visible 勾选（render） | scope one/tree/list（editor 默认 tree，render 默认 one）；眼图标父+子孙递归；render 只写目标 MeshRenderer（默认不递归） | D + Q |
| `entity.reparent` | 树拖拽 | 树层级、世界变换 | D |
| `selection.get` | Inspector 标题（Entity #id） | — | D |
| `selection.set` | 视口点选（G/R/S 模式）/ 树点击 | Inspector 切换实体、**树自动展开祖先（reveal）**、轮廓高亮、gizmo 显示（默认 true） | C |
| `selection.clear` | 树空白点击 | 全清（数据层 + 轮廓 + gizmo） | C |
| `component.types` | Inspector Add Component 列表 | — | D |
| `component.list` | Inspector 组件区 | — | D |
| `component.add` | Inspector Add Component | 组件区出现该段；MeshRenderer 自动绑 Cube 网格 | D + Q |
| `component.remove` | 组件区 `-` 按钮 | 组件段消失；MeshRenderer 同步注销 GPU 资源 | D + Q |
| `component.get` | Inspector 字段 | — | D |
| `component.set` | Inspector 字段编辑 | 字段回显、材质/网格/颜色视口更新、**数值范围钳制**（`FIELD_CLAMPS`） | D + Q |
| `scene.list` | Scene 下拉列表 | — | D |
| `scene.switch` | Scene 下拉选择 | 场景名/实体树/节点图/视口模式全量刷新、**选中清理** | D + C |
| `scene.create` | + New Scene | 新场景**成为活跃**（同 switch 全链 + 选中清理） | D + C |
| `scene.save` | 💾 | —（落盘） | — |
| `scene.load` | 📂 | 同 switch 全链 + 选中清理 | D + C |
| `resource.list` | Resources 面板 | — | D |
| `resource.find` | Resources 搜索 | — | D |
| `resource.material.get` | 材质检视 / Inspector 材质区 | — | D |
| `graph.list` | Node Editor 画布（同一 canvas 实例） | — | D |
| `graph.types` | Add 菜单目录 / 扩展节点包（只读发现） | — | D |
| `graph.add` | Add 菜单 | 画布出现节点（不要求连线） | D |
| `graph.link` | 引脚拖拽连线 | 画布连线、下游控件引用下拉更新 | D |
| `graph.unlink` | 选中连线 Delete | 连线消失 | D |
| `graph.remove_node` | 选中节点 Delete | 节点与其连线消失（批量 `nodes=[...]`） | D |
| `graph.set_props` | 节点卡控件 | 卡片字段回显（引用型 props 联动见 §7） | D |
| `graph.set_description` | 节点卡 Description 展开区 | 描述文本回显（空串=清除） | D |
| `graph.validate.start` | 工具条 Validate | 校验任务状态（报告窗口） | D |
| `graph.validate.state` | Validate 窗口轮询 | — | D |
| `graph.validate.report` | Validate 报告窗口 | 报告展示；点击条目聚焦节点（UI 侧行为） | D |
| `graph.validate.cancel` | Validate 窗口 Cancel | — | D |
| `graph.export` | 工具条/菜单 Export | —（落盘） | — |
| `graph.import` | 工具条/菜单 Import（validate_first） | 画布整体替换、场景 node_graph 同步 | D |
| `graph.fit` | 工具栏 Fit | 画布视图适配全部节点 | D |
| `graph.group.merge` | 右键 Merge into Group | 生成组框；节点位置不变 | D + Q |
| `graph.group.ungroup` | 右键 / Groups 窗口 Ungroup | 组框消失；成员与子组保留 | D + Q |
| `graph.group.delete` | Live/工具删除组框 | 组框（含子组）与组内 GroupStart/GroupEnd 消失；用户成员节点保留 | D + Q |
| `graph.group.destroy` | 右键 / Groups 窗口 Destroy Group | 组框、子组和全部成员节点一起删除 | D + Q |
| `project.open` | File ▸ Open Project | 场景/资源/节点图全量重载、选中清理 | D + C |
| `project.save` | File ▸ Save Project / Save As | 场景文件落盘、窗口标题去脏标 | — |
| `project.export` | File ▸ Export… | 审计日志输出；目标目录旧导出被干净重建（`output/` 实验数据保留） | — |
| `extension.list` | Extensions 菜单（列表本体） | 扩展状态/贡献 op 清单查询（扩展 op 发现入口） | D |
| `extension.docs` | —（agent 文档发现，L0 索引 + L1 详情） | 实时读取 `ExtensionDocsRegistry`（manifest `docs` + `AGENT.md` + `ctx.docs` + 节点包 `rules`） | D |
| `extension.python` | —（agent 诊断/覆盖；Extensions 菜单只显示状态） | 解析结果与覆盖写入 `editor_state/extensions.json`（v2）；`extension.list` 与 `ext.<id>.status` 同步可见 | — |
| `extension.enable` | Settings ▸ Extensions ▸ 启用 | 装载日志、`ext.<id>.*` op 注册（增量扫描）、面板打开；**不写菜单勾选**（菜单勾选 = 面板可见性，见 `ui.panel`） | D + C |
| `extension.disable` | Settings ▸ Extensions ▸ 取消启用 | 卸载 + 扩展 op 注销 + 条目从 Extensions 菜单消失 | D + C |
| `extension.reload` | Settings ▸ Extensions ▸ Reload | 卸载清理（threads/docs/ops/pack/widgets/`sys.modules`）→ 重读 manifest → 重新装载并保留面板可见态与重绑节点；PIE 运行时禁用并拒绝 | D + C |
| `extension.rescan` | Settings ▸ Extensions ▸ Rescan（或 CLI 触发） | 增量扫描扩展目录发现新增/更新/移除的未装载扩展；不打断已装载扩展实例与状态 | D |
| `settings.get` | Settings 面板 ▸ Common（选项本体） | 无（只读） | D |
| `settings.set` | Settings 面板 ▸ Common / Export；Edit ▸ Preferences… | 控件值即时反映新值；字体缩放/语言在下一渲染帧生效（含面板标题） | D + Q |
| `debug.events` | Settings ▸ Debug ▸ Terminal（开关 + 事件类型勾选） | 勾选变化即时生效；未勾选的事件不打印且不 consume（与旧 `_SILENT_EVENTS` 同行为） | D |
| `hotkeys.list` | Help ▸ Hot Keys…（面板只读总表本体） | 无（只读快照；`scope` 过滤 editor/viewport/node_editor/pie） | D |
| `device.save` | —（agent / 节点 `SaveDeviceData` 同实现） | 返回 paths / meta_path / samples / duration_s / written / scope；不改变录制状态 | — |
| `console.tail` | —（agent 诊断；stdout/stderr tee 环形缓冲） | 返回 seq/level/text 行（since 增量轮询） | — |
| `frame.request` / `frame.fetch` | —（内部；`engine_capture` 封装） | — | — |
| `editor.quit` | 窗口关闭按钮 | 全链清理退出（PIE 先行停止） | — |
| `instance.info` | —（agent 启动前先查：谁占了这个端口 / 在做什么） | 只读快照（端口台账 + state / runtime_alive / uptime_s） | — |
| `instance.describe` | —（agent 运行中改描述） | 端口台账的 purpose / owner / tags / touches / notes 更新；`engine-editor-cli ports` 立即反映 | — |

**规则**

1. **双向覆盖**：(a) 每个 op 必须在本表登记且有 UI 同路径或明确标 `—`；(b) 每个 UI 动作要么
   有 op 同路径，要么在本表明确标注 agent-only（当前无 agent-only 动作 — 全部 UI 动作均可被 op 驱动）。
2. **选中链唯一入口**：任何选中写入（UI 点选 / op / 控制器）必须经 `SelectionController` —
   它一步同步四件套：`SceneBrowserController`（数据层）→ `OutlinerID`（轮廓）→
   `TransformGizmo`（gizmo 状态机）→ `_notify_selection_changed()`（相机/光图标失效回调）。
   任何"改变实体存在性/场景归属"的操作（delete / scene.switch/load/create / project.open）
   完成后必须收敛到 `SelectionController` 清理选中（当前实现点：
   `SceneBrowserController.delete_entity`、`EditorHost._clear_editor_selection`）。
3. **面板 reveal**：`ScenePanel` 检测到选中变化（不论来源）→ 强制展开该实体祖先链一次
   （`imgui.set_next_item_open`），保证视口点选 / MCP 选中嵌套实体时树中可见。
4. **新增 op 全链检查单**（第 6 步为 GUI 契约步）：
   ① `LiveCommandServer` 注册实现 → ②`ops.py` 加 OpSpec → ③ docgen 重生成 ops.md →
   ④ 本表加行（UI 入口/联动/机制）→ ⑤ `test_editor_mcp_package` + `test_action_contract` 通过 →
   ⑥ 若触达 GUI 状态：按联动列验收（必要时补 e2e 截图证据）。

---

## 11. GUI 自由度分级与审核闭环（2026-10-11 立项）

> 动机：控件选择与业务目标不匹配（枚举值域用自由文本框等）反复出现 →
> 把「自由度」变成设计期显式决策 + 审核期可判定清单。

### 11.1 自由度模型（先定级，再选控件）

| 级别 | 定义 | 判据 | 允许控件族 | 示例 |
|---|---|---|---|---|
| **L0 低自由度** | 分支写死（固定动作/结果） | 用户无法表达集合外的值 | Button / Checkbox / 确认弹窗 / 菜单项 | 「确认关闭?」弹窗；显示开关（Toggle） |
| **L1 中自由度** | 受控枚举（有限已知集合） | 值域可完整枚举且**已实现** | Combo / 单选组 / 弹出选择菜单 | Light 类型二选一；Add Component 弹出类型菜单；波特率列表；COM 口列表 |
| **L2 高自由度** | 开放输入（值域不可枚举） | 用户可表达任意合法值 | InputText / 可编辑 Label / 多行框 **+ 后台约束管理**（clamp/校验/解析） | entity 改名；文件路径；数值范围字段（经 `FIELD_CLAMPS`） |

### 11.2 硬性规则

1. **匹配规则**：控件族必须与自由度级别匹配。**L1 枚举以自由文本框呈现 = 违规**
   （反例：`Light.light_type` 曾以文本框呈现 → 2026-10-11 修复）。
2. **假自由度禁令**：L1 选择集只允许登记**已实现且测试过**的值 —
   不得为未实现功能预留下拉项（例：`MediaPlayer.fit` 的 contain/cover 未实现 → 暂不登记）。
3. **L2 约束义务**：每个 L2 控件必须存在后台约束路径（`FIELD_CLAMPS` 钳制 / 路径校验 /
   解析回退），否则不得上线（违反 = 无限输入直通业务层）。
4. **单点声明**：枚举字段选择集登记于 `Application/Core/Scene/ComponentRegistry.FIELD_CHOICES`
   （单一权威；检查器经 `SceneBrowserController.get_component_fields` 消费）；
   数值范围登记 `FIELD_CLAMPS`（同文件）。

### 11.3 开发标注义务（主程）

- 每个新交互控件在实现处必须**可判定自由度级别与业务目的**：
  - 数据驱动字段控件 → 经 `FIELD_CHOICES` / `FIELD_CLAMPS` 声明（自动携带级别）；
  - 手工控件（按钮 / 专属编辑区）→ 代码注释标注 `[自由度: L0/L1/L2] 目的: ...`；
- 新字段/动作同时适用 §10（op 双向覆盖 + 新增 op 全链检查单）。

### 11.4 Reviewer 审核清单（不通过即返回）

| # | 检查项 |
|---|---|
| 1 | 自由度级别已标注，且与控件族匹配（L1 非文本框；L0 非输入类） |
| 2 | L1 选择集登记于 `FIELD_CHOICES` 且全部值已实现 |
| 3 | L2 存在后台约束路径（clamp / 校验 / 解析） |
| 4 | 业务目的陈述与控件自由度自洽（目的 → 允许级别 → 实际控件，三步对照） |
| 5 | 涉及新 op/动作时，§10 Action 契约行已补且计数守卫通过 |
| 6 | （扩展窗口）`close_policy` 已声明 + `on_ui_event` 收尾 + `UIExtensionBase` 继承 —— `review_extension.py` 自动查（ExtDev 协议 §7） |

### 11.5 反例库与审计记录

| 日期 | 位置 | 问题 | 处置 |
|---|---|---|---|
| 2026-10-11 | `Light.light_type` 检查器 | L1 枚举以自由文本框呈现 | `FIELD_CHOICES` 登记 + `ScenePanel` Combo 渲染（同批修复 `TextDisplay.align`） |
| 待审计 | 全部通用组件字段（ScenePanel 通用检视） | 逐个核对 str/数值字段的应有自由度与约束 | 分批进行，新发现入本表 |
| 2026-10-11 | PIE Settings / `FIELD_CHOICES` / ExtensionMenu / device 面板 / widgets / ResourcePanel / Export 提示 | **"?" 现象**：UI 字面量含字体图集外字符（中文、`▶■✗`、`←→`、`▸`） | 全量改英文/FA 图标/`->`；守卫 `test_ui_text_safety` + reviewer C7 上线（见 §12） |

---

## 12. 文本与字形安全（2026-10-11 — "?" 现象根治）

### 12.1 根因

UI 字体经 `hello_imgui.load_font_ttf_with_font_awesome_icons` 加载（`EditorImguiLayer._load_fonts`），
字形图集 = **ASCII + Lati**字面量** → `?`（守卫拦）; **经 `I18n.t()` 的条目 + 用户数据** ✅（2026-10-12 起合并系统 CJK 字体, 见 §13.4
图集外的字符一律渲染为 `?`——**这不是"图标坏了"，是字形缺失**：

| 类别 | 码点 | 现状 |
|---|---|---|
| CJK 中文 | U+4E00+ | segoeui/Inter 无 CJK 字形 → `???`（曾致 PIE Settings / 字段标签 / 扩展面板乱码） |
| 箭头 | U+2190-21FF（`← → ↑ ↓`） | 图集外 → `?`（imgui 文本内禁用；`->` 替代） |
| 几何/装饰 | U+25A0-25FF（`▶ ■ ●`）、U+2700-27BF（`✓ ✗ ★`） | 图集外 → `?` |
| 安全标点 | `— – ' ' " " • … · ×` | ✅ 图集内，可用 |

### 12.2 规则（imgui 字面量）

1. **只用安全字符集**（单一权威 = `Test/Application/Editor/test_ui_text_safety.py` 的
   `_SAFE_RANGES`）：ASCII / Latin-1 / `— – ' ' " " • …` / FA 私有区 / `\n \t`。
2. **图标一律用 FontAwesome 常量**：
   `from imgui_bundle import icons_fontawesome_6 as fa` + `getattr(fa, "ICON_FA_XXX", "")`（兜底防呆）
   ——不要手写 `▶ ■ ✗` 等符号。
3. **数据驱动的 UI 文本同样适用**（选择集 label / 列表 / 菜单文案）——例：
   `ComponentRegistry.FIELD_CHOICES` 的值直接进检查器 Combo；守卫覆盖其字面量，
   动态拼装列表由 review 清单（§11.4）把关。
4. 中文 UI 文案**只走 `I18n.t()`**（2026-10-18 zh 已发布：`_meta.fonts` 声明字体、宿主自动合并
   → 中文可渲染；**字面量仍禁** — `_SAFE_RANGES` 继续拦 CJK 字面量，语言切换
   由词条表驱动）。**用户数据**（场景名/实体名含中文）随字体合并可正常显示（按需光栅化）。
   面向 agent 的 JSON（op summary / 日志文本）不受限。
   → 键规范、不翻译边界（含 agent 面裁决）、目录与守卫：`Doc/Dev/i18n_protocol.md`。
5. **print 的独立约束（GBK 控制台）**：`▸(U+25B8) ✗(U+2717) ▶ ► ✓` 等**不在 GBK** →
   print 到管道会 `UnicodeEncodeError`（实测 2026-10-11）；`→ ← ★ ■ ≤ — × ─` 在 GBK 可用。

### 12.3 守卫与反例

- **守卫**：`test_ui_text_safety.py`（core）— AST 扫描 `Application/Editor/**` 全部
  `imgui.*() / hello_imgui.*()` 调用的字符串常量 + `FIELD_CHOICES` → 违规 FAIL；
  含规则自检（CJK 拦/箭头拦/安全集放行，防规则退化）。
- **修复反例库**（2026-10-11 全量）：PIE Settings×7、`FIELD_CHOICES`×5、ExtensionMenu×2、
  device 面板×4（`✗`→FA、中文→英文+FA 图标示范）、node_editor widgets×4（`→←`→`-><-`）、
  ResourcePanel×1、Export 提示 `▸`×2（print/GBK）。
- 扩展侧同规则见 `Doc/ExtDev/extension_dev_protocol.md` §7 + 审查器 C7。

---

## 13. Settings 面板与设置体系（2026-10-12）

> 结构借鉴 MATLAB / Blender settings：**左侧页面列表 + 右侧当前页内容**；
> 扩展贡献页与 core 页**同级**展示。本面板同时充当"主应用开发者侧管理"的验证载体
> （协议 → 自由度标注 → 文本安全 → Action 契约 → 测试 → 文档 全链走一遍）。

### 13.1 组成

| 文件 | 职责 |
|---|---|
| `Application/Editor/UI/panels/SettingsPanel.py` | 面板本体（左导航 + 右内容）+ **页面注册表**（core / 扩展共用） |
| `Application/Editor/EditorSettings.py` | 设置服务：单一读写入口（键表 / 钳制 / 枚举 / 落盘 / pending 应用） |
| `Application/Editor/I18n.py` | 文案表：`t(key)`（当前语言 → en → 键名）+ `set_language` |
| `Application/Editor/Config/settings.json` | 落盘位置（env `MGE_EDITOR_SETTINGS` 可覆盖 — 测试沙箱） |

入口：**Edit ▸ Preferences…**（标签经 `I18n.t("menu.edit.preferences")`）→ `SettingsPanel.open()`；
面板亦在 **View 菜单**自动出现（UIManager 动态枚举 `_panels`，无需登记）。

### 13.2 页面注册表（扩展贡献点 = 与 core 同级）

```python
SettingsPage(id="common", title_key="settings.page.common", draw_fn=_draw_common_page, order=0)
SettingsPanel.register_page(page)                 # 重名 / 空 id → ValueError（不静默改写）
SettingsPanel.register_page(page)                 # 页面集排序: (order, id)
SettingsPanel.unregister_pages_by_owner("ext_x")  # 扩展卸载保险丝（与 purge_ui 对称）
```

- `title_key` 是 **I18n 键**（绘制时解析 → 语言切换后左列表标题即时更新）；无词条 → 回退键原文，
  因此扩展页可直接用自有文案作键。
- **窗口标题也可翻译**：`BasePanel.title_key`（设置后 `begin_panel` 渲染
  `t(title_key) + "###" + name`，imgui ID 固定 → 语言切换不影响 dock 身份/折叠状态）。
- 内置页：`Common`（order 0）/ `Export`（order 10，PIE 设置迁入 — §9）。
- 扩展贡献页（规划 M1：`ctx.settings(schema)` 自动生成 + 注册 — 见
  `Doc/ExtDev/extension_dev_protocol.md` §6/§7）。

### 13.3 键位（首版）与约束

| 键 | 类型 | 约束 | 应用点 |
|---|---|---|---|
| `ui.font_scale` | float | `CLAMPS` 0.7..1.6 | `EditorImguiLayer.apply_font_scale` → `style.font_scale_main` |
| `ui.language` | 语言代码 | 由 `Locale/*.json` **动态推导**（未知/越界 → 默认 en；未 `ui_complete` 的草稿不在选项内） | `I18n.set_language`（协议 `i18n_protocol.md` §5） |
| `server.port` | int | `INT_CLAMPS` 1024..65535；默认 8977 | 下次启动 `LiveCommandServer.start()`；env `MGE_EDITOR_MCP_PORT` 优先 |

- **未知键 → `KeyError`**（不静默创建任意键）；非法数值 → 回默认；`set` 返回**定格值**。
- 自由度标注：`Common` 页字号/语言 = **L1 受控枚举**、Port = **L2 开放输入 + 钳制**；
  `Export` 页模式 = L1、预设 = L0、宽高 = L2（钳制委托 SimulationController）。
- 启动覆盖（`Application/Editor/StartupOptions.py`）与面板同键：`--port` / `--language` /
  `--set k=v` / `--settings JSON`；只作用于本次进程，不写回 `settings.json`。
  环境变量 `MGE_EDITOR_MCP_PORT` 仍优先于 `server.port`。

### 13.4 线程模型 + 字体管线（free-threaded 关键）

- 任意线程可 `get` / `set`（锁保护 + 锁内落盘，低频）；
- **应用只在渲染线程帧首**：`EditorImguiLayer.OnRender` 开头 `EditorSettings.apply_pending()`
  （imgui style 是渲染线程资产）；启动期 `OnAttach` 在 `_load_fonts()` 后 `load()` + `apply_all()`；
- 字体缩放走 imgui 1.92 **`style.font_scale_main`**（`io.font_global_scale` 已不存在）；
- 中文字形：`I18n.font_candidates()` 汇总各语言目录 `_meta.fonts`（zh 声明
  Windows `msyh.ttc` / macOS `PingFang.ttc` / Linux Noto/WQY），`_merge_cjk_font()` 逐个合并
  （`merge_to_last_font=True`；`CJK_FONT_CANDIDATES` 仅旧目录兜底）。1.92 动态字体按需光栅化，
  **无字形范围参数**（旧 `glyph_ranges` 方案作废），未渲染的汉字零成本。
  **新增语言只增 JSON `_meta.fonts`，不改本层代码**（语言适配正交性）。

### 13.5 agent 侧（Action 契约）

| op | 语义 |
|---|---|
| `settings.get` | `{key?}` 省略 key = 全量；UI 同路径 = 面板自身（只读，D） |
| `settings.set` | `{key, value}` → 校验+钳制 + 落盘 + **下一渲染帧**生效（D + Q）；`server.port` 例外：下次启动才重建监听 |

三方一致（§10 表 ↔ `ops.py` ↔ `_register_ops`）由 `test_action_contract.py` 守卫（82 op）。

### 13.6 测试

`Test/Application/Editor/test_editor_settings.py`（core，53 checks）：默认值 / 落盘往返 / clamp /
枚举回退 / 未知键 KeyError / 损坏 JSON 容错 / pending 出队且只应用一次 / I18n 命中与回退 /
页面注册表（重名、空 id、owner 清理、排序）/ `settings.*` op 行为链 /
`server.port` 钳制与启动参数覆盖（`--port` / `--language` / `--set`）。

## 14. UI 展开图（控件归属速查）

> 事实源：`Doc/Dev/ui_map.json`；人读版：`Doc/Dev/ui_map.md`（自动生成）。
> 地图只描述 UI 结构/显隐/归属/关联测试，不复制 op 参数定义；action 契约仍以 §10 为准。

```powershell
python Utils/Dev/test_map.py ui tree
python Utils/Dev/test_map.py ui show editor.panel.scene
python Utils/Dev/test_map.py ui affected Application/Editor/UI/panels/ScenePanel.py
python Utils/Dev/test_map.py ui tests editor.panel.scene
python Utils/Dev/test_map.py ui coverage
python Utils/Dev/test_map.py ui check
python Utils/Dev/test_map.py ui render
```

- 每个 control 记录：`id / label / kind / parent / owner / source / visible_when / actions /
  opens / tests / scenarios`；`visible_when` 只能引用 `states` 中的状态。
- `agent_only` 列出没有 GUI 入口的诊断 op（例如渲染器/线程快照、内部抓帧）；
  `ui coverage` 要求其余 public op 至少有一个 control 映射。
- **UI 开发 DoD**：改控件/显隐/菜单项时，同步更新 `ui_map.json`，必要时补 `scenarios/*.py`
  与测试节点，然后运行 `ui render`、`ui check`、`test_runner --tier gui`；
  `test_ui_map.py` 在 core 批次守卫 source/test/scenario/action 引用。
- GUI 场景已由 runner 自动发现：`python Utils/Dev/test_runner.py --tier gui`。

---

## 15. 输入热键注册体系（2026-11-04）

> 动机：热键散在 `EditorInputLayer`（G/R/S/Space 事件分支）、节点编辑器（Delete）、
> `glfwWindow` / 运行时（Esc），主菜单里还挂着一批**没接线**的快捷键标注（Ctrl+N/S/Z…）。
> 人和 agent 都无法回答"按这个键会发生什么"。

**单一事实源**：`Application/Core/Input/Hotkeys.py`（数据 + 和弦解析 + 排序/快照，**不 import imgui**
— Core 会进导出成品）＋ `Application/Editor/HotkeyActions.py`（编辑器动作实现 + 注册）
＋ `Application/Editor/HotkeyDispatch.py`（ImGui 匹配与派发 `poll()` / `fired()`）。

| 消费方 | 取数方式 |
|---|---|
| 人（GUI） | Help ▸ Hot Keys… → `HotkeysPanel`（只读表：scope 分组 + 过滤 + 鼠标提示开关） |
| agent（CLI/MCP） | `hotkeys.list`（可选 `scope`）→ `{count, scopes, hotkeys[]}`，与面板同一 `snapshot()` |
| 真实按键 | `poll()`（每帧 ImGui 帧首，派发 `dispatch=global`）/ `fired(id)`（拥有者按语境询问） |

**数据口径**

| 字段 | 取值 | 含义 |
|---|---|---|
| `kind` | `key` / `mouse` | `mouse` 仅提示（`MMB drag` / `Wheel`），不参与派发 |
| `dispatch` | `global` / `owner` | `global` 由 `poll()` 派发（`impl` 必填）；`owner` 由拥有者在自己的上下文里 `fired(id)` |
| `scope` | `editor` / `viewport` / `node_editor` / `pie` | 面板分组顺序 |
| `description_key` | `hotkey.<id>` | en/zh 双语；`i18n_tool` 把 `hotkey.` 视为动态命名空间，由 `test_hotkeys.py` 保证覆盖 |

**约束（启动期即失败，不是文档约定）**

1. 重复 `id`、同一 scope 内重复和弦、`global` 无 `impl`、未知 scope/kind/dispatch → `ValueError`。
2. **先有实现才注册**：菜单里没接线的占位不登记（否则面板又变成"写着但按了没用"）。
3. 文本框聚焦（`io.want_capture_keyboard` / `want_text_input`）时热键一律让路。
4. 迁移后不再有硬编码键位：`EditorInputLayer` 的 G/R/S/Space 分支已删除，改由注册表派发；
   节点编辑器 Delete 改为 `fired("node_editor.delete")`（顺带修掉"文本框里按 Delete 删节点"）。

**测试**：`Test/Application/Core/test_hotkeys.py`（core，29 checks）：和弦解析/规范化、
注册约束、生产表每条都有 en/zh 文案、`hotkeys.list` 在 ops + `LiveCommandServer` 双注册、
面板数据与注册表逐条相同、`EditorInputLayer` 无残留键位。
