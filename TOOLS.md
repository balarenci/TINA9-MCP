# 工具参考

工具调用采用 MCP stdio。下表列出 tools/call 中的工具名和 arguments 字段。pid、window、control、index、expected、offset、limit 为整数，execute、probe、hidden 为布尔值，其余为字符串。分页从 0 开始，每页默认 50 项，最多 300 项。

## 只读工具（18 个）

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
| `tina_compatibility` | pid | — | 汇总当前菜单、工具栏和分类状态，不执行操作。 |
| `tina_analysis_list` | pid | query, offset, limit | 查询实时分析入口、历史记录、当前能否打开及原因。 |
| `tina_dialog_values` | pid, window, title | control, offset, limit | 读取已知识别范围内的控件值和状态。指定 control 可分页读取该控件的选项。 |
| `tina_property_read` | pid, window, title, icon, ref | — | 读取已打开属性窗口的活动行，核对位号和器件类型，不切换焦点。 |
| `tina_tools_list` | pid | query, offset, limit | 查询 26 个 Tools 命令，查看菜单可用性、勾选状态及阻塞原因。 |
| `tina_tools_inspect` | pid, window, title | — | 查看符合条件的 Tools 窗口结构，不读取编辑框内容。 |

## 控制模式新增工具（53 个，共 71 个）

本节列出原有的 22 个控制工具和一个工具窗口关闭命令。其余 26 个独立命令见下表。控制工具省略 `execute` 或传 `false` 只预览。

| 工具 | 必填 | 可选 | 用途 |
| --- | --- | --- | --- |
| `tina_analysis_open` | pid, window, title, path | execute | 打开支持的分析设置窗口，核对类型及取消按钮，保留窗口供检查。 |
| `tina_dialog_select` | pid, window, title, control, expected, label, index, value | execute | 通过原索引和原文本校验，按新索引和精确文本选择，再回读。 |
| `tina_dialog_check` | pid, window, title, control, label, expected, index | execute | 按准确标签和原勾选状态设置二态复选框。expected 为原值，index 为目标值，均为 0 或 1。 |
| `tina_property_open` | pid, window, title, icon, ref | probe, before, execute | 打开已选元件属性并核对身份。probe 为真时定位参考行并读取，可传 before 比较预期值。 |
| `tina_property_focus` | pid, window, title, icon, ref | execute | 激活属性表的参考行，可能触发上一行的输入校验。 |
| `tina_property_stage` | pid, window, title, icon, ref, field, control, before, value | execute | 核对控件、字段和原值后暂填标量并回读，保留属性窗口。 |
| `tina_property_apply` | pid, window, title, icon, ref, field, control, before | execute | 核对当前文本后按 OK，提交窗口全部待确认的修改。不会保存文件。 |
| `tina_save_copy` | pid, window, title | execute | 在工作目录的新子目录中另存原理图，返回相对路径、标题、字节数和摘要，副本成为活动工程。 |
| `tina_export_diagram` | pid, window, title | execute | 通过唯一文本菜单导出前台 TDFWindow 图窗，检查数值行并保留图窗。 |
| `tina_param_verify` | pid, title | query, value, model, execute | 在新页选型、修改、保存、打开独立副本并重读。query 留空将遍历全部图标。model 仅用于指定支持的 SubCkt 型号。 |
| `tina_pick` | pid, title | query, value, probe, execute | 在新页选择指定型号。probe 可只检查列表，value 区分精确名称。 |
| `tina_batch` | pid, title | execute, query | 在新页尝试放置、旋转、镜像、读取及删除。图像变化仅作辅助证据。 |
| `tina_lab` | pid, title | execute | 在新页运行电阻和二极管专项测试。 |
| `tina_toolbar` | pid, title, label | execute, probe | 按英文标签操作工具栏。probe 模式用于检查路径和悬停提示。 |
| `tina_select_category` | pid, title, index, expected | execute | 按从零起算的编号切换分类。expected 为预期的当前分类。 |
| `tina_hover` | pid, window, title, control | offset, limit, execute | 移动指针采样前台提示。 |
| `tina_invoke` | pid, window, title, path | execute | 按精确菜单路径发送命令。需另行检查执行结果。 |
| `tina_click` | pid, window, title, control, label | execute | 使用窗口、控件及标签点击按钮，复选框会切换。 |
| `tina_set_number` | pid, window, title, control, value | before, execute | 向支持的数字框写入并回读，不点击确认。建议传 before 核对原文本。 |
| `tina_open` | pid, title, path | execute | 打开工作目录内已存在的相对路径 TSC 文件。避免同名文档。 |
| `tina_ac` | pid, title | execute | 运行 AC 传输特性分析并导出文本，保留图窗。 |
| `tina_export` | pid, window, title | execute | 将指定的前台 AC 图窗导出为新文本文件。 |
| `tina_tools_close` | pid, window, title, ticket | execute, confirm | 用同一会话的短期票据取消或关闭新窗口。元件栏取消后的放弃编辑提示需另外核实和授权。 |

| `tina_tools_renew` | pid, window, title, ticket | execute | 在原工具窗口仍处于前台且状态通过复核时，限次延长原票据。不会点击、保存或重发操作。 |
| `tina_inside_map` | pid, window, title, ticket | — | 列出已打开窗口的可见控件和菜单，返回可操作状态。 |
| `tina_inside_action` | pid, window, title, ticket, feature | before, value, probe, execute | 预览或执行一项内部操作。 |
| `tina_inside_child` | pid, window, title, ticket, control | feature, execute | 检查子窗口。给出 feature 时可试改并还原字段，省略时可按识别规则取消。 |

## 窗口内部操作

使用同一条 stdio 连接。先执行对应的 `tina_tools_*` 命令，用返回的 `surface` 中的进程号、窗口句柄、完整标题和同一回复的 `ticket`。示例里的窗口号、控件号和票据均为占位值。

```json
{"name":"tina_inside_map","arguments":{"pid":1000,"window":2000,"title":"Find Component","ticket":"REPLACE"}}
```

根据返回的 `features` 选择 `enabled`、`actionable` 为真的项目。每次重开窗口都要重新查询。字段的 `state` 为当前值，选项索引从 0 开始。请留意查询会返回普通字段和选项文字，保护口令不在查询范围内。

```json
{"name":"tina_inside_action","arguments":{"pid":1000,"window":2000,"title":"Find Component","ticket":"REPLACE","feature":"control:3000","value":"LM741"}}
```

上例假设 3000 为搜索按钮。先预览，核对操作后另加 `execute=true`。搜索可能留下型号历史。字段写入需同时提供字符串形式的原值 `before` 和新值 `value`。对支持还原的字段，可改用 `probe=true` 自动试写并复读。此参数只对字段控制还原，其他命令仍按各自操作执行。文件导出测试只允许指定副本和独立目录，会新建一个 TSM 文件。

当动作返回 `child` 时，把它的 `pid`、`window`、`title`、`control` 和原票据交给 `tina_inside_child`。这里的 `control` 指父窗口句柄。先检查 `can_cancel`，再决定是否执行取消。验证提示会单独标记，消除提示不能证明原操作成功。打开文件框只验证该入口，取消文件框不会读入或保存文件。

部分设置窗口还会返回 `features`。选择其中 `auto=true` 的子项，给同一子窗口请求附加 `feature`，预览后执行可以试改并恢复。执行取消时须省略 `feature`。子窗口中的文件路径、查找记录和密码不作为普通设置字段读取。

核对 `verified`、`effect`、`restored`，需要时重新查询。结束时用原窗口的票据调用 `tina_tools_close`。当动作已返回 `closed=true` 时无需再次关闭。票据超时、切换工程或窗口身份变化时停止，不复用旧句柄。

## Tools 菜单的 26 个命令

每个命令绑定一个完整英文路径。请先用 `tina_tools_list` 查询设备上实际菜单的匹配结果。调用时传入原理图编辑器的进程号、窗口句柄和当前完整标题。菜单路径用于核对，命令本身不接受 `path` 参数。

| 工具 | 必填 | 可选及执行时的附加条件 | 完整菜单路径 | 用途 |
| --- | --- | --- | --- | --- |
| `tina_tools_diagram_window` | pid, window, title | execute | `Tools/Diagram Window` | 打开图窗 |
| `tina_tools_equation_editor` | pid, window, title | execute | `Tools/Equation Editor` | 打开方程编辑器 |
| `tina_tools_interpreter` | pid, window, title | execute | `Tools/Interpreter` | 打开解释器，不自动执行代码 |
| `tina_tools_netlist_editor` | pid, window, title | execute | `Tools/Netlist Editor` | 打开网表编辑器，不读取网表正文 |
| `tina_tools_logic_design` | pid, window, title | execute | `Tools/Logic Design...` | 打开逻辑设计 |
| `tina_tools_filter_design` | pid, window, title | execute | `Tools/Filter Design...` | 打开滤波器设计 |
| `tina_tools_flowchart_editor` | pid, window, title | execute | `Tools/Flowchart Editor` | 打开流程图编辑器 |
| `tina_tools_component_explorer` | pid, window, title | execute | `Tools/Component Explorer...` | 打开元件浏览器 |
| `tina_tools_component_bar_editor` | pid, window, title | execute | `Tools/Component Bar Editor...` | 打开元件工具栏编辑器 |
| `tina_tools_find_component` | pid, window, title | execute | `Tools/Find Component...` | 打开元件搜索 |
| `tina_tools_reread_symbol_database` | pid, window, title | execute, confirm | `Tools/Re-read symbol database` | 重新读取符号数据库 |
| `tina_tools_recompile_library` | pid, window, title | execute, confirm | `Tools/Re-compile Library` | 重新编译元件库 |
| `tina_tools_rebuild_library` | pid, window, title | execute, confirm | `Tools/Re-build Library` | 重新构建元件库 |
| `tina_tools_new_macro_wizard` | pid, window, title | execute | `Tools/New Macro Wizard...` | 打开新建宏向导 |
| `tina_tools_edit_macro_properties` | pid, window, title | execute | `Tools/Edit Macro Properties...` | 打开宏属性 |
| `tina_tools_export_macro` | pid, window, title | execute | `Tools/Export Macro...` | 打开宏导出入口 |
| `tina_tools_design_tool` | pid, window, title | execute | `Tools/Design Tool` | 打开设计工具 |
| `tina_tools_pcb_component_wizard` | pid, window, title | execute | `Tools/PCB Component Wizard...` | 打开 PCB 元件向导 |
| `tina_tools_footprint_name_editor` | pid, window, title | execute | `Tools/Footprint Name Editor...` | 打开封装名称编辑器 |
| `tina_tools_renumber_components` | pid, window, title | execute, confirm | `Tools/Renumber Components` | 重新编号元件，可能改变引用关系 |
| `tina_tools_pcb_design` | pid, window, title | execute | `Tools/PCB Design...` | 打开 PCB 设计 |
| `tina_tools_backannotate` | pid, window, title | execute, confirm | `Tools/Backannotate...` | 把 PCB 更改反向标注到原理图 |
| `tina_tools_lock_schematic_editor` | pid, window, title | execute, expected, index | `Tools/Lock Schematic Editor` | 切换原理图编辑器锁定状态 |
| `tina_tools_dock_netlist_editor` | pid, window, title | execute, expected, index | `Tools/Dock Netlist Editor` | 切换网表编辑器停靠状态 |
| `tina_tools_protect_circuit` | pid, window, title | execute, confirm | `Tools/Protect Circuit...` | 打开电路保护入口，不传密码 |
| `tina_tools_unprotect_circuit` | pid, window, title | execute, confirm | `Tools/Unprotect Circuit...` | 打开解除保护入口，不传密码 |

### Tools 操作示例

以下示例使用模拟的进程号、窗口号、标题和票据。请用实际返回值逐步替换。所有写操作均保留为预览。

**查询菜单。** `available` 表示已找到可用且唯一的菜单命令。执行前还要核对 `foreground`，若为假请将对应的原理图编辑器切至前台。`blocked_by` 可说明菜单缺失、匹配不唯一、当前禁用或窗口被其他对话框阻塞等情况。

```json
{"name":"tina_tools_list","arguments":{"pid":1234,"query":"Find Component"}}
```

**打开与检查。** 先检查预览，再把本次打开请求改为 `execute=true`。若返回了新窗口，用新窗口的实际句柄和标题检查结构。已有窗口被激活、停靠到原理图或出现提示时，应先确认现场状态。

```json
{"name":"tina_tools_find_component","arguments":{"pid":1234,"window":11,"title":"test - Schematic Editor","execute":false}}
```

```json
{"name":"tina_tools_inspect","arguments":{"pid":1234,"window":55,"title":"Find Component"}}
```

返回 `posted=true` 仅表明已发送命令。新窗口的句柄、标题和类别见 `surface`。对 `open` 类命令，`verified=true` 表示新窗口与预期特征匹配，后续向导、保存、计算结果仍需另行核验。若 `effect` 为 `notice`、`layout_changed`、`existing_window_focused` 或 `no_confirmed_effect`，应先检查现场状态，避免重复执行。

检查仅限同一 TINA 进程中的可见顶层工具窗口。`controls` 提供控件类型、位置、启用状态及部分按钮标签。`menus` 中疑似文件路径、最近项目和不适合显示的命令会遮蔽。不要把 `[hidden]` 当成真实窗口标题。密码框、授权、保护和通用文件窗口等敏感表单会被拒绝。此检查不读取网表、脚本或编辑框正文。打开命令的 `surface.title` 及其他会话查询仍可能包含文件名，分享前请检查。

**取消或关闭。** 仅当本次命令返回了有效票据，且新窗口尚未改变时使用。用同一 stdio 会话取得的 `ticket` 替换示例值，核对 `close_action` 和 `expires_in`。当前票据有效期为 45 秒，发送下一个 Tools 菜单命令会使旧票据失效。关窗操作只会尝试取消、关闭视图或处理精确匹配的已知提示。若已编辑内容，请先自行处理，避免丢弃修改。执行后核对 `closed` 和 `editor_restored`。遇到确认、保存或校验弹窗时停止并检查，不要自动重试。

**反向标注与重新编号。** 调用 `tina_tools_backannotate` 后，仅依据 Windows 通用文件窗口的类别无法确认其用途。新版会检查前台窗口的归属、打开和取消按钮，以及当前文件类型是否为单一的 `*.BAN`。返回值 `ban_dialog.matched` 表示文件类型核验结果。它不读取文件名，不选文件，也不执行导入。确认文件类型并取消只验证反向标注的入口。

`tina_tools_renumber_components` 可能直接改变当前原理图的位号。请在副本上使用。TINA9 的功能说明要求位号唯一，原有唯一位号可能保持不变。对重号样例，需记录调用前后同一位置的位号和器件参数，检查重号消失、器件参数未变，再次读取核实。单独的 `posted=true` 无法证明编号改变。

**元件栏的二次确认。** 已验证英文版 TINA9 在 `Component Bar Editor` 按 Cancel 后提问“将丢弃所做的修改，是否继续”。此处 Yes 会放弃本次元件栏更改。只有确定无需保留修改才可以执行。程序只识别本次新弹出的 `TMessageForm`、两个英文按钮以及已核实的提示正文像素。会话、所属窗口、按钮、文字区域或显示布局变化都会阻止确认，不会猜测其他弹窗的按钮。

若第一次关闭返回 `followup.action="discard_component_bar_changes"` 和新的 `followup.ticket`，先通过 `tina_windows` 核对 `followup.window` 对应的当前标题，再用新窗口号、新标题及新票据预览 `tina_tools_close`。确需放弃修改时，第二次请求加入 `confirm="discard_component_bar_changes"` 及 `execute=true`。程序会在点击前再次核对文字区域。只有提示框和元件栏编辑器都已关闭且原理图恢复前台，才返回 `verified=true`。不同主题、语言或显示缩放可能无法匹配，此时保留弹窗供人工检查。其他工具的确认框不沿用此规则。

```json
{"name":"tina_tools_close","arguments":{"pid":1234,"window":55,"title":"Find Component","ticket":"EXAMPLE_ONLY","execute":false}}
```

**切换状态。** `toggle` 类命令实际执行时需要整数 `expected` 和 `index`，分别表示当前状态与目标状态。将列表中的 `checked=false` 换算为 0，`true` 换算为 1。状态未知时不要推测。下例仅预览从未停靠到停靠，执行后应重新读取菜单状态。

```json
{"name":"tina_tools_dock_netlist_editor","arguments":{"pid":1234,"window":11,"title":"test - Schematic Editor","expected":0,"index":1,"execute":false}}
```

**确认有影响的操作。** 库维护（`library`）、修改当前文档（`document`）、电路保护（`protection`）共 7 项。预览时可省略 `confirm`。实际执行前应明确获得相应操作的授权，并传入表中完整、大小写一致的英文菜单路径，保留 `Tools/` 和原有三个点。不要用 `tina_invoke` 替代这些受保护的专用命令。库操作可能影响其他工程，重新编号和反向标注可能修改当前原理图。请先确认备份和操作范围。不要将密码、密钥或授权信息作为参数发送。

```json
{"name":"tina_tools_backannotate","arguments":{"pid":1234,"window":11,"title":"test - Schematic Editor","confirm":"Tools/Backannotate...","execute":false}}
```

### 如何确认新 SPICE 型号已经可用

在本机测试的 TINA 9 Industrial 上，写入磁盘索引和刷新当前进程的搜索列表是两个步骤。请把命令派发、索引更新和型号检出分开记录。下面是经过本机验证的一种操作顺序。

1. 先备份原库和现有索引。把同名的 `.LIB` 与 `.TLD` 文件放进个人或共享目录下的 `Spicelib`。设置目录可能与个人目录不同。使用共享目录前确认对其他用户的影响。
2. 对首次加入的库，使用配套 Library Manager 的 `File / Create Tina Library / Compile Library`。等该库的 `.IND` 和目录中的 `SPMACROS.IND` 写入完成后，再重新打开 TINA 9，获取新的会话信息。
3. 对已加载的库，可分别使用 `tina_tools_recompile_library` 增量编译或 `tina_tools_rebuild_library` 重建。用目标型号核对变更的索引。即使出现 `Calculating` 或 `Compiling`，也不能据此判断新型号可以使用。
4. 在 `Tools / Find Component` 搜索完整型号，并在对应元件类别复核。当前进程没有刷新时，先保存自己的工作，退出并重新打开 TINA 9。旧窗口句柄和 PID 不能继续使用。

这两条 MCP 命令负责调用原理图编辑器的菜单。它们不会自行操作另一个程序、关闭用户的工程或重启 TINA 9。型号能查到仅证明库可检索，电气性能仍需另做仿真验证。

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

## 已有电路的操作示例

假设要把已选电阻 R38 从 1 kΩ 改为 2.2 kΩ。以下示例中的进程号、窗口号、控件号、标题和数值均需替换成现场结果。每条控制请求均为预览。核对预览后，将该条的 `execute` 改为 `true` 再执行，取得返回值后才继续下一步。

**1. 另存并切换到副本。** 先保存手头工作，关闭图窗与多余弹窗。执行后核对返回的 `title` 和 `path`。在新副本中只选中一个电阻。程序不会自动按位号搜索整张电路。

```json
{"name":"tina_save_copy","arguments":{"pid":1234,"window":11,"title":"test - Schematic Editor","execute":false}}
```

**2. 打开并读取属性。** 传入原理图窗口和新标题。图标编号来自 `tina_param_profiles`，位号来自实际电路。若身份不符，程序会停止并保留已打开的窗口供检查。

```json
{"name":"tina_property_open","arguments":{"pid":1234,"window":11,"title":"Drawing_copy_example - Schematic Editor","icon":"00-06","ref":"R38","probe":true,"execute":false}}
```

执行后使用返回的属性窗口、标题和控件。已打开属性窗口时可以直接使用下一条只读请求。若参考行尚未激活，先检查有无其他待提交的输入，再用同一组参数调用 `tina_property_focus`，按需另加 `execute`。

```json
{"name":"tina_property_read","arguments":{"pid":1234,"window":22,"title":"R38 - Resistor","icon":"00-06","ref":"R38"}}
```

**3. 暂填数值。** 仅标记为 `numeric` 的 118 条模板允许原位暂填。字段名来自参考表，需人工核对当前行和单位。默认参考布局的属性表行高为 15 像素。若窗口缩放或布局不同，不能仅靠相同行号确定字段。传入原始 `value` 作为 `before`，例如读数是 `1k` 就必须传 `1k`。允许十进制、科学计数法和工程前缀，注意 `m` 与 `M` 有区别。

```json
{"name":"tina_property_stage","arguments":{"pid":1234,"window":22,"title":"R38 - Resistor","icon":"00-06","ref":"R38","field":"Resistance [Ohm]","control":33,"before":"1k","value":"2.2k","execute":false}}
```

**4. 核对后提交。** 检查 `staged=true` 和编辑框回读值。此时 `before` 应传暂填后的当前文本。按 OK 会提交整个属性窗口的所有修改。若存在不希望提交的改动，应先取消并检查。

```json
{"name":"tina_property_apply","arguments":{"pid":1234,"window":22,"title":"R38 - Resistor","icon":"00-06","ref":"R38","field":"Resistance [Ohm]","control":33,"before":"2.2k","execute":false}}
```

**5. 重新读取验证。** 若出现 `warning`、输入校验弹窗或失焦，先检查当前窗口，避免重复确认。回到原理图、重新查询标题和选中状态后，重复步骤 2，并在 `probe=true` 时加上 `"before":"2.2k"`。检查 `matches_expected`，此处允许等值工程计数法。通过后取消只读核对时打开的属性窗口。再用 `tina_save_copy` 保存至新文件。核对文件名，关闭已保存的副本，从另一个原理图窗口用 `tina_open` 加载返回的相对路径，再选中同一位号进行复读。仅凭 `dialog_closed=true` 或 `saved=true` 无法证明重开后读数匹配。

## 分析设置和对话框

先运行 `tina_analysis_list`。旧版 41 个分析入口中，12 个有打开及取消设置窗口的记录（`setup_open_cancel`），6 个只出现提示（`notice_only`），其余 23 个缺少对应记录（`unverified`）。实时结果取决于当前会话。只有 `can_preview=true` 的设置入口可预览。执行前检查 `can_open` 和 `blocked_by`。

```json
{"name":"tina_analysis_open","arguments":{"pid":1234,"window":11,"title":"test - Schematic Editor","path":"Analysis/AC Analysis/AC Transfer Characteristic...","execute":false}}
```

调用成功后返回 `dialog.window`、`dialog.title`、`dialog.controls` 和 `dialog.cancel_control`。核对 `missing_reference_buttons` 及现场控件。专用工具不会按确认或运行仿真。

```json
{"name":"tina_dialog_values","arguments":{"pid":1234,"window":44,"title":"AC settings"}}
```

- 对话框值读取限定在 24 类已知窗口。默认返回 `items`，`skipped` 为检查时跳过的候选控件数。指定 `control` 后返回单个 `item`，列表可通过 `item.items` 分页读取。对控制请求，预览和执行均需确保目标对话框在前台。
- `tina_dialog_select` 用 `expected` 和 `label` 传当前索引和原文本。未选择时使用 `-1` 和空字符串。以 `index` 和 `value` 传精确目标。组合框须收起，避免未提交的输入。单击即关闭的 TPartPicker 请使用 `tina_pick`。
- `tina_dialog_check` 仅接受可识别的二态复选框。单选按钮和三态框仅查看。新旧状态相同会返回 `changed=false`，避免反复切换。
- `tina_set_number` 使用十进制或科学计数法，先检查数值单位。回读后再检查可能联动的其他字段。要放弃设置，可用 `tina_click` 指向已核对的 Cancel 按钮。设置窗口打开时不要重复启动 `tina_ac`。生成图窗后，可用 `tina_export_diagram` 导出并另行核对数据。

## 位号和宏参数专项验证

独立测试页上的 `tina_param_verify` 指定 `value` 或 `model` 时，`query` 只传一个图标编号。35 个尚无直接电气参数映射的入口允许显式测试位号。即使成功也只计为 `label_only`。Ground 的历史测试中重开后位号为空，需要单独复核。

```json
{"name":"tina_param_verify","arguments":{"pid":1234,"title":"test - Schematic Editor","query":"00-00","value":"Label=GND87","execute":false}}
```

其中 28 条 `SubCkt-(Shape)` 模板可尝试指定 `model`，需给出型号列表中的精确名称，并同时提供 `value`。可以验证位号或调整宏参数首项 `C`、`R`、`TOL`。例如只有原首项为 `R=1K` 等相同名称、相同后缀的值时，才可尝试 `R=2K`。程序保留后续参数。型号、外形、原字段或重新读取结果不符时，应查看诊断记录。预览只能确认请求格式，模型可编辑性仍需实际验证。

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

## 桌面任务

先运行 Desktop.cmd，然后使用 `--desktop-client` 启动独立的 stdio 客户端。公开包默认仅启用 inspect、category 和 stop。其他条目是专用测试接口。分析自己的工程副本请用直连工具 tina_ac 和 tina_export_diagram。默认有两个查询工具，加 `--allow-control` 后可提交任务。以下参数直接放入 MCP 的 `arguments` 对象，不传文件路径、窗口句柄或命令。用户在测试桌面运行 `Desktop.cmd` 启动控制器。

| 工具 | 参数 | 判读 |
| --- | --- | --- |
| `tina_desktop_status` | `{}` | 检查 `online`、`state`、心跳和 `actions`。 |
| `tina_desktop_submit` | `action` 及下表指定的参数。可加 `execute` | 默认只预览参数。执行时指定 `execute=true`，返回的 `submitted` 与 `id` 仅表示已入队。 |
| `tina_desktop_result` | `id` 为提交后返回的 32 位小写十六进制字符串。`wait` 可选，0 至 120 秒 | `no_result_yet` 表示尚未收到结果。继续查询原 ID，检查任务的 `verified` 和实际证据。 |

| `action` | 额外参数 | 操作和要求 |
| --- | --- | --- |
| `inspect` | 无 | 查看当前会话和控件状态。 |
| `category` | `index` 为 0 至 13 的整数 | 切换元件分类并读回，编号从 0 开始。完成后保留目标分类。 |
| `tools` | `key` 为下列五项之一 | 在 `resistor.TSC` 的新副本上打开指定窗口，验证动作，关闭后核对原理图。 |
| `resistor` | `ohms` 为 100 至 100000 的整数 | 在 `resistor.TSC` 的新副本上设置 R1，另存、重开并读回。指定原值 2200 时可验证重开读数，`changed=false`。 |
| `ac_a`、`ac_b` | 无 | 公开构建中禁用。专用环境分别使用 `ac_a.TSC`、`ac_b.TSC` 的新副本，执行一次扫频，对同一图窗导出两次。核对 6 组各 601 点、1 至 520 Hz 的数字摘要和重复导出结果。 |
| `stop` | 无 | 请求控制器在当前任务结束后退出。 |

`tools` 只接受以下固定操作。

- `interpreter`、`netlist_editor` 使用空白缓冲区测试全选，并验证清空恢复。随后打开查找和替换窗口，分别取消。
- `filter_design` 打开 Check 结果并返回。`flowchart_editor` 仅验证 Tools/Options，不导出图片。
- `design_tool` 只打开查找与替换窗口再取消。若退出时出现能确认为当前空白测试设计的保存询问，专用二次票据仅允许选 No。其他提示保留现场。

**样本与任务记录**　测试文件位于控制目录的 `inputs` 子目录。`desktop_jobs.py` 中的 `HASHES` 固定了三个输入的 SHA-256，`tools` 复用电阻样本。准备好匹配文件后再启动控制器，以 `tina_desktop_status` 返回的 `actions` 为准。运行后会保留测试文件和结果，TINA 也可能保留最近打开路径。请勿把含测试工程、路径或操作记录的控制目录打包分发。

在安装目录中可以用 PowerShell 检查连接和执行一次只读检查。下面第三条会实际提交任务。

```powershell
.\TINA9-MCP.exe --desktop-status
.\TINA9-MCP.exe --request inspect
$job = .\TINA9-MCP.exe --request inspect --allow-control | ConvertFrom-Json
if ($job.submitted) { .\TINA9-MCP.exe --result $job.id --wait 30 }
```

命令行 `--wait` 取值 0 至 300 秒。待领取请求有效期为 60 秒。控制器领取后若进程中断，原请求会保留供复核，不自动重放。若目标窗口变化或出现未知对话框，请保留日志和窗口，先检查原任务是否已产生实际效果。不要根据客户端等待超时推断操作失败。

**结果复核**　控制器等待目标原理图和前台条件的时间上限为 90 秒。只有首条执行指令发送前的特定连接故障可自动重连，最多尝试三次。若 `sent=true`，表示程序已进入发送阶段，无法据此判断操作是否生效。`verified=true` 表示该固定任务通过校验。结果中的 `output` 指向控制目录下的本轮子目录。电阻与扫频任务的 `evidence` 包含相对文件名，Tools 任务的 `actions` 记录已验证的内部操作。

## 直连模式的中断处理

1. 在发送菜单命令前检查 `tina_compatibility` 的 `editor_ready`、`foreground` 和 `categories`。若 `winerror=5`，当前进程无法读取控件，停止本次控制。能找到原理图窗口不等于可以操作它。
2. 打开工具后，只有 `renewable=true` 的窗口允许复核原票据。使用原工具窗口的 pid、window、title 和 ticket 预览 `tina_tools_renew`，复核后再指定 `execute=true`。窗口需要位于前台且保持最初的控件状态。仅限已识别的空白解释器、空白网表及状态可完整读回的逻辑与滤波器设计窗。初次签发后 180 秒内至多延长两次，每次 45 秒，仍使用同一票据和同一个服务进程。遇到子窗口或现场改变时复核会拒绝，不能用来关闭或重试原操作。
3. `notice` 和 `operation_verified` 区分弹窗处理与原操作结果。只在 R1 副本的 Design Tool 中，若 File/Open 的新会话询问文字区域和按钮均精确匹配，允许选 No 并返回，不启动新会话。取消窗口后若弹出 Save changes，仅在核准的 R1 测试副本、空白设计、未修改的控件和完全匹配的提示框同时满足时，允许以第二张票据和 `confirm=decline_blank_design_save` 单独选择 No。其他工程或未知提示均保留现场。空白流程图自动测试跳过图片导出。两种已知错误的单按钮处理仍要求原始父子窗口、控件和相应命令完全匹配。
4. 在专用 R1 测试副本的空白解释器或网表中，对“全选”使用 `probe=true` 可写入三个空格，执行一次菜单、读回选区并核对恢复为空。若控件无法提供有效端点，在测试空格中用单字符插入与替换的长度差作交叉验证。不提交、不保存、不运行代码。已有文本、已有撤销记录或操作期间焦点变化会中止测试，请保留现场核查。一般工程调用仍仅操作已有选区。

### 非空流程图导图验证

仅在本地专用的 R1 测试副本、原始空白 Flowchart Editor 以及已核对摘要的 TINA 9 自带 dc converter.tfc 样例副本同时存在时，`tina_inside_map` 才会提供 `special:flowchart_picture`。使用原窗口参数、`probe=true` 预览，再加 `execute=true` 执行。这是单次操作，执行即结束该票据。测试仅载入指定样例并尝试在新的独立目录保存 `FlowPicture.bmp` 或 `FlowPicture.jpg`，不会运行或编译程序，也不会覆盖同名文件。只接受预期文件类型和精确匹配的窗口。遇到未识别的提示停止操作。TINA 可能记录样例路径。

只有返回 `effect=picture_readback`、`verified=true`、`editor_restored=true` 且得到字节数、宽高、色深与摘要才表示通过。仅观察到文件对话框不算通过。源码包与 EXE 包不包含 TINA 示例、工作副本或此机器的验收程序。
