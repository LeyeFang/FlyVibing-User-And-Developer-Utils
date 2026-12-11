# Doc/ExtDev — 扩展开发者文档（社区）

> **读者**：为引擎编写 **扩展（Extension）** 的社区开发者 —— 引擎团队以外的开发者，
> 以及**无上下文的 AI agent**（本区文档自包含：开发扩展**不需要**阅读 `Doc/Dev/` 内部协议）。
>
> 产品名：`FlyVibingEngine`（引擎仓 `FlyVibing-Engine`，配套工具仓 `FlyVibing-User-And-Developer-Utils`）。

---

## 1. 从这里开始

| 步骤 | 入口 |
|---|---|
| ① 理解扩展体系是什么 | `extension_dev_protocol.md` §1（三层模型与适用范围） |
| ② 写第一个扩展（3 文件最小样例） | `extension_dev_protocol.md` §2 快速上手 |
| ③ manifest（extension.json）字段参考 | §4（含状态语义/broken 规则） |
| ④ 生命周期与 ctx 能力 | §5 / §6（M0 实装 vs M1/M2 规划） |
| ⑤ 扩展 UI / 节点包 | §7 / §8（`[M1]` 设计约定） |
| ⑤b **写数据 / 文件落在哪** | `paths_and_macros.md`（相对路径默认 `output/`；宏 `<OutputRoot>` / `<ProjectRoot>` …；`ctx.paths.resolve()`；**不要用 `os.getcwd()`**） |
| ⑤c **第三方包（成品里也要能 import）** | `extension_dependencies.md`（manifest `python.runtime`；`engine` = 装进产物运行时 / `bundle` = 整包环境；**不声明 = 导出失败**） |
| ⑥ agent 工具链（MCP / CLI / Skill） | §9 生态核心 + `../User/editor_mcp_guide.md` |
| ⑦ 测试与提交检查单 | §12 / §14 |
| ⑧ 静态审查（提交前必跑） | `python FlyVibing-User-And-Developer-Utils/packages/extension-kit/review_extension.py <扩展目录>`（manifest/代码/完备性全查） |

## 2. 官方示例扩展（对照学习 — 推荐先读源码）

| 扩展 | 目录（本仓库） | 状态 | 示范内容 |
|---|---|---|---|
| SignalProcess | `Application/Functions/SignalProcess/` | skeleton（可装载） | 最小 extension.py + `ext.sigproc.info` op 注册 |
| SerialParallelDevice | `Application/Functions/SerialParallelDevice/` | v0.7.0 | **官方完整示例**：独立监视面板 + Device Manager + 逻辑设备名（`@alias` 自持台账）+ USB 自动重绑 + `ext.device.*` ops + NodePack + 面板↔场景同步 |
| VirtualDevice | `Application/Functions/VirtualDevice/` | v0.1.0 | **设备族面板模板（官方示例）**：watch/record 分离 + 实时示波器 + 显示滤波（因果 IIR）+ `ext.virtual.*` 九件套 + 设置持久化; 厂商复制指南见其 README |
| BCIAlgorithm | `Application/Functions/BCIAlgorithm/` | partial | FBCSP/CCA 算法资产迁移规划 |

> 每个扩展目录内含 `TODO.md`（状态档案 + 落地清单），是本展示范。
> **接手维护 SerialParallelDevice 的 agent**: 先读 `Application/Functions/SerialParallelDevice/HANDOFF.md`（交接书，含已定裁决/坑/下一步/验收）
> 与 `HANDOFF_PROMPT.md`（可直接粘给新会话的启动提示词）。

## 3. 获取方式与生态（过渡期 → 目标）

- **当前（过渡期）**：扩展开发在引擎仓库内进行（`Application/Functions/**`）；agent 工具链经
  `FlyVibing-User-And-Developer-Utils/packages/editor-mcp` 的 wheel 安装（`engine-editor-cli setup` 可向任意工作区装配 skill + mcp.json）。
- **目标（规划）**：SDK 包（类型存根 + 脚手架模板 + 文档）+ 一条安装命令的开发者体验；
  剥离路径与触发条件见 `../Dev/ecosystem_plan.md`。

## 4. 硬性约定速览（详细见规范全文）

- **命名空间**：一切对外贡献挂在 `ext.<id>.`（ops / 节点类型 `ext.<id>.<Type>`）；
  不得覆盖内置名字（除非 manifest 显式 override 且接受警告）。
- **版本闸门**：`api_version` 必须与宿主兼容（当前 `"1"`），否则扩展被隔离为 broken。
- **依赖方向**：扩展可依赖引擎公开能力（`ctx.*` / SDK），**严禁** monkey-patch 引擎内部；
  引擎仓库代码不得反向 import 扩展（唯一例外 = ExtensionManager 动态导入）。
- **线程纪律**：后台线程不得触碰 UI；唯一通道 `ctx.ui.post`（`[M1]`）；见规范 §10。
- **窗口完备性**（含 ui 的扩展）：继承 `UIExtensionBase` + 声明 `close_policy`（窗口 X 语义）+
  实现 `on_ui_event` 收尾 —— 语言层强制 + 审查器自动查；见规范 §7。
- **测试**：每个扩展必须带自测（无头可跑）；见 §12。

---

## 5. 文档地图（本区）

| 文档 | 内容 |
|---|---|
| `extension_dev_protocol.md` | **规范全文**（14 节）：快速上手 / manifest / 生命周期 / ctx 能力 / UI / 节点包 / MCP-CLI 生态 / 线程 / 测试 / 实装地图 / 提交检查单 |
| `ui_development.md` | **UI 开发指南**：`ctx.ui.register_window`、`UIExtensionBase`、`close_policy`、线程/测试/审查 |
| `ui_recipes.md` | **面板配方**：参数行 / 设置持久化 / 表格 / 日志 / 波形 / 确认框 / 禁用原因 / 线程队列 / 无头自测，复制就能跑 |
| `../dev/imgui_api` | **控件目录**（生成物）：按用途归类的 imgui-bundle 接口、返回形状、`##` 作用域、flag 速查、宿主侧禁用清单 |
| `node_development.md` | **节点开发指南**：`NodePackRegistry`、node_pack.py、pins/fields、evaluator、发现与校验 |
| `example_development.md` | **Example 开发指南**：场景 + 节点图 + README + PIE/干跑/导出验收 |
| `paths_and_macros.md` | **路径与宏**：默认 `output/`、`<OutputRoot>`/`<ProjectRoot>`/`<GameRoot>`/`<EngineRoot>`、`ctx.paths` 与导出行为 |
| `extension_dependencies.md` | **扩展依赖契约（`python.runtime`）**：`engine` / `bundle` / `none` 声明、导出校验与成品 probe |
