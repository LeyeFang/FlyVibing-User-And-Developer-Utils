# Engine op 完整参考

> 由 `python -m engine_editor_mcp.docgen` 从 `ops.py` 生成 — 勿手改。
> CLI: `engine-editor-cli call <op> k=v ...`; MCP(lite): `engine_call(op, args)`。
> 旧工具名可用（如 `editor_run_pie` → `sim.play`）。数组/对象值在终端里请加引号。

## 运行控制

### `sim.play`

启动 PIE（等同 Run 按钮；启动前硬预检，force 跳过 / auto_fix 自动修）

预检只看“必然不生效”的状态（如未注册节点类型 → 图不会求值）。被拦时返回 {"error": "preflight_failed", "problems": [...]}，每条带 fix（可复制命令）与 owners（缺哪个扩展）；原因同时写入 sim.state 的 last_error，force 运行时 sim.state 会一直带 forced_unknown_types。lockstep=false 时 PIE 渲染不再等编辑器帧（旧行为让 PIE 被编辑器帧率钉死；见 Doc/Dev/phase_profiling_protocol.md）。

- `force` (bool, 可选) — true=跳过未知节点类型等预检硬拦（默认 false）
- `auto_fix` (bool, 可选) — true=先启用缺失扩展并就地补全画布节点，再启动
- `lockstep` (bool, 可选) — true=PIE 渲染与编辑器严格逐帧交替（旧行为/确定性对照）；默认 false=解耦

- 示例: `engine-editor-cli call sim.play force=true auto_fix=true`

### `sim.stop`

停止 PIE（等同 Stop 按钮）

- 示例: `engine-editor-cli call sim.stop`

### `sim.state`

查询模拟状态（state / runtime_alive / lockstep；运行时附带 pie_fps 与帧分布）

- 示例: `engine-editor-cli call sim.state`

## 设备会话

### `device.save`

不停采保存设备录制（session/buffer；返回 paths/samples/written）

- `device` (str, 可选) — 会话名（省略 = 自动绑定唯一会话）
- `save_scope` (enum, 可选) — "session"（默认）/ "buffer"
- `elapsed_s` (float, 可选) — 保存前 pump 到的仿真时间（可选）
- `tag` (str, 可选) — 文件名标签（可选）
- `pool` (str, 可选) — 池作用域（可选）
- `pump` (bool, 可选) — 保存前补齐数据（默认 true）

- 示例: `engine-editor-cli call device.save device=VALUE save_scope="mesh"`

## 视图 / 摄像机

### `view.set_mode`

设置 Scene Type（3d / 2d / overlay；含 game_type + 视口）

- `mode` (enum, 必填) — "3d" / "2d" / "overlay"

- 示例: `engine-editor-cli call view.set_mode mode="2d"`

### `view.set_grid`

显示/隐藏编辑器视口网格（View 菜单 Show Grid 同路径）

- `visible` (bool, 必填) — true=显示 false=隐藏

- 示例: `engine-editor-cli call view.set_grid visible=true`

### `camera.get`

读取场景摄像机（Transform + Camera）

- `role` (enum, 可选) — "3d"(默认) / "2d" / "overlay"

- 示例: `engine-editor-cli call camera.get role="2d"`

### `camera.set`

修改场景摄像机（仅传字段）

- `role` (enum, 必填) — "3d" / "2d" / "overlay"
- `position` (json, 可选) — [x,y,z]
- `rotation` (json, 可选) — [x,y,z] 角度
- `projection` (enum, 可选) — "persp" / "ortho"
- `ortho_size` (float, 可选)
- `fov` (float, 可选)

- 示例: `engine-editor-cli call camera.set role="2d" position=[x,y,z]`

## 界面面板

### `ui.panels`

列出编辑器面板（内置 + 扩展窗口）及可见性

- 示例: `engine-editor-cli call ui.panels`

### `ui.panel`

读/写单个面板可见性（打开/关闭；与 View 菜单同路径）

Node Editor 额外返回 view 诊断: canvas_w/zoom/mouse/selected_nodes/box/nodes/groups（只读）。

- `name` (str, 必填) — 面板名（ui.panels 列表；如 Node Editor/Scene/Settings）
- `visible` (bool, 可选) — true=打开 false=关闭（省略 = 只读）
- `toggle` (bool, 可选) — true=取反（可选；与 visible 二选一）

- 示例: `engine-editor-cli call ui.panel name=VALUE visible=true`

### `ui.mouse`

移动鼠标（屏幕坐标；同时移动真实 GLFW 光标并聚焦编辑器）

- `x` (float, 必填) — 屏幕 X
- `y` (float, 必填) — 屏幕 Y

- 示例: `engine-editor-cli call ui.mouse x=5 y=5`

### `ui.mouse_button`

按下/抬起鼠标键（down=true/false；0/1/2 = 左/右/中）

- `down` (bool, 必填) — true=按下 false=抬起
- `button` (int, 可选) — 0=左键（默认）/1=右键/2=中键
- `x` (float, 可选) — 可选：同时移动到的 X
- `y` (float, 可选) — 可选：同时移动到的 Y

- 示例: `engine-editor-cli call ui.mouse_button down=true button=0`

### `ui.click`

在 (x,y) 执行真实点击（移动→按下→抬起，跨 3 帧）

- `x` (float, 必填) — 屏幕 X
- `y` (float, 必填) — 屏幕 Y
- `button` (int, 可选) — 0=左键（默认）/1=右键/2=中键

- 示例: `engine-editor-cli call ui.click x=5 y=5`

### `ui.drag`

从 (x0,y0) 拖到 (x1,y1)（逐帧移动，默认 8 步）

- `x0` (float, 必填) — 起点 X
- `y0` (float, 必填) — 起点 Y
- `x1` (float, 必填) — 终点 X
- `y1` (float, 必填) — 终点 Y
- `steps` (int, 可选) — 中间移动帧数 1..120（默认 8）
- `button` (int, 可选) — 0=左键（默认）/1=右键/2=中键

- 示例: `engine-editor-cli call ui.drag x0=5 y0=5`

### `ui.wheel`

滚轮输入（dy 正数向上；画布缩放/列表滚动）

- `dy` (float, 必填) — 纵向滚轮量，正数向上
- `dx` (float, 可选) — 横向滚轮量（默认 0）

- 示例: `engine-editor-cli call ui.wheel dy=5 dx=0`

### `ui.key`

按下/抬起键盘键（key=escape/delete/… 或 ImGui key code）

- `key` (str, 必填) — 键名或整数 code
- `down` (bool, 可选) — true=按下（默认）false=抬起

- 示例: `engine-editor-cli call ui.key key=VALUE down=true`

## 渲染器诊断

### `renderer.snapshot`

渲染器状态快照（后端 / GL 信息 / 资源计数 / 视口 / 帧统计; 无头时 available=false）

- 示例: `engine-editor-cli call renderer.snapshot`

## 实体

### `entity.list`

列出实体（roots_only=true 仅根；with_transform=true 附带位姿）

- `roots_only` (bool, 可选) — 默认 false
- `with_transform` (bool, 可选) — true=每项附 transform{position,rotation_deg,scale}（省逐个 entity.get）

- 示例: `engine-editor-cli call entity.list roots_only=true with_transform=true`

### `entity.get`

读取实体快照（组件/层级/可见性/transform）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）

- 示例: `engine-editor-cli call entity.get id=5 name=VALUE`

### `entity.add`

新建实体（Transform only；有选中时成为其子级；自动选中新实体）

返回: {entity_id, name, components, ...} — 后续 op 用 id=entity_id。批量建独立根实体时必须传 parent="none"（否则后建的会成为前一个的子级）。

- `name` (str, 可选) — 实体名
- `parent` (str, 可选) — 父实体 id/名称；"none"=强制根实体

- 示例: `engine-editor-cli call entity.add name=JudgeGreen parent="none"`

### `entity.rename`

重命名实体（不强制唯一）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `new_name` (str, 必填)

- 示例: `engine-editor-cli call entity.rename id=5 name=VALUE`

### `entity.delete`

删除实体（scope: one/tree/list；默认 tree）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `ids` (json, 可选) — 实体 id/名称列表（可选）
- `scope` (enum, 可选) — one / tree（默认） / list
- `reparent_children` (bool, 可选) — scope=one 时子实体重挂到父级（默认 true）

- 示例: `engine-editor-cli call entity.delete id=5 name=VALUE`

### `entity.transform`

设置 transform（编辑器坐标；rotation 角度；relative=相对调整）

坐标约定: position/rotation 一律是**编辑器坐标** X 右 / Y 前 / Z 上，旋转单位=度。2D 场景只看 x / y（z 不参与投影也不控遮挡）。落盘的 .scene 用 GL 坐标（x, z, -y），是另一套表示 —— 不要拿.scene 里的字段顺序反推本 op 的数组顺序。

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `position` (json, 可选) — [x,y,z]
- `rotation` (json, 可选) — [x,y,z] 角度
- `scale` (json, 可选) — 标量或 [x,y,z]
- `local` (bool, 可选) — 本地坐标
- `relative` (bool, 可选) — 位移加/旋转加/缩放乘（gizmo 语义）

- 示例: `engine-editor-cli call entity.transform name=JudgeGreen position=[0,6,0]`

### `entity.visible`

设置可见性（editor=眼图标; render=MeshRenderer；scope one/tree/list）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `ids` (json, 可选) — 实体 id/名称列表（可选）
- `scope` (enum, 可选) — one / tree / list；editor 默认 tree，render 默认 one
- `editor` (bool, 可选) — 编辑器视口
- `render` (bool, 可选) — 运行时渲染

- 示例: `engine-editor-cli call entity.visible id=5 name=VALUE`

### `entity.reparent`

设置父实体（parent="none" 解除）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `parent` (str, 必填) — id/名称/"none"

- 示例: `engine-editor-cli call entity.reparent id=5 name=VALUE`

## 选中

### `selection.get`

当前选中实体

- 示例: `engine-editor-cli call selection.get`

### `selection.set`

选中实体（gizmo=true 同时显示 gizmo）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `gizmo` (bool, 可选) — 默认 true

- 示例: `engine-editor-cli call selection.set id=5 name=VALUE`

### `selection.clear`

清除选中

- 示例: `engine-editor-cli call selection.clear`

## 组件

### `component.types`

已注册组件类型表

- 示例: `engine-editor-cli call component.types`

### `component.list`

实体的组件名列表

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）

- 示例: `engine-editor-cli call component.list id=5 name=VALUE`

### `component.add`

添加组件（MeshRenderer 自动绑默认 Cube）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `type` (str, 必填) — Camera / MeshRenderer / Transform

- 示例: `engine-editor-cli call component.add id=5 name=VALUE`

### `component.remove`

移除组件（Transform 不可移除）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `type` (str, 必填)

- 示例: `engine-editor-cli call component.remove id=5 name=VALUE`

### `component.get`

读取组件字段快照（MeshRenderer 附 mesh/material 摘要）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `type` (str, 必填)

- 示例: `engine-editor-cli call component.get id=5 name=VALUE`

### `component.set`

部分字段更新（Transform/MeshRenderer/Camera 专用 setter）

- `id` (int, 可选) — 实体 id（id / name 二选一）
- `name` (str, 可选) — 实体名（id / name 二选一；重名取首个）
- `type` (str, 必填)
- `fields` (json, 必填) — 字段 dict，如 {"color":[1,0,0]}
- `local` (bool, 可选)
- `relative` (bool, 可选)

- 示例: `engine-editor-cli call component.set id=5 name=VALUE`

## 场景

### `scene.list`

场景列表 + 活跃场景

- 示例: `engine-editor-cli call scene.list`

### `scene.switch`

切换场景（内存态；不写盘 —— 改过磁盘文件请用 reload=true / scene.load）

**不会保存到磁盘**。switch 只把 ECS / 画布切到内存里的另一份场景；手改了 .scene 文件却直接 switch，看到的是内存里的旧数据。

- `name` (str, 必填) — 场景名（scene.list）
- `reload` (bool, 可选) — true=从该场景的 .scene 文件重新读取（手改 JSON 后用）

- 示例: `engine-editor-cli call scene.switch name=MI-SSSEP`

### `scene.create`

新建场景并切换为活跃（含视口/节点图同步）

- `name` (str, 必填)

- 示例: `engine-editor-cli call scene.create name=VALUE`

### `scene.save`

保存当前场景（省略 path 用最近路径）

- `path` (str, 可选)

- 示例: `engine-editor-cli call scene.save path=VALUE`

### `scene.load`

从磁盘加载 .scene 并设为活跃（只加载，不写盘）

- `path` (str, 必填) — .scene 文件路径（相对/绝对）

- 示例: `engine-editor-cli call scene.load path=scenes/MI-SSSEP.scene`

## 资源

### `resource.list`

资源列表

- `kind` (enum, 必填) — mesh / shader / texture / material / prefab

- 示例: `engine-editor-cli call resource.list kind="mesh"`

### `resource.find`

按名查找（返回全部匹配）

- `kind` (enum, 必填)
- `name` (str, 必填)

- 示例: `engine-editor-cli call resource.find kind="mesh" name=VALUE`

### `resource.material.get`

材质详情（shader/颜色/纹理槽/uniform）

- `id` (int, 可选) — id / name 二选一
- `name` (str, 可选)

- 示例: `engine-editor-cli call resource.material.get id=5 name=VALUE`

## 节点图

### `graph.list`

节点图快照（nodes: id/type/owner/alias/description/props/pins; links）

- 示例: `engine-editor-cli call graph.list`

### `graph.types`

发现可用节点类型（含扩展 node_pack）: type/label/category/owner/pins

- `owner` (str, 可选) — 只看某个扩展，如 device
- `category` (str, 可选) — 只看某个分类

- 示例: `engine-editor-cli call graph.types owner=VALUE category=VALUE`

### `graph.add`

添加节点（等同 Add 菜单；不要求连线，可先建节点池）

- `type` (str, 必填) — 节点类型名，如 EntitySpawn / graph.types 查询
- `props` (json, 可选) — 节点属性 dict
- `description` (str, 可选) — 节点描述（agent/新手可读）
- `position` (json, 可选) — [x,y] 画布位置

- 示例: `engine-editor-cli call graph.add type=VALUE props='<json>'`

### `graph.link`

连接两个引脚（from/to 各 {node,pin}；pin 是引脚名，不是 pin id）

引脚名用 graph.list 的 nodes[].pins 查（如 Value / MICode / exec_in）。

- `from` (json, 必填) — {"node":1,"pin":"exec"}
- `to` (json, 必填) — {"node":2,"pin":"exec_in"}

- 示例: `engine-editor-cli call graph.link from={"node":402,"pin":"Value"} to={"node":10800,"pin":"MICode"}`

### `graph.unlink`

删除连线（link=<id> 或 from/to 引脚）

- `link` (int, 可选) — 连线 id（graph.list 的 links[].id）
- `from` (json, 可选) — {"node":1,"pin":"exec"}（与 to 成对）
- `to` (json, 可选) — {"node":2,"pin":"exec_in"}（与 from 成对）

- 示例: `engine-editor-cli call graph.unlink link=500`

### `graph.remove_node`

删除节点及其所有连线（等同画布 Delete）

- `node` (int, 可选) — 节点 id
- `nodes` (json, 可选) — [id, ...] 批量删除（不存在的 id 进 missing）

- 示例: `engine-editor-cli call graph.remove_node nodes=[10800,10801]`

### `graph.set_props`

更新节点属性（props 按 id 白名单改，不要用切片批量套）

- `node` (int, 必填) — 节点 id
- `props` (json, 必填) — {"frequency": 10}

- 示例: `engine-editor-cli call graph.set_props node=10800 props={"frequency": 10}`

### `graph.set_description`

读写节点描述（省略 description=读取；空串=清除）

- `node` (int, 必填) — 节点 id
- `description` (str, 可选) — 节点描述

- 示例: `engine-editor-cli call graph.set_description node=5 description=VALUE`

### `graph.validate.start`

启动干跑校验（静态+模拟；source=canvas/graph）

- `source` (enum, 可选) — canvas(默认) / graph
- `graph` (json, 可选) — source=graph 时必填
- `frames` (int, 可选) — 默认 360
- `dt` (float, 可选) — fake-time 步长；默认 1/60
- `realtime` (bool, 可选) — wall-clock 实速（默认 false）
- `allow_long` (bool, 可选) — 允许 realtime >10s（默认 false）
- `seed` (int, 可选) — 默认 0
- `verbose` (bool, 可选) — 默认 true

- 示例: `engine-editor-cli call graph.validate.start source="mesh" graph='<json>'`

### `graph.validate.state`

校验任务状态（task_id 省略=最新）

- `task_id` (int, 可选)

- 示例: `engine-editor-cli call graph.validate.state task_id=0`

### `graph.validate.report`

取回校验报告（可 save_path 落盘）

- `task_id` (int, 可选)
- `save_path` (str, 可选) — .json/.txt

- 示例: `engine-editor-cli call graph.validate.report task_id=0 save_path=VALUE`

### `graph.validate.cancel`

取消校验任务（帧间生效）

- `task_id` (int, 可选)

- 示例: `engine-editor-cli call graph.validate.cancel task_id=0`

### `graph.export`

导出画布 JSON（path 落盘；inline=false 只回摘要 — 省 token）

- `path` (str, 可选) — 落盘路径（自动补 .json）
- `include_rules` (bool, 可选) — 默认 true；不需规则文档时传 false
- `inline` (bool, 可选) — 默认 true 返回完整图；false 只回 counts+saved_path

- 示例: `engine-editor-cli call graph.export path=VALUE include_rules=true`

### `graph.import`

导入图替换画布（validate_first 默认开；有静态 error 拒绝）

- `graph` (json, 可选) — graph dict（或 path）
- `path` (str, 可选) — .json 文件
- `validate_first` (bool, 可选) — 默认 true

- 示例: `engine-editor-cli call graph.import graph='<json>' path=VALUE`

### `graph.fit`

视图适配全部节点（等同节点编辑器工具栏 Fit；截图前常用）

- 示例: `engine-editor-cli call graph.fit`

### `graph.group.merge`

把选中节点合并为组（等同画布右键 Merge into Group；不改节点位置）

- `nodes` (json, 必填) — [2,3] 或节点 alias 列表
- `alias` (str, 可选) — 组别名；省略自动 group_N

- 示例: `engine-editor-cli call graph.group.merge nodes=[2,3] 或节点 alias 列表 alias=VALUE`

### `graph.group.ungroup`

拆分组框（保留成员节点与子组；等同 Groups 窗口 Ungroup）

- `group` (str, 必填) — 组 gid 或 alias

- 示例: `engine-editor-cli call graph.group.ungroup group=VALUE`

### `graph.group.delete`

删除组框（默认连同子组；只删元数据，成员节点保留）

- `group` (str, 必填) — 组 gid 或 alias
- `recursive` (bool, 可选) — 默认 true；false 只删当前组框

- 示例: `engine-editor-cli call graph.group.delete group=VALUE recursive=true`

### `graph.group.destroy`

销毁组（组框、子组和全部成员节点一起删除；等同画布 Destroy Group）

- `group` (str, 必填) — 组 gid 或 alias
- `recursive` (bool, 可选) — 默认 true；false 只销毁当前组

- 示例: `engine-editor-cli call graph.group.destroy group=VALUE recursive=true`

## 工程

### `project.open`

打开 .myproj 工程（资源+场景全加载）

- `path` (str, 必填) — .myproj 路径

- 示例: `engine-editor-cli call project.open path=VALUE`

### `project.save`

保存工程（File ▸ Save Project；带 path = Save As）

- `path` (str, 可选) — 省略=保存到当前路径（需已保存过）；提供=Save As

- 示例: `engine-editor-cli call project.save path=VALUE`

### `project.export`

导出工程包（File ▸ Export；include_player=true 附游戏层成品）

- `target_parent` (str, 必填) — 父目录 → 输出 <target_parent>/<Name>/
- `include_player` (bool, 可选) — 默认 true（含 runtime 自包含）；false=纯工程包

- 示例: `engine-editor-cli call project.export target_parent=VALUE include_player=true`

## 扩展体系

### `extension.list`

扩展列表+状态+扩展 op（ext.<id>.* 在此发现）

扩展 op 为运行期增量注册（不在本静态表中）— 用 extension.list 获取当前清单。

- 示例: `engine-editor-cli call extension.list`

### `extension.docs`

读取加载时注入的扩展文档（渐进披露：省略 id → L0 索引；给 id [topic] → L1 详情）

统一暴露扩展 manifest `docs`、`AGENT.md`、`ctx.docs` 与节点包 `rules`；默认 L0 只返回摘要、when_to_use 与 topic 目录，避免把扩展文档灌爆上下文。

- `id` (str, 可选) — 扩展 id（如 bci / virtual / device）；省略返回 L0 总索引
- `topic` (str, 可选) — 单篇文档主题名（如 node_rules / agent），需配合 id

- 示例: `engine-editor-cli call extension.docs    # L0 索引
id=bci   # L1 全量
id=bci topic=node_rules   # 单 topic`

### `extension.python`

读/写扩展解释器（manifest `python` 协议）— 给 path 即覆盖并立即生效

返回 `{id, loaded, override, python:{mode, source, executable, exists, declared, probe, problems, children}}`。覆盖写入 `%APPDATA%/FlyVibingEngine/editor_state/extensions.json`（version 2）。

- `id` (str, 必填) — 扩展 id（如 device）
- `path` (str, 可选) — 解释器路径；空串 = 清除覆盖（回落 env → manifest → 引擎）
- `probe` (bool, 可选) — 只读时是否做 import 自检（默认 true）

- 示例: `engine-editor-cli call extension.python id=device   # 只读
id=device path=C:/envs/eeg/Scripts/python.exe   # 覆盖`

### `extension.enable`

启用扩展（等同 Extensions 菜单勾选; 加载 on_load/on_enable）

- `id` (str, 必填) — 扩展 id（如 sigproc）

- 示例: `engine-editor-cli call extension.enable id=VALUE`

### `extension.disable`

停用扩展（on_disable/on_unload + 注销其全部 ops）

- `id` (str, 必填) — 扩展 id

- 示例: `engine-editor-cli call extension.disable id=VALUE`

### `extension.reload`

热重载单个扩展（卸载清理 sys.modules/pack/widget → 重读 manifest → 重新装载；PIE 运行时拒绝）

单窗口迭代开发入口；返回 `{id, reloaded, status, version, elapsed_ms, purged_modules, rehydrated_nodes, panel_state, ops, orphaned_threads, warnings, error}`。

- `id` (str, 必填) — 扩展 id（如 virtual / my_ext）
- `force` (bool, 可选) — 跳过 manifest reload.allow=false 与原生二进制告警（默认 false；PIE 运行时始终拒绝）

- 示例: `engine-editor-cli call extension.reload id=sigproc`

### `extension.rescan`

重新扫描扩展目录，热发现新建或更新的扩展（无需重启编辑器；不影响已装载扩展）

- 示例: `engine-editor-cli call extension.rescan`

## 设置

### `settings.get`

读取编辑器设置（省略 key = 全量; UI: Settings 面板 Common 页）

- `key` (str, 可选) — 如 ui.font_scale / ui.language

- 示例: `engine-editor-cli call settings.get key=VALUE`

### `settings.set`

写入编辑器设置（校验+钳制 → 持久化 → 下一渲染帧生效）

- `key` (str, 必填) — 如 ui.font_scale / ui.language
- `value` (json, 必填) — 新值（数值 / 字符串）

- 示例: `engine-editor-cli call settings.set key=VALUE value='<json>'`

### `debug.events`

读写 Debug ▸ Terminal 事件上报配置（enabled / events）

- `enabled` (bool, 可选) — 总开关
- `events` (json, 可选) — [key, ...] 或 "a,b"；未知 key 丢弃

- 示例: `engine-editor-cli call debug.events events=["input.key","scene.new"]`

## 输入热键

### `hotkeys.list`

热键总表（Help ▸ Hot Keys 面板同源注册表；key/mouse + scope + 说明）

- `scope` (enum, 可选) — editor / viewport / node_editor / pie（省略 = 全部）

- 示例: `engine-editor-cli call hotkeys.list scope=viewport`

## 线程诊断

### `threads.snapshot`

线程注册表快照（注册/未注册漂移/停滞检测; 见 Doc/Dev/threading_protocol.md）

- 示例: `engine-editor-cli call threads.snapshot`

## 性能诊断

### `perf.profile`

开关分相计时（见 Doc/Dev/phase_profiling_protocol.md）

- `on` (bool, 可选) — true=开 / false=关（省略=查询当前状态）
- `reset` (bool, 可选) — true=清空样本（已开启时不会自动清 → 对照实验必须带）
- `target` (enum, 可选) — "editor"(默认) / "pie" / "all"

- 示例: `engine-editor-cli call perf.profile on=true reset=true`

### `perf.phases`

分相统计快照（帧内各相排他时间/占比/百分位 + 未归因时间）

- `target` (enum, 可选) — "all"(默认) / "editor" / "pie"
- `text` (bool, 可选) — true=附带人读表格

- 示例: `engine-editor-cli call perf.phases target="mesh" text=true`

## 路径与宏

### `path.roots`

路径根与宏（engine/project/game/output/cwd + 可解析单个 spec）

宏: <EngineRoot>(别名 <EditorRoot>) / <ProjectRoot> / <GameRoot> / <OutputRoot> / <Cwd>，大小写不敏感；`<` `>` 在 Windows 上是非法文件名，所以不会与真实目录混淆。相对路径默认落在 output 根。未知宏返回 resolve.error（不静默降级）。扩展侧等价接口: ctx.paths.resolve(spec)。

- `resolve` (str, 可选) — 要解析的路径 spec（可含 <Macro>），返回 expanded 与 absolute
- `text` (bool, 可选) — true=附带人读摘要

- 示例: `engine-editor-cli call path.roots resolve=VALUE text=true`

## 编辑器

### `console.tail`

读引擎控制台日志（stdout/stderr tee；since/lines/level）

- `since` (int, 可选) — 只返回 seq > since（轮询用）
- `lines` (int, 可选) — 最多返回多少行（默认 200，上限 4000）
- `level` (str, 可选) — 按级别过滤：info / warn / error

- 示例: `engine-editor-cli call console.tail since=0 lines=0`

### `editor.quit`

请求关闭编辑器（下一帧正常退出）

- 示例: `engine-editor-cli call editor.quit`

### `instance.info`

本实例自述（端口 / 目的 / 归属 / 工程 / 场景 / PIE 状态）— 启动前先查，能复用就不另起

静态部分来自端口台账（`<tmp>/engine_editor_mcp/ports/<port>.json`），实时部分是本帧状态（state / runtime_alive / uptime_s）。另一个 agent 据此判断会不会撞同一工程，避免两个实例抢同一个 PIE 窗口。

- 示例: `engine-editor-cli call instance.info`

### `instance.describe`

改写本实例的对外描述（purpose / owner / tags / touches / notes）— 写台账，立即对后来者可见

用于「这个实例接下来要做什么」—— 启动时没写描述、或用途变了时补写。

- `purpose` (str, 可选) — 这一实例在做的事（如：SetUIText PIE 验证）
- `owner` (str, 可选) — 归属（agent:xxx / 人名）
- `tags` (json, 可选) — 标签（列表或逗号串）
- `touches` (json, 可选) — 这一实例可能写入的目录/文件（列表或逗号串）
- `notes` (str, 可选) — 给后来者的提醒（如：别在此实例跑全量测试）

- 示例: `engine-editor-cli call instance.describe purpose="SetUIText PIE 验证" owner=agent:codebuddy tags="ui,pie"`
