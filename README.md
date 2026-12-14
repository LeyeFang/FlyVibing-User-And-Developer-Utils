# FlyVibing Utils

**Language:** English | [简体中文](docs/README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Release: 0.9.0](https://img.shields.io/badge/release-0.9.0-2ea44f.svg)](CHANGELOG.md)
[![FlyVibingEngine: 1.2.0](https://img.shields.io/badge/FlyVibingEngine-1.2.0-6f42c1.svg)](https://github.com/LeyeFang/FlyVibing-Engine)

FlyVibing Utils is the companion **external Agent & developer toolchain** for [FlyVibingEngine](https://github.com/LeyeFang/FlyVibing-Engine).

It is designed around neuroengineering workflows and Agent-assisted paradigm authoring, coexisting cleanly alongside FlyVibingEngine's editor workflows and planned **built-in Agent workspace**: use this repository whenever you want external IDE assistants, offline node-graph authoring, or automated extension checks.

> **New to FlyVibingEngine?** Follow the human-friendly [Tutorial](docs/TUTORIAL.md) from trying a built-in example to building with an AI agent and running on a lab PC.

## How the toolkit fits together

```mermaid
flowchart LR
    W["Your Workspace & AI Assistant"] --> E["editor-mcp (Live Editor Control)"]
    W --> N["node-editor (Offline Graph & Validation)"]
    W --> X["extension-kit (Static Extension Review)"]
    E --> F["FlyVibingEngine"]
    N --> F
```

| Package | Role | Editor required |
|---|---|---|
| **`editor-mcp`** | Connects external CLI & MCP AI assistants to a running editor | Yes |
| **`node-editor`** | Builds, queries, patches, and validates node graphs offline | No |
| **`extension-kit`** | Runs static review and headless UI checks for extensions | No |

## Simple getting started

1. Install **FlyVibingEngine** (`FlyVibingEngine-Setup-*.exe` or from source).
2. Download `FlyVibing-Tools-0.9.0.zip` and run `install.cmd` on Windows (`sh install.sh` on macOS/Linux), or install editable packages from source (`pip install -e packages/...`).
3. Follow [`docs/TUTORIAL.md`](docs/TUTORIAL.md) to try a paradigm and connect an AI assistant.

## Where to find technical details

| Topic | Document |
|---|---|
| End-to-end researcher walkthrough | [`docs/TUTORIAL.md`](docs/TUTORIAL.md) |
| Installer flags, offline install, and `PATH` notes | [`packaging/README-INSTALL.md`](packaging/README-INSTALL.md) |
| Live CLI/MCP profiles, ports, and env vars | [`packages/editor-mcp/README.md`](packages/editor-mcp/README.md) |
| Offline node-graph commands, macros, and validator | [`packages/node-editor/README.md`](packages/node-editor/README.md) |
| Extension review rules and headless ImGui harness | [`packages/extension-kit/README.md`](packages/extension-kit/README.md) |
| Extension, UI, node, and example developer guides | [`docs/DEVELOPMENT_GUIDES.md`](docs/DEVELOPMENT_GUIDES.md) |

## Related repository & license

- Engine repository: [FlyVibing-Engine](https://github.com/LeyeFang/FlyVibing-Engine)
- License: [MIT](LICENSE) © 2026 Leye Fang
