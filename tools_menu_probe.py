"""Read-only evidence for the 95 visible, non-executable menu entries in ToolsRun_6siuxh97.

These are *state* checks, not action tests. No command is dispatched. The two
optional editor queries return only booleans, never text, length, or offsets.
This module does not depend on the presence of any saved user snapshots.
"""
from collections import Counter


_CLIP = ('Edit/Cut', 'Edit/Copy', 'Edit/Paste')
_TEXT = _CLIP + ('Edit/Undo', 'Edit/Delete', 'Edit/Search Again')
_ANALYSIS = tuple('Analysis/' + name for name in (
    'ERC', 'Compile', 'DC Analysis/Calculate nodal voltages',
    'DC Analysis/DC Transfer Characteristic...', 'DC Analysis/Temperature Analysis...',
    'AC Analysis/Calculate nodal voltages', 'AC Analysis/AC Transfer Characteristic...',
    'Transient...', 'Fourier Analysis/Fourier Series...', 'Fourier Analysis/Fourier Spectrum...',
    'Digital Transient...', 'Symbolic/DC Result', 'Symbolic/Semi-symbolic DC Result',
    'Symbolic/AC Result', 'Symbolic/Semi-symbolic AC Result', 'Symbolic/AC transfer',
    'Symbolic/Semi-symbolic AC transfer', 'Symbolic/Poles and Zeros',
    'Symbolic/Semi-symbolic transient', 'Noise Analysis...',
))
_FORMAT = 'Settings/Numerical Format & Precisions'
_PATHS = {
    'diagram_window': _CLIP + (
        'File/Clear all', 'File/Save', 'File/Print preview', 'File/Print...', 'File/Print Setup...',
        'Edit/Post-processor...', 'Edit/Add new X axis', 'Edit/Add new Y axis', 'View/Zoom',
        'View/Display axes', 'View/Separate curves', 'View/Separate outputs', 'View/Collect curves',
        'View/Vector label style/Amplitude', 'View/Vector label style/Real+j*Imag',
        'View/Vector label style/Amplitude, Phase', 'View/Set grid color...', 'View/Set page name ...',
        'View/Delete page', 'View/Curve drawing acceleration', 'View/Keep results', 'Help/Diagram Window'),
    'equation_editor': _CLIP + ('File/New', 'File/Save', 'Edit/Keep results', 'Help/Equation Editor'),
    'interpreter': _TEXT + ('File/New', 'File/Save', 'File/Close Interpreter', 'Run/Run', _FORMAT,
                            'Settings/Drawing Preferences', 'Help/Interpreter'),
    'netlist_editor': _TEXT + _ANALYSIS + (
        'File/New', 'File/Save', 'File/Print...', 'File/Printer Setup...', 'File/Close Netlist Editor',
        'Analysis/Show Warnings', 'Help/Netlist Editor'),
    'flowchart_editor': ('File/New Flowchart', 'File/Open Flowchart', 'File/Save Flowchart',
                         'File/Exit', 'Edit/Copy', 'Tools/Set Device...', 'Help/MCU Debugger', 'Help/FlowChart'),
    'design_tool': _TEXT + ('File/New', _FORMAT, 'Run/Run F9'),
}


def _details(path):
    """Known labels only. Dependencies are test prerequisites, not observed model content."""
    if path == 'File/Open Flowchart':
        return 'file_open', '打开流程图可能替换当前页面。', '一次性空白流程图和已确认的文件选择框'
    if path in ('File/Save', 'File/Save Flowchart'):
        return 'file_write', '保存可能直接覆盖当前文件。', '独立副本、唯一输出路径和写入授权'
    if path.startswith(('File/Print', 'File/Printer')):
        return 'printing', '预览或打印设置也可能调用系统打印服务。', '隔离的打印环境和可取消的测试流程'
    if path.startswith(('File/Close', 'File/Exit')):
        return 'close', '直接退出可能丢弃编辑内容。', '原窗口的关闭凭据及未修改状态'
    if path.startswith('File/'):
        return 'replace', '新建或清空会替换现有内容。', '能核实无未保存内容的空白测试页'
    if path == 'Edit/Paste':
        return 'clipboard', '粘贴会读取系统剪贴板并改动文档。', '隔离的剪贴板和可丢弃的测试文档'
    if path in ('Edit/Copy', 'Edit/Cut'):
        reason = '剪切会改动文档并覆盖剪贴板。' if path == 'Edit/Cut' else '复制会覆盖系统剪贴板。'
        return 'clipboard', reason, '已选中的测试内容和隔离的剪贴板'
    if path == 'Edit/Delete':
        return 'delete', '删除会改动当前内容。', '副本内的可删除选区和可验证的恢复路径'
    if path == 'Edit/Undo':
        return 'undo', '撤销可能影响先前编辑，旧菜单未提供配对的重做命令。', '独立的编辑历史和可验证的恢复路径'
    if path == 'Edit/Search Again':
        return 'history', '再次搜索会沿用先前的查询条件。', '本轮测试自己设定的查询和文本'
    if path.startswith('Edit/Add new'):
        return 'axis', '新增坐标轴会改动图表。', '带可用曲线和目标坐标轴的图表副本'
    if path in ('View/Set page name ...', 'View/Delete page'):
        return 'page', '更名或删除会更改图页。', '明确可丢弃的目标图页'
    if path in ('View/Separate curves', 'View/Separate outputs', 'View/Collect curves'):
        need = '已分开的曲线' if path == 'View/Collect curves' else '可拆分的多条曲线或多路输出'
        return 'layout', '图表布局更改后可能无法精确还原。', need + '和原布局记录'
    if path == 'View/Zoom':
        return 'zoom', '缩放可能进入交互选区模式。', '有曲线的图表及原视图范围'
    if path == 'Tools/Set Device...':
        return 'device', '设置设备可能更改目标器件。', '隔离的测试工程和可回读的原设备配置'
    if path.startswith('Help/'):
        return 'external', '帮助命令可能启动外部程序或联网。', '可隔离的本地帮助环境'
    if path.startswith('Run/') or path == 'Edit/Post-processor...':
        return 'execution', '可能处理或运行当前脚本和表达式。', '经过核对的测试输入及独立执行授权'
    if path in _ANALYSIS:
        if path in ('Analysis/Compile', 'Analysis/ERC'):
            return 'compile', '编译或检查会处理当前网表及其引用。', '已核实所有外部引用的独立网表'
        return 'analysis', '从网表进入分析可能直接编译或求解。', '已核实的网表、分析输入和运行授权'
    return 'preference', '此项可能改变程序偏好或结果保留方式。', '隔离配置和可验证的还原方式'


def classify(key, path, enabled=None):
    """Return hints only for known, blocked entries. Never echo an unknown label."""
    if path not in _PATHS.get(key, ()):
        return None
    category, why, need = _details(path)
    hint = ('菜单已启用，仍仅核对状态。' if enabled is True else
            '菜单已禁用，先核对测试条件，再重新读取。' if enabled is False else
            '无法确认菜单状态，请重新识别窗口和命令。')
    return dict(category=category, reason_zh=why, dependency_zh=need, readiness_zh=hint,
                operation_verified=False, read_verified=False)


def _editor_status(ui, send, h, key, children):
    if key not in ('interpreter', 'netlist_editor'):
        return {}
    memo = [k for k, cls in children.items() if cls == 'TMemo']
    if len(memo) != 1:
        return {}
    k = memo[0]
    def query(msg):
        ui.require(ui.pid(k) == ui.process and ui.visible(k) and ui.u.IsChild(h, k)
                   and ui.caption(k, 1) == 'TMemo' and not ui.u.GetWindowLongW(k, -16) & 32,
                   'Text editor identity changed')
        return send(k, msg)
    try:
        selection = query(0xb0)  # EM_GETSEL with null pointers
        undo = query(0xc6)  # EM_CANUNDO, not EM_UNDO
    except OSError:
        return {}
    facts = {}
    if 0 <= selection < 0xffffffff and (selection & 65535) <= (selection >> 16):
        facts['selection_present'] = (selection & 65535) != (selection >> 16)
    if undo in (0, 1):
        facts['undo_available'] = bool(undo)
    return facts


def _sample(key, h, menus, send):
    ui = menus.ui
    identity = menus._identity(key, h)
    children = menus.inspect._safe_children(h)
    ui.require(ui.u.GetForegroundWindow() == h and ui.u.IsWindowEnabled(h) and not ui.u.IsIconic(h),
               'Inactive tool window')
    rows = list(ui.actions(h))
    ids = Counter(x[1] for x in rows)
    names = Counter(x[0] for x in rows)
    states = {}
    for path, ident, _, active, permitted in rows:
        if (path not in _PATHS[key] or path in menus._ALLOWED[key] or not permitted
                or names[path] != 1 or type(ident) is not int or not 0 < ident < 65536
                or ids[ident] != 1):
            continue
        flags = ui.u.GetMenuState(identity[3], ident, 0)
        if flags not in (-1, 0xffffffff) and bool(active) == (not bool(flags & 3)):
            states[path] = (ident, bool(active), bool(flags & 8))
    editor = _editor_status(ui, send, h, key, children)
    ui.require(identity == menus._identity(key, h) and children == menus.inspect._safe_children(h),
               'Tool window changed during state check')
    return (identity, children), states, editor


def inspect_menu(key, h, guard):
    """Double-read a ticketed window. Return only stable, uniquely identified entries.

    No readiness result gives permission to dispatch a blocked command. The caller
    can use classify() when a known item has no stable readback.
    """
    if key not in _PATHS:
        return {}
    import tools_submenu as menus
    from parts import send

    def check():
        if not callable(guard) or guard() is False:
            raise RuntimeError('Tool ticket refused')
    check()
    initial, first, facts = _sample(key, h, menus, send)
    check()
    current, final, latest = _sample(key, h, menus, send)
    check()
    if current != initial:
        raise RuntimeError('Tool window changed between state checks')
    results = {}
    for path, state in first.items():
        if state != final.get(path):
            continue
        ident, enabled, checked = state
        row = classify(key, path, enabled)
        row.update(id=ident, enabled=enabled, checked=checked, read_verified=True,
                   effect='menu_state_read')
        field = ('undo_available' if path == 'Edit/Undo' else
                 'selection_present' if path in ('Edit/Cut', 'Edit/Copy', 'Edit/Delete') else None)
        if field and field in facts and facts[field] == latest.get(field):
            row.update({field: facts[field]}, editor_matches_enabled=facts[field] == enabled)
        results[path] = row
    return results
