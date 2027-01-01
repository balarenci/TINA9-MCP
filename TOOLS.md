# 工具参考

工具调用采用 MCP stdio。下表列出 tools/call 中的工具名和 arguments 字段。pid、window、control、index、expected、offset、limit 为整数，execute、probe、hidden 为布尔值，其余为字符串。分页从 0 开始，每页默认 50 项，最多 300 项。

## 只读工具

| 工具 | 必填 | 可选 | 用途 |
| --- | --- | --- | --- |
| `tina_sessions` | — | — | 列出会话。先核对 pid、window、title、visible 和 enabled。 |
| `tina_windows` | pid | hidden | 列出指定进程的窗口。 |
| `tina_menu` | pid, window | query, offset, limit | 搜索菜单，检查路径、启用和支持状态。 |
| `tina_controls` | pid, window | hidden, query, offset, limit | 读取可见控件的类别、位置和标识，不返回编辑框值。 |
| `tina_surfaces` | pid, window | hidden | 识别工具栏及元件面板。 |
| `tina_dialogs` | pid | hidden | 读取已创建的窗口及内部控件。 |
| `tina_category_profile` | — | — | 查看参考环境的 14 个分类。 |
| `tina_category` | pid | — | 读取当前标签及全局器件名称列表。 |
| `tina_toolbar_list` | pid | — | 查看 27 个工具栏映射和实时状态。 |
| `tina_icon_map` | — | query, offset, limit | 检索 234 个参考图标。 |
| `tina_param_profiles` | — | query, offset, limit | 查代表型号、字段名、预期读数和目标值。 |
| `tina_param_results` | — | query, offset, limit | 重新核验工作目录内的最新测试记录和工程文件摘要。 |

## 控制模式新增工具

| 工具 | 必填 | 可选 | 用途 |
| --- | --- | --- | --- |
| `tina_param_verify` | pid, title | query, value, execute | 在新页选型、修改、保存、打开独立副本并重读。query 留空将遍历全部图标。 |
| `tina_pick` | pid, title | query, value, probe, execute | 在新页选择指定型号。probe 可只检查列表，value 区分精确名称。 |
| `tina_batch` | pid, title | execute, query | 在新页尝试放置、旋转、镜像、读取及删除。图像变化仅作辅助证据。 |
| `tina_lab` | pid, title | execute | 在新页运行电阻和二极管专项测试。 |
| `tina_toolbar` | pid, title, label | execute, probe | 按英文标签操作工具栏。probe 模式用于检查路径和悬停提示。 |
| `tina_select_category` | pid, title, index, expected | execute | 按从零起算的编号切换分类。expected 为预期的当前分类。 |
| `tina_hover` | pid, window, title, control | offset, limit, execute | 移动指针采样前台提示。 |
| `tina_invoke` | pid, window, title, path | execute | 按精确菜单路径发送命令。需另行检查执行结果。 |
| `tina_click` | pid, window, title, control, label | execute | 使用窗口、控件及标签点击按钮，复选框会切换。 |
| `tina_set_number` | pid, window, title, control, value | execute | 向支持的对话框数字框写入并回读，不点击确认。 |
| `tina_open` | pid, title, path | execute | 打开工作目录内已存在的相对路径 TSC 文件。避免同名文档。 |
| `tina_ac` | pid, title | execute | 运行 AC 传输特性分析并导出文本，保留图窗。 |
| `tina_export` | pid, window, title | execute | 将指定的前台 AC 图窗导出为新文本文件。 |

## 调用示例

以下均为 tools/call 的 params 对象。进程号和完整标题为示例值，实际运行先查会话。GUI 状态变化后应重新读取句柄和标题。仅在可信环境使用控制模式。

```json
{"name":"tina_sessions","arguments":{}}
```

```json
{"name":"tina_param_profiles","arguments":{"query":"00-06","limit":1}}
```

```json
{"name":"tina_param_verify","arguments":{"pid":1234,"title":"test - Schematic Editor","query":"00-06","value":"2.2k","execute":false}}
```

需要实测时，将最后一项改为 true 并保持目标窗口在前台。返回 completed 只表示流程已结束。使用下列查询检查 status、before、target、after、reopened 和 files_match。label_only 只核实位号。检查 cleanup_error 了解测试页清理是否有异常。

```json
{"name":"tina_param_results","arguments":{"query":"00-06"}}
```

在已有工程上预览 AC 分析。执行前应先确认电路与保存的扫频设置，关闭其他 AC 图窗。

```json
{"name":"tina_ac","arguments":{"pid":1234,"title":"test - Schematic Editor","execute":false}}
```

## 工具栏映射

menu 路由通过实时菜单名查找，combo 使用组合框，hint 依赖布局和悬停提示。部分工具会改变工程内容。

| 标签 | 路由 |
| --- | --- |
| Open | `File/Open...` |
| Open files from the web | `File/Open from the Web...` |
| Save | `File/Save` |
| Close (Ctrl+F4) | `File/Close` |
| Copy | `Edit/Copy` |
| Paste | `Edit/Paste` |
| Editing tool | `hint:11` |
| Last component | `Insert/Last Component` |
| Wire | `Insert/Wire` |
| Text | `Insert/Text` |
| Hide/Reconnect | `Edit/Hide/Reconnect` |
| Delete | `Edit/Delete` |
| Rotate left | `Edit/Rotate Left` |
| Rotate right | `Edit/Rotate Right` |
| Mirror | `Edit/Mirror` |
| Grid On/Off | `View/Grid` |
| Zoom | `combo:0` |
| Interactive mode On/Off | `Interactive/Start` |
| Select interactive mode | `hint:395` |
| Interactive probe | `hint:414` |
| Select optimization target | `Analysis/Select Optimization Target` |
| Select control object | `Analysis/Select Control Object` |
| Faults enabled | `Analysis/Faults enabled` |
| 2D/3D View | `View/3D View` |
| PCB Design | `Tools/PCB Design...` |
| Find Component | `Tools/Find Component...` |
| Component list | `combo:1` |
