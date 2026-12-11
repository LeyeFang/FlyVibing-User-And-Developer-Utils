# Example 开发指南（从场景到可运行成品）

> 读者：实验设计者 / 扩展作者 / agent。目标：构建一个 **Example**（场景 + 节点图 + README +
> 可复现验证 + 可导出成品），使用工具仓现有接口，不修改引擎核心。
>
> 当前官方示例：`Examples/MI`（MI 左右手范式）与 `Examples/RestingState`（睁眼/闭眼静息态）。
> 本文是面向工具使用者的构建流程；历史构建进度板已归档至
> `Doc/Dev/archive/examples_plan.md`。

## 1. Example 的交付物

每个 Example 至少包含：

```text
Examples/<Name>/
  <Name>.myproj              # 工程入口（scenes 列表 + startup_scene + resources）
  scenes/<Name>.scene        # 模板实体 + 节点图
  README.md                  # 范式、时间线、别名、码值/设备名、如何改名/改参数
```

如果要交付给实验员，再导出一份成品：

```text
rst/<Name>/
  <Name>.myproj
  scenes/*.scene
  game.json
  run_game.cmd               # 双击启动（自带 runtime）
  output/                    # 实验数据
```

设计工程和成品分开；改实验改 `project/Examples`，不要手改成品的 `Application/`。

## 1.1 社区 Example 注入（不污染主线）

社区作者**不要**把示例复制进仓库 `Examples/`，也不要改官方 `.myproj`/场景；把示例放到用户目录：

```text
%APPDATA%/FlyVibingEngine/examples/<Name>/
  <Name>.myproj
  scenes/*.scene
  README.md
```

- 测试/便携部署可用 `FVE_EXAMPLES_DIR`（旧 `MGE_EXAMPLES_DIR`）指向任意目录。
- `.myproj` 顶层写提供者签名：

```json
{
  "name": "MyTask",
  "provider": "@ACME",
  "startup_scene": "scenes/MyTask.scene"
}
```

- `File ▸ Open Example` 会扫描官方 `Examples/`、测试夹具、用户目录，以及已启用扩展
  自动登记的 `<extension_dir>/Examples/`（§1.2）；
  项目名后显示灰色 `@ACME`。未写 `provider` 的用户示例默认显示 `@Community`，
  不会冒充官方。
- 也可直接打开：`engine-editor-cli call project.open path="%APPDATA%/FlyVibingEngine/examples/MyTask/MyTask.myproj"`。
- 社区示例只属于本机/当前用户；不要把它登记进
  `Application/Functions/official_extensions.json`，也不要指望安装包分发。
  要给别人用，走 `project.export` 的用户态游戏包，并让使用到的扩展显式声明
  `signature`/`export`。
- 不要把社区扩展放进 `Application/Functions/` 就当"内置"：那里整个目录在 `.gitignore` 里，
  只有 allowlist 白名单行放行的才随仓库/安装包分发；其余即使放了也只是本机 `local`
  （默认停用），换个机器就没了。

## 1.2 扩展自带 Example（推荐）

如果 Example 依赖某个扩展的节点/设备，把示例放在扩展目录里，不要复制到用户目录：

```text
<extension_dir>/Examples/<Name>/
  <Name>.myproj
  scenes/*.scene
  README.md
```

- 扩展 **enable** 时宿主自动登记 `<extension_dir>/Examples`；`File ▸ Open Example`
  立即出现，扩展 **disable/unload** 时自动移除。无需改 manifest，也无需复制文件。
- **前提是扩展处于启用状态**（2026-11-10 规则，见 dev protocol §3.3）：
  - 挂在 `Application/Functions/` 且 **在 mainline allowlist 内**（`official_extensions.json`
    = `.gitignore` 白名单）→ `builtin`，恒激活，示例一定出现；
  - 挂在 `Application/Functions/` 但**不在** allowlist（开发副本/社区夹具）→ `local`，
    默认**停用**，在 Settings ▸ Extensions 勾一次即可（`extension.enable id=<你的 id>` 等价）；
  - 装在 `%APPDATA%/FlyVibingEngine/extensions` → `user`，同样需要勾选。
  - **提示会自己说明**：扩展停着但带 `Examples/` 时，`File ▸ Open Example` 底部会显示灰字
    `"<扩展> — N 个示例（扩展未启用）"`，点下面那行「启用 <扩展>」就地启用，不用先找设置页。
  - 排查"我的示例没出现"：先看 Settings ▸ Extensions 里该项的 `scope` / `status` 与示例根目录
    合并显示（每个扩展展开详情会列出已注册根目录与数量）；`extension.list` 有同样字段。
- 引擎只读扩展目录，**不写用户示例目录**：不会覆盖用户自建同名示例，也不会在
  卸载后留下副本。
- 签名默认取扩展 manifest 的 `provider`（缺省 `@<id>`）；单个 `.myproj` 仍可用
  `provider` 覆盖。菜单显示为 `Name @Provider`，重名但不同提供者靠灰色签名区分。
- 若示例根目录不在扩展目录下（例如多个扩展共享的 fixture），在 manifest 声明：

```json
{
  "capabilities": ["examples"]
}
```

  然后在 `on_load(ctx)` 中登记/撤销：

```python
def on_load(self, ctx):
    ctx.examples.register(os.path.join(ctx.extension_dir, "shared_examples"),
                          provider="@ACME")
```

- 宿主在 unload/disable 时自动清空该扩展登记的全部根目录；扩展不需要自己实现
  拷贝、判重、版本更新或清理。旧式 `.injected.json` 注入副本在源扩展根目录仍
  注册时会被菜单忽略，避免出现两份同名示例。
- 扩展示例是**本机运行时资产**：不要把 `export:false` 扩展的示例放进主线 `Examples/`，
  也不要指望它进入安装包；跨机器交付走 `project.export` 游戏包或单独分发扩展。

### 1.3 多级目录与级联菜单组织（§6.5）

当官方或扩展携带较多示例工程时，可直接按子目录分类存放，宿主会自动构建 `File ▸ Open Example` 级联子菜单：

```text
<examples_root>/
  <Category>/
    <SubCategory>/
      <Project>/
        <Project>.myproj
        scenes/*.scene
```

- **叶节点判定与防下钻**：包含 `.myproj` 的子目录直接视为示例叶节点渲染，不再继续向 `Assets/`、`scenes/`、`output/` 等内部目录扫描；仅包含子目录、自身不含 `.myproj` 的非空目录渲染为级联子菜单。
- **单层扁平兼容**：传统的 `<root>/<Project>/<Project>.myproj` 仍直接平铺在当前层级显示，不会多包一层冗余菜单；多个示例根下的同名分类目录会在同层级自动合并。
- **深度上限与过滤**：最大目录递归深度为 **4 层**；空目录、`.` 开头隐藏目录、`.venv*` / `.git` / `__pycache__`（`VendorDirs`）以及 `dist` / `output` / `build` / `_runs` 自动跳过；未启用扩展底部的「N 个示例（扩展未启用）」计数同步使用相同的递归统计规则。

## 2. 推荐构建顺序

### ① 建工程与场景

用编辑器打开/新建工程，或者复制一个最小示例骨架：

```powershell
engine-editor-cli call project.open path=C:\path\to\<Name>.myproj
engine-editor-cli call scene.list
engine-editor-cli call scene.create name=<Name>
engine-editor-cli call scene.switch name=<Name>
```

场景里只需要放 **EntitySpawn 模板实体**、相机/光照等模板；运行时由节点图生成实际实体。
不要假设编辑器里的实体在 PIE/成品中直接可见（没有节点图就是空画面）。

### ② 用离线工具搭节点图

```powershell
flyvibing-node-editor rules
flyvibing-node-editor entities scenes/<Name>.scene
flyvibing-node-editor build --spec spec.json --out graph.json
flyvibing-node-editor apply --scene scenes/<Name>.scene --graph graph.json
```

复杂范式优先用节点组（macro），不要复制几十个节点：

```powershell
# 查看组模板/参数
flyvibing-node-editor groups --scene scenes/<Name>.scene

# 示例：把一组 cue 分支写成参数（具体参数以 rules / README 为准）
flyvibing-node-editor apply-ops --scene scenes/<Name>.scene --ops ops.json --write
```

组参数修改后，必须确认它确实更新了成员节点的 `props`；组参数本身不是运行时数据。
尤其串口 `baud_rate`、并行口地址这类值，运行时读的是节点 props。

### ③ 可读性：alias / description / group

- 关键节点加 `@alias`；用 `set_alias` 或 `add_node.alias`。
- 每个组加 `description`（节点卡/组框可展开阅读）。
- 组要有真实 `GroupStart` / `GroupEnd`，不要只画视觉框。
- 用 `graph.fit` 或 `flyvibing-node-editor` 的布局工具整理视图。

### ④ 校验

```powershell
# 静态 + 假时间干跑（L1/L2）
engine-editor-cli validate
# 或离线
python -m flyvibing_node_editor.node_graph_validator scenes/<Name>.scene --frames 360

# 成品入口干跑（无窗口）
.venv-py314t\Scripts\python.exe Application\PlayerEntry.py <Name>.myproj --dry-run --frames 360
```

验收：L1 `0 error`，L2 `0 error`；side-effect 节点在干跑中只写 `ctx.emit_log`，不碰硬件。

### ⑤ PIE 实机验证

```powershell
engine-editor-cli call sim.play
engine-editor-cli call sim.state          # 应返回 Running
engine-editor-cli capture pie --out pie.png
engine-editor-cli call sim.stop
```

至少截取关键时间点（例如 MI 的 0–2 s class cue、2–6 s 重叠、6–10 s rest），确认：

- 可见 cue 与时间线一致；
- 并行/串口码值符合 README；
- 停止后没有残留实体、设备会话或错误日志。

### ⑥ 导出并验证成品

```powershell
engine-editor-cli call project.export target_parent=C:\path\to\out include_player=true
```

导出后进入成品目录，双击 `run_game.cmd`（或命令行启动）验证：

- 窗口正常显示（远程/无物理显示器环境先看渲染呈现层问题，不要误判为场景问题）；
- 场景/节点图从 `scenes/*.scene` 加载；
- `output/` 数据写入正确；
- 成品不包含 `extension.json` 声明 `"export": false` 的本地插件 fixture。

## 3. README 模板

每个 Example 的 README 至少写：

```markdown
# <Name>

## 范式
一句话说明实验任务与目标。

## 时间线
| 时间 | 事件 | 可见实体 | 码值/设备 |
|---|---|---|---|
| 0 s | ... | ... | ... |

## 节点图
- 入口事件：OnGameStart / OnFrameUpdate
- 关键组：@trial / @class_cue / ...
- 关键 alias 与参数：...

## 运行
- 打开方式：File -> Open Example -> <Name>
- 导出：project.export ...
- 设备：@device 逻辑名（不要写死 COMx）

## 修改
- 改臂数/码值/串口参数的具体位置
- 重新校验/导出的命令
```

## 4. 验收清单

- [ ] 场景有模板实体、相机、正确 `game_type`；
- [ ] 节点图有 `OnGameStart` 入口，场景运行后有内容；
- [ ] 关键节点/组有 alias + description；
- [ ] L1 静态校验 0 error；L2 干跑 0 error；
- [ ] PIE 关键帧截图与时间线一致；
- [ ] 成品 `run_game.cmd` 可启动，`output/` 可写；
- [ ] README 包含范式、时间线、码值/设备名、修改入口；
- [ ] 本地插件 fixture 不进入成品（`export:false` 契约）。

## 5. 常见坑

| 现象 | 处理 |
|---|---|
| PIE 空画面 | 没有节点图/没有 EntitySpawn；编辑器实体只是模板 |
| 改了串口/组参数但运行值没变 | 组参数 ≠ 节点 props；改 `SerialSend.props.baud_rate` 或重新展开组 |
| 成品窗口白屏但 PIE 内部抓帧正常 | 远程/无物理显示器呈现层问题，见 `Doc/Dev/remote_display_white_screen.md` |
| 设备换了机器打不开 | 用 `@device` 逻辑名绑定，不要写死 `COM3` |
| 导出后多出插件目录 | 游戏包只按场景节点按需带扩展；本地插件检查 `export:false`，安装包检查 `official_extensions.json` allowlist |
