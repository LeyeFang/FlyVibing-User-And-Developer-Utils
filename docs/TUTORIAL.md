# 从零做出一个实验：新手教学

> 面向**神经科学 / 神经工程实验设计者**。本教程只讲**你需要亲手做的步骤和核心思路**，把协议、命令参数和配置细节都收在文末入口，不打断上手节奏。

---

## 第一步（5 分钟，纯手动）：打开内置示例并导出第一份成品

先自己看清“编辑实验”和“发给被试机运行”的体验差别：

1. **安装并启动 FlyVibingEngine**：运行安装程序 `FlyVibingEngine-Setup-*.exe`，安装后从开始菜单打开编辑器。
2. **打开官方范式示例**：在顶部菜单点 **File ▸ Open Example**，选 **SSVEP** 或 **MI** 看看示例场景与节点图长什么样。
3. **预览试跑**：点工具栏 **Play** 在编辑器内预览刺激效果；按 **Esc** 即可确认并退出预览。
4. **保存与导出到自己的实验文件夹**（例如 `D:\Experiments\MyParadigm`）：
   - 点 **File ▸ Save Project As…** 存一份**设计工程**到 `project\`（体积很小，方便你随时回炉修改、用 Git 备份）；
   - 点 **File ▸ Export** 导出**独立成品**到 `rst\`。

> **做到这一步，你就分清了两样东西**：改范式只改 `project\`；要把实验带到其他实验台机，只拷 `rst\` 文件夹过去，**双击里面的 `run_game.cmd` 就能脱离编辑器运行**，数据会自动落进 `output\`。

---

## 第二步（用 Agent 协同搭自己的实验）

FlyVibingEngine 原生面向 **Agent 协同研发**：既可以通过配套工具接入你常用的外部 AI 助手，未来也将与编辑器**内置 Agent 工作空间**并存——你可以挑自己顺手的协作方式：

1. **准备环境与工作区**：按安装说明装好 `FlyVibing-Tools` 并为你的实验文件夹启用助手支持（安装与客户端接入步骤见文末参考，完成后重载一次 IDE 窗口）。
2. **保持编辑器打开**，用自然语言对 AI 助手描述你的实验需求，例如：
   > “在当前工作区帮我做一个左右手运动想象范式：左右两类提示随机各出现 30 次，每次提示显示 2 秒、间隔 4 秒。先搭好场景与节点图并跑预览给我看效果，确认后再保存设计工程到 `project/` 并导出成品到 `rst/`。”
3. **直观验收**：看 AI 搭好的节点图与预览截图；如果不满意，继续用人话让它微调参数、时间线或提示样式，满意后让它导出独立成品。

---

## 第三步（上实验机前的 3 个习惯）

1. **上台机前先双击 `run_game.cmd` 实机走查一遍**：确认全屏/窗口表现、刺激节奏与按 `Esc` 安全退出均符合预期。
2. **硬件端口用“逻辑设备名”，不要写死端口号**：在实验里填入类似 `@mibox` 的逻辑名称；换一台实验电脑后，插上硬件并在硬件扩展面板点一次 **Bind current port** 绑定即可，不必修改任何节点图。
3. **实验数据默认落在 `output/`**：保存实验记录使用相对输出路径或路径宏，不要把某台开发机上的本机路径写进实验里。

---

## 技术细节与进阶参考（按需查阅）

本教程刻意略去了所有底层参数与命令细节，需要精确查阅时按场景点下面入口即可：

| 你需要的细节 | 去哪看 |
|---|---|
| 引擎核心心智模型、6 个内置示例说明 | 引擎仓库 `Doc/User/getting_started.md` |
| 离线安装器参数（`--offline` / `--workspace` / `PATH`） | [`packaging/README-INSTALL.md`](../packaging/README-INSTALL.md) |
| 外部 CLI / MCP 客户端配置、端口协商与排错 | [`packages/editor-mcp/README.md`](../packages/editor-mcp/README.md) · 引擎仓库 `Doc/User/editor_mcp_guide.md` |
| 离线节点图命令行、`query`/`patch`/`simulate` 模拟探针 | [`packages/node-editor/README.md`](../packages/node-editor/README.md) |
| 自己写硬件驱动、BCI 算法、界面或节点扩展 | [`docs/DEVELOPMENT_GUIDES.md`](DEVELOPMENT_GUIDES.md) · [`packages/extension-kit/README.md`](../packages/extension-kit/README.md) |
