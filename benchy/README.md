# FlyVibing Benchy (L0–L3)

面向 Agent 的神经工程实验范式构建与工具友好度量化评测基准。

目标：用**定性通过率 + 定量上下文/调用/耗时/自愈指标**验证每一次面向 Agent 的文档、CLI/MCP 或内置工作空间改动是否真的省下上下文与时间且不退化。

## 分级任务（20 Tasks）

| Level | 定位 | 覆盖能力 |
|---|---|---|
| **L0** (5) | 发现与按需披露 | `schema`、`rules` 目录与分节、`pins`、按需披露输出字节上限 |
| **L1** (5) | 图谱只读分析 | `entities`、`find`、`flow`、`query`、`groups` 模板与 `graph_hash` |
| **L2** (6) | 事务改图与安全守卫 | `apply-ops` / `patch` / `link` / `unlink`、`group-merge` 黑盒折叠与 `expand`、`--expect-hash` 乐观锁原子拒绝 |
| **L3** (4) | 神经范式构建与仿真验证 | `cue_window` 注视窗、2 分类运动想象（MI）`build → apply → simulate`、10 Hz SSVEP 闪烁频率与占空比实测、错误引脚自纠闭环 |

> 后续 **L4** 将接入实机编辑器 `engine-editor-cli`（PIE 预览 / 扩展热重载 / 导出），用于在同一基准体系下对比**外置工具链**与**内置 Agent 工作空间**。

## 指标体系（`benchy/run/v2`）

- **通过率与稳定性**：
  - `BSR`（Budgeted Success Rate）：在 calls / stdout_bytes / seconds 预算内的通过率（单次即 `Pass@1`）
  - `Pass^k`（多轮一致性，重复 `--trace` 时输出）：$\frac{1}{|T|}\sum_t (c_t/k)^k$，衡量多轮执行的稳定度（τ-bench 指标）
  - `All-k`：全部 $k$ 轮都通过的任务比例
- **上下文经济性**：
  - `stdout_bytes` / `context_bytes`（含 `stderr`）与 `est_tokens`（中英文混合确定性估算）
  - `bytes/ok`、`tok/ok`、`oracle_bytes_overhead_median`（相对最优路径的上下文倍率）
- **交互效率与自愈**：
  - `FTV`（First-Try Valid Rate）：零报错一次通过率
  - `REC`（Error Recovery Rate）：遇到工具报错的任务中成功自纠并最终通过的比例
  - `DUP`（Duplicate Calls）：同一任务内完全重复的冗余调用数
  - `ESC`（Guard Escapes）：绕过 CLI 直接覆写 `.scene` 的违规次数（应恒为 `0`）

## 常用命令

```powershell
# 1. 跑理论最优基线（Oracle，应 20/20 PASS）
python -m benchy run --levels 0,1,2,3 --runner oracle --json benchy/report_oracle.json

# 2. 跑零操作对照（Noop，应 0/20）
python -m benchy run --levels 0,1,2,3 --runner noop --no-baseline --json benchy/report_noop.json

# 3. 评测真实 Agent Trace（支持重复 --trace 计算 Pass@1 / Pass^k）
python -m benchy run --levels 0,1,2,3 --runner trace --trace run1.json --trace run2.json --json benchy/report_agent.json

# 4. 评测真实本地 ACP Agent（支持对比 bare 裸启动 vs flyvibing / flyvibing_v2 预埋提示词）
python -m benchy run --tasks l0-rules-connection,l0-pins-time-trigger,l1-query-upstream,l2-set-constant,l2-unlink-and-rewire,l3-paradigm-cue-window-group,l3-paradigm-mi-build-sim,l3-paradigm-ssvep-10hz --runner acp --acp-preset qodercli --acp-model qfmodel --acp-mode yolo --prompt-profile bare --json benchy/reports/qoder_bare.json
python -m benchy run --tasks l0-rules-connection,l0-pins-time-trigger,l1-query-upstream,l2-set-constant,l2-unlink-and-rewire,l3-paradigm-cue-window-group,l3-paradigm-mi-build-sim,l3-paradigm-ssvep-10hz --runner acp --acp-preset qodercli --acp-model qfmodel --acp-mode yolo --prompt-profile flyvibing --json benchy/reports/qoder_flyvibing.json
python -m benchy run --tasks l0-rules-connection,l0-pins-time-trigger,l1-query-upstream,l2-set-constant,l2-unlink-and-rewire,l3-paradigm-cue-window-group,l3-paradigm-mi-build-sim,l3-paradigm-ssvep-10hz --runner acp --acp-preset qodercli --acp-model qfmodel --acp-mode yolo --prompt-profile flyvibing_v2 --json benchy/reports/qoder_flyvibing_v2.json

# 5. 前后优化量化对比（含回归门禁）
python -m benchy compare baseline.json candidate.json --md diff.md --fail-on-regression

# 6. 查看任务清单与能力覆盖
python -m benchy list
python -m benchy coverage
```
