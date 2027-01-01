# TINA9 MCP

**v0.2.7-alpha.1 · Windows x64 · 本地 stdio**

让 Codex 等 MCP 客户端连接已打开的 TINA 9，读取原理图窗口和菜单，在独立测试页放置元件、修改代表参数、保存并重开核对，或按现有分析设置执行 AC 扫频并导出文本。

这是第三方预览版。参考环境为英文版 TINA 9 Industrial 9.3.50.47。需要单独安装并能正常使用 TINA 9。项目不附带 TINA、授权文件、器件模型库、用户工程或实测截图。

[下载 Windows 版](https://github.com/balarenci/TINA9-MCP/releases/tag/v0.2.7-alpha.1) · [工具及调用示例](TOOLS.md) · [Codex 配置](codex.example.toml) · [其他客户端](mcp.example.json)

## 用 Windows 版连接 Codex

1. 从发行页下载 `TINA9_MCP_v0.2.7-alpha.1_win64.zip`，解压到可长期使用的目录，例如 `D:\Tools\TINA9-MCP`。无需安装 Python。该预览版 EXE 未签名，可对照发行页的 SHA-256 文件检查下载内容。
2. 运行 `Check.cmd`。显示 PASS 表示程序和内置表已能加载。此检查不连接 TINA。单独双击 EXE 只会等待标准输入，日常由 MCP 客户端启动。
3. 在 Codex 用户配置 `%USERPROFILE%\.codex\config.toml` 合并以下配置。按实际情况修改两条路径，已有同名配置时更新原段。初次使用保留只读模式。

```toml
[mcp_servers.tina9]
command = 'D:\Tools\TINA9-MCP\TINA9-MCP.exe'
args = []
startup_timeout_sec = 30
tool_timeout_sec = 180

[mcp_servers.tina9.env]
TINA9_WORKSPACE = 'D:\TINA9_Test'
```

4. 在同一个 Windows 桌面打开 TINA 9 和已保存的原理图副本。重新启动 MCP 客户端或重新加载服务，尝试以下请求。

> 请用 tina9 列出正在运行的 TINA 会话，查询 00-06 的参考参数，只读检查，不要修改工程。

`tina_sessions` 应返回活动会话的 PID、窗口句柄与标题。`tina_param_profiles` 返回的是参考模板。它不会读取当前原理图上某个电阻的实际阻值。

### 需要控制 TINA 时

把上述 `args = []` 改为 `args = ["--allow-control"]`，重新加载服务。对控制工具省略 `execute` 或传 `false` 只预览。下面的请求会实际创建测试页，适用于已保存的工程副本。

> 查询当前会话，预览 tina_param_verify，编号 00-06，目标值 2.2k。确认是独立测试页后执行，完成后通过 tina_param_results 核对修改前、修改后和重开后的读数。

控制期间保持 TINA 目标窗口在前台，桌面解锁，避免操作鼠标键盘。请勿同时启动多个控制器。测试完成后，独立页可能仍打开。磁盘上的测试工程可能保留删除前的元件。

**风险范围**　只有测试类工具专门创建临时原理图。通用菜单、按钮、工具栏和数值输入可直接作用于当前窗口，包括保存、关闭或删除。请只在可信客户端启用控制模式，先保存工作并使用副本。工作目录约束适用于专用打开和输出功能，无法隔离图形界面的所有操作。

## 已验证的范围

在上述参考环境下，V0.2.7 的 Python 自动化程序对 14 类 234 个图标入口做了 271 次尝试。80 个列表入口各测一个代表型号。每个入口按最后一次记录统计。Windows 打包版另做了离线自检、跨进程协议测试、实机会话及菜单读取、参数测试预览。

| 结果 | 入口数 | 含义 |
| --- | ---: | --- |
| 代表参数通过 | 199 | 修改值有变化，重新打开属性和重开独立文件后均匹配，文件摘要一致 |
| 仅位号通过 | 34 | 其中 23 个属于 SPICE 宏，另有未开放标量字段或需要配套元件的入口 |
| 位号重开失败 | 1 | Ground 位号两次在重开后变为空白 |

覆盖数值、枚举、型号目录、宏参数、继电器线圈、存储器时序与部分复数编辑器。射频只验证顶部复数实部。27 个工具栏功能已建立映射，实际可用性取决于界面状态。尚未覆盖所有器件型号、所有属性、所有版本或已有多元件原理图的任意位号定位。测试值只用于验证持久化。

## 工作目录和异常恢复

- 默认工作目录为 `%USERPROFILE%\TINA9_MCP`。可通过 `TINA9_WORKSPACE` 指定独立可写目录。运行记录可能包含项目名称、路径、器件参数、截图、工程副本及导出数据。不要公开这些内容。
- 只读模式有 12 个工具。控制模式共 25 个。没有网络监听端口。客户端可能把工具返回的数据交给其模型服务，涉及保密工程时请核对客户端配置。
- 英文菜单名称、窗口布局、控件尺寸、缩放比例和当前模式都会影响识别。遇到窗口不匹配、弹窗、失焦、权限错误或未找到控件，先核对当前窗口和用户会话。不要关闭系统保护或绕过权限检查。
- AC 分析使用已保存设置，运行前关闭旧图窗。导出文件位于独立的 `run_*` 目录，结果中会返回路径。导出成功只确认存在可解析的数值行。
- 新建工作目录下名为 `STOP` 的空文件可使批次在当前项后停止。重新运行前移走该文件。批量测试可能持续几十分钟，应使用下面的分组脚本，避免单次工具超时。

## 使用源码

在 Windows 上使用 Python 3.10 或更新版本。服务运行仅依赖标准库。客户端的 command 可改为 python.exe 的绝对路径，args 第一项为 server.py 的绝对路径，所需开关追加在其后。

```powershell
python server.py --self-test
python check_source.py
python server.py
```

第三条命令开始等待 stdio 请求。单独运行检测脚本时无需启动服务。源码中的独立批测脚本会创建测试页并实际操作 TINA，结果写到源码目录下的 `ParamRuns`。第三条仅汇总本地证据。

```powershell
python run_parameters.py --ids 00-06 00-08 00-14
python run_parameters.py
python run_parameters.py --report
```

如需用 MCP 查询这批记录，将 `TINA9_WORKSPACE` 指向对应的 `ParamRuns` 绝对路径。报告按每个入口最新的 result.json 复核，保留历史尝试。原始工程和测试报告不会随源码分发。

## 从源码构建 Windows 版

使用 Windows x64 和 64 位 Python，在独立虚拟环境中运行以下命令。构建程序会验证 EXE 和 stdio 两种模式，并在 `dist` 生成 ZIP 和校验文件。

```powershell
python -m pip install -r requirements-build.txt
python build_release.py
```

本项目与 TINA 软件厂商无隶属关系。使用 TINA 及其模型需遵循相应授权。