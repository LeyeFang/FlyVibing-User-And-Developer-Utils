# FlyVibing Utils

**语言：** [English](../README.md) | 简体中文

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../LICENSE)
[![Release: 0.8.0](https://img.shields.io/badge/release-0.8.0-2ea44f.svg)](../CHANGELOG.md)
[![FlyVibingEngine: 1.1.0](https://img.shields.io/badge/FlyVibingEngine-1.1.0-6f42c1.svg)](https://github.com/LeyeFang/FlyVibing-Engine)

FlyVibing Utils 是 [FlyVibingEngine](https://github.com/LeyeFang/FlyVibing-Engine) 的配套**外置 Agent 与开发者工具链**。

它围绕神经工程实验构建与 Agent 协同开发而设计，与引擎自身的编辑器工作流及规划中的**内置 Agent 工作空间**长期并存：当你需要连接外部 IDE 助手、离线批量编排/检验节点图或静态审查扩展时，使用本仓库即可。

> **第一次使用 FlyVibingEngine？** 直接看面向使用者的[入门教程](TUTORIAL.md)：从试跑内置示例到用 Agent 搭实验，再到拷贝到实验机运行。

## 工具链如何配合引擎

```mermaid
flowchart LR
    W["实验工作区与 AI 助手"] --> E["editor-mcp (实时编辑器协同)"]
    W --> N["node-editor (离线构图与校验)"]
    W --> X["extension-kit (扩展静态审查)"]
    E --> F["FlyVibingEngine"]
    N --> F
```

| 包 | 定位 | 需要编辑器运行 |
|---|---|---|
| **`editor-mcp`** | 让外部 CLI 与 MCP AI 助手协同操作运行中的编辑器 | 是 |
| **`node-editor`** | 离线构造、查询、局部修改与验证节点图 | 否 |
| **`extension-kit`** | 扩展静态质量检查与无头 UI 自测 | 否 |

## 快速开始

1. 先安装 **FlyVibingEngine**（运行 `FlyVibingEngine-Setup-*.exe` 或从源码启动）。
2. 解压 `FlyVibing-Tools-0.8.0.zip` 并运行 `install.cmd`（macOS/Linux 执行 `sh install.sh`），或在源码目录执行 `pip install -e packages/...`。
3. 跟着 [`docs/TUTORIAL.md`](TUTORIAL.md) 上手试跑示例并接入 AI 助手。

## 技术细节去哪查

| 你需要查的内容 | 对应文档 |
|---|---|
| 面向研究者的端到端流程教学 | [`docs/TUTORIAL.md`](TUTORIAL.md) |
| 安装器参数、离线安装与环境变量路径说明 | [`packaging/README-INSTALL.md`](../packaging/README-INSTALL.md) |
| 实时 CLI/MCP 档位、端口与环境变量参考 | [`packages/editor-mcp/README.md`](../packages/editor-mcp/README.md) |
| 离线节点图命令、节点组宏与校验器文档 | [`packages/node-editor/README.md`](../packages/node-editor/README.md) |
| 扩展静态审查规则与无头 ImGui 测试入口 | [`packages/extension-kit/README.md`](../packages/extension-kit/README.md) |
| 扩展、界面、节点与 Example 开发指南索引 | [`docs/DEVELOPMENT_GUIDES.md`](DEVELOPMENT_GUIDES.md) |

## 关联仓库与许可证

- 引擎主仓库：[FlyVibing-Engine](https://github.com/LeyeFang/FlyVibing-Engine)
- 许可证：[MIT](../LICENSE) © 2026 Leye Fang
