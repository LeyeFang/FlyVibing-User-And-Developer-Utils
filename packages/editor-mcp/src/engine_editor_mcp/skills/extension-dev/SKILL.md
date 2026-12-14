---
name: extension-dev
description: "FlyVibingEngine 扩展开发闭环：查扩展开发规范、生成合规脚手架（ops/nodes/ui）、实现扩展功能、运行静态审查与无头单测、在运行中编辑器热发现/启用/热重载并验收。Use when the user asks to build or modify a FlyVibingEngine extension, OR when the agent needs to self-build a custom node pack, editor UI panel, or Live op (`ext.<id>.*`) to fulfill an experiment/engineering task."
---

# Extension Dev 扩展开发闭环（FlyVibingEngine）

面向**新建或迭代引擎扩展**的 P0 闭环：查规范 → 选目录 → 脚手架 → 实现 → 静态审查 → 无头单测 → 运行期热挂载验收。

## 1. 查规范（先索引，按需读）

```powershell
engine-editor-cli doc outline extdev/README                 # 总览与章节目录
engine-editor-cli doc outline extdev/ui_development         # UI 面板协议（UIExtensionBase / close_policy）
engine-editor-cli doc outline extdev/node_development       # 节点包协议（node_pack / pins / fields）
engine-editor-cli doc outline extdev/paths_and_macros       # 路径解析与宏（ctx.paths.resolve）
engine-editor-cli doc outline extdev/extension_dependencies # 扩展依赖与独立 Python 解释器
```

按节取正文：`engine-editor-cli doc show extdev/<topic>#<节号>`（避免整篇灌入上下文）。

## 2. 选落盘位置

- **外部/用户扩展（默认首选）**：`%APPDATA%/FlyVibingEngine/extensions/<DirName>`，或环境变量 `FVE_EXTENSIONS_DIR` 指向的目录。无需改动引擎仓库即可被热发现与加载。
- **内置扩展（仅限开发引擎内置功能时）**：引擎仓库 `Application/Functions/<DirName>`。

## 3. 生成合规骨架

```powershell
flyvibing-scaffold <ext_id> --out <parent_dir> --caps ops,nodes,ui --json
```

- `--caps` 按需组合 `ops` / `nodes` / `ui`（省略未用能力，保持扩展精简）。
- 生成的目录包含 `extension.json`、入口模块、能力骨架与自带 `tests/`。

## 4. 实现功能（核心红线）

- **Live op 命名空间**：一律注册为 `ext.<id>.*`（禁止占用核心命名空间）。
- **UI 面板协议**：继承 `UIExtensionBase`，显式声明 `close_policy`，通过 `on_ui_event` 响应界面事件；切勿绕过面板基类直接裸画窗口。
- **路径与宏**：所有读写路径通过 `ctx.paths.resolve(spec)` 解析（支持 `<EngineRoot>` / `<ProjectRoot>` / `<GameRoot>` / `<OutputRoot>` / `<Cwd>`），禁止硬编码相对工作目录或把产物写进源码树。
- **可热重载性**：在 `on_disable` / `on_unload` 中清理注册的 op、后台线程、文件句柄与面板状态。

## 5. 静态审查（硬门槛：`fail == 0`）

```powershell
flyvibing-review <ext_dir> --json
```

- 要求返回 `fail == 0`；先修完所有 `[FAIL]` 项再进入单测与热挂载。

## 6. 无头单测

在扩展目录运行自带 `tests/`（使用引擎 Python 环境）：

```powershell
python -m pytest <ext_dir>/tests -v
```

- **UI 测试红线**：必须使用 `headless_imgui()` 上下文管理器；**禁止裸调 `imgui.create_context()`**（会泄漏全局上下文或污染其它测试）。

## 7. 运行期热挂载与验收（无需重启编辑器）

确保编辑器运行中（未运行则 `engine-editor-cli launch --port auto`），依次执行：

```powershell
# 1) 热发现新建或更新的扩展（不影响已装载扩展）
engine-editor-cli call extension.rescan

# 2) 首次启用扩展（执行 on_load / on_enable）
engine-editor-cli call extension.enable id=<ext_id>

# 3) 迭代改代码后热重载（卸载清理 → 重读 manifest → 重新装载；PIE 运行时拒绝）
engine-editor-cli call extension.reload id=<ext_id>
# 也可开启审查联动或文件监听：engine-editor-cli reload <ext_id> --review [--watch]

# 4) 能力验收（按实际 caps 选用）
engine-editor-cli call extension.list                      # 确认状态与 ext.<id>.* 清单
engine-editor-cli call ext.<ext_id>.<op>                   # 调用自定义 op
engine-editor-cli call graph.types owner=<ext_id>          # 验证自定义节点类型与引脚
engine-editor-cli call ui.panel name="<PanelName>" visible=true
engine-editor-cli capture editor --out verify_panel.png    # 截图确认面板渲染
```

## 故障排查

| 现象 | 处理 |
|---|---|
| `extension.enable` 报未知扩展 | 先跑 `engine-editor-cli call extension.rescan`，确认落盘在 `%APPDATA%/FlyVibingEngine/extensions/` 或 `FVE_EXTENSIONS_DIR` 且 `extension.json` 合法 |
| `extension.reload` 被拒绝 | 检查 PIE 是否在运行（先 `sim.stop`），或 manifest 的 `reload.allow` 策略 |
| `flyvibing-review` 报 FAIL | 按 JSON 里的 `errors` 逐条修复（常见：op 未用 `ext.<id>.*`、UI 未声明 `close_policy`、路径未走 `ctx.paths.resolve`） |
| 无头 UI 单测崩溃/污染 | 改用 `headless_imgui()`，移除裸 `create_context()` |
