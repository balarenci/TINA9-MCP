"""Exact, reversible actions in six TINA9 tool windows.

The caller owns the launch ticket and disposable schematic check. guard() must
revalidate both and raise on a change. Never open a file, submit a dialog,
type into the tool, execute user code, or infer success from WM_COMMAND.
"""
from collections import Counter
import re
import time

import parts
from tools_special import _filename_edit
import tools_inspect as inspect
import winui as ui


_CLASSES = {
    'diagram_window': 'TDFWindow', 'equation_editor': 'TEquEditor',
    'interpreter': 'TI_Class', 'netlist_editor': 'TNetlistEditor',
    'flowchart_editor': 'TFlowChartMainForm', 'design_tool': 'TfrmDesignTool',
}
_EDIT = ('Edit/Select All', 'Edit/Find...', 'Edit/Replace...')
_FILE_PAIR = ('File/Open...', 'File/Save As...')
_FLOW_FILES = ('File/Save Flowchart As...', 'File/Save Flowchart Picture As...')
_MEDIA = ('File/Export/Bitmap ...', 'File/Export/JPEG...')
_GRAPH_FILES = ('File/Import...', 'File/Export/Windows Metafile...', 'File/Export/As Text...',
                'File/Export/WAV...') + _MEDIA
_EQUATION_FILES = ('File/Export/Windows Metafile ...', 'File/Export/MathCad ...') + _MEDIA
_FILE_DIALOGS = set(_FILE_PAIR + _FLOW_FILES + _GRAPH_FILES + _EQUATION_FILES)
_OPEN = {'File/Open...', 'File/Import...'}
_SETUP = {'Analysis/Options...': 'TAnalysisOptionDlg',
          'Analysis/Set Parameters...': 'TAnalParametersDlg'}
_AUTO = {
    'diagram_window': ('Edit/Select all curves', 'View/Normal zoom', 'View/Show/Hide curves ...') + _FILE_PAIR + ('File/Import...',),
    'equation_editor': ('Settings',) + _FILE_PAIR,
    'interpreter': _EDIT + _FILE_PAIR,
    'netlist_editor': _EDIT + _FILE_PAIR + tuple(_SETUP),
    'flowchart_editor': ('Edit/Select All', 'Tools/Redraw', 'Tools/Options', _FLOW_FILES[0]),
    'design_tool': _EDIT + _FILE_PAIR,
}


def auto_paths(key):
    """Candidates in test order. Require a fresh actionable row before each step."""
    return _AUTO.get(key, ())


# Per-tool lists, never a global match on a leaf label. Dialog paths permit
# opening the named form only, including when a form contains editing controls.
_ALLOWED = {key: set(paths) for key, paths in _AUTO.items()}
# Import/export on a blank page may display a notice instead of a file picker.
# Permit explicit chooser tests, but keep them out of the unattended sequence.
_ALLOWED['diagram_window'].update(_GRAPH_FILES)
_ALLOWED['equation_editor'].update(_EQUATION_FILES)
_ALLOWED['flowchart_editor'].update(_FLOW_FILES)
_ALLOWED['diagram_window'].update((
    'Process/Statistics...', 'Process/Fourier Series...', 'Process/Fourier Spectrum...',
    'Process/Averages ...', 'Process/0dB Cross-over Frequency ...', 'Process/Gain Margin ...',
    'Process/Phase Margin ...',
))
_ALLOWED['design_tool'].add('Settings/Options')
for _key in ('interpreter', 'design_tool'):
    _ALLOWED[_key].add('Settings/View symbol table')

_DIALOG = {
    'Edit/Find...': r'find(?: text| string)?|search|查找',
    'Edit/Replace...': r'replace(?: text| string)?|替换',
    'View/Show/Hide curves ...': r'(?:show\s*/\s*hide|select|hide|show) curves',
    'Settings': r'(?:equation (?:editor )?)?(?:settings|options|preferences)',
    'Tools/Options': r'(?:flowchart (?:editor )?)?(?:options|settings)',
    'Settings/Options': r'(?:design tool )?(?:options|settings)',
    'Settings/View symbol table': r'(?:view )?symbol table',
}
for _path in _ALLOWED['diagram_window']:
    if _path.startswith('Process/'):
        _DIALOG[_path] = re.escape(_path.split('/', 1)[1].rstrip(' .'))

# Only publish known static labels, even if an extensionless recent filename
# evades a regular expression. Never expose unknown text or shortcuts.
_BLOCKED = {
    'file_or_output': ('File/Clear all', 'File/Open...', 'File/Save', 'File/Save As...',
                       'File/Import...', 'File/Export/Windows Metafile...', 'File/Export/Bitmap ...',
                       'File/Export/JPEG...', 'File/Export/As Text...', 'File/Export/WAV...',
                       'File/Export/Windows Metafile ...', 'File/Export/MathCad ...',
                       'File/Print preview', 'File/Print...', 'File/Print Setup...', 'File/Printer Setup...',
                       'File/New', 'File/Close Interpreter', 'File/Close Netlist Editor',
                       'File/New Flowchart', 'File/Open Flowchart', 'File/Save Flowchart',
                       'File/Save Flowchart As...', 'File/Save Flowchart Picture As...', 'File/Exit'),
    'clipboard': ('Edit/Cut', 'Edit/Copy', 'Edit/Paste'),
    'document_change': ('Edit/Delete', 'Edit/Add new X axis', 'Edit/Add new Y axis',
                        'View/Set page name ...', 'View/Delete page'),
    'no_safe_undo_pair': ('Edit/Undo', 'Edit/Redo'),
    'settings_or_mode': ('Edit/Keep results', 'Settings/Numerical Format & Precisions',
                         'Settings/Drawing Preferences', 'View/Zoom', 'View/Display axes',
                         'View/Separate curves', 'View/Separate outputs', 'View/Collect curves',
                         'View/Vector label style/Amplitude', 'View/Vector label style/Real+j*Imag',
                         'View/Vector label style/Amplitude, Phase', 'View/Set grid color...',
                         'View/Curve drawing acceleration', 'View/Keep results', 'Tools/Set Device...'),
    'prior_search': ('Edit/Search Again',),
    'execution': ('Edit/Post-processor...', 'Run/Run', 'Run/Run F9'),
    'external_help': ('Help/Diagram Window', 'Help/Equation Editor', 'Help/Interpreter',
                      'Help/Netlist Editor', 'Help/MCU Debugger', 'Help/FlowChart'),
}
_REASONS = {path: reason for reason, paths in _BLOCKED.items() for path in paths}
for _leaf in (
    'ERC', 'Compile', 'Set Parameters...', 'DC Analysis/Calculate nodal voltages',
    'DC Analysis/DC Transfer Characteristic...', 'DC Analysis/Temperature Analysis...',
    'AC Analysis/Calculate nodal voltages', 'AC Analysis/AC Transfer Characteristic...',
    'Transient...', 'Fourier Analysis/Fourier Series...', 'Fourier Analysis/Fourier Spectrum...',
    'Digital Transient...', 'Symbolic/DC Result', 'Symbolic/Semi-symbolic DC Result',
    'Symbolic/AC Result', 'Symbolic/Semi-symbolic AC Result', 'Symbolic/AC transfer',
    'Symbolic/Semi-symbolic AC transfer', 'Symbolic/Poles and Zeros',
    'Symbolic/Semi-symbolic transient', 'Noise Analysis...', 'Options...', 'Show Warnings',
):
    _REASONS['Analysis/' + _leaf] = 'analysis_or_settings'


def _identity(key, h):
    ui.require(key in _CLASSES, 'Unsupported Tools window')
    pid, cls, title = inspect._identity(h)
    ui.require(cls == _CLASSES[key], 'Wrong Tools window')
    menu = ui.u.GetMenu(h)
    ui.require(menu, 'Missing Tools menu')
    return pid, cls, title, menu


def _snapshot(key, h):
    initial = _identity(key, h)
    children = inspect._safe_children(h)
    items = list(ui.actions(h))
    ids = Counter(item[1] for item in items)
    names = Counter(item[0] for item in items)
    ready = bool(ui.u.IsWindowEnabled(h) and not ui.u.IsIconic(h))
    foreground = ui.u.GetForegroundWindow() == h
    rows = []
    for path, ident, _, active, permitted in items:
        safe = path in _ALLOWED[key]
        known = safe or path in _REASONS
        hidden = not known or not permitted or inspect._SENSITIVE.search(path)
        valid = type(ident) is int and 0 < ident < 65536 and ids[ident] == 1
        flags = ui.u.GetMenuState(initial[3], ident, 0) if valid and not hidden else -1
        enabled = bool(ready and active and flags not in (-1, 0xffffffff) and not flags & 3)
        reason = ('hidden_or_unknown' if hidden else
                  _REASONS[path] if not safe else
                  'ambiguous_path' if names[path] != 1 else
                  'ambiguous_or_invalid_id' if not valid else
                  'unknown_state' if flags in (-1, 0xffffffff) else
                  'checked_setting' if flags & 8 else
                  'window_blocked' if not ready else
                  'disabled' if not enabled else
                  'not_foreground' if not foreground else
                  'modified_or_unknown_document' if path in _OPEN and
                  not _clean_for_picker(key, h, initial[2], children) else '')
        rows.append(dict(path='[hidden]' if hidden else path, id=None if hidden else ident,
                         enabled=enabled, actionable=not reason, reason=reason))
    ui.require(initial == _identity(key, h) and children == inspect._safe_children(h),
               'Tool changed while reading menu')
    return (initial, children), rows


def list_actions(key, h):
    """List real menu leaves. An enabled Win32 command can still be prohibited."""
    return _snapshot(key, h)[1]


def _action(rows, path):
    found = [r for r in rows if r['path'] == path]
    ui.require(len(found) == 1 and found[0]['actionable'], 'Action unavailable or unsafe')
    return found[0]


def _tops():
    return {w for w in ui.top() if ui.caption(w, 1) not in
            ('TApplication', 'THintWindow', 'TBorderWindow', 'TPUtilWindow', 'tooltips_class32','TRedirectorWindow')}


def _selection(h, children):
    # Read lengths and offsets only. Do not request text or expose lengths.
    editors = [k for k, cls in children.items() if cls in ('TMemo', 'TEdit')]
    if len(editors) != 1:
        return None
    k = editors[0]
    ui.require(ui.pid(k) == ui.process and ui.u.IsChild(h, k) and ui.visible(k)
               and not ui.u.GetWindowLongW(k, -16) & 0x20, 'Editor changed')
    size = parts.send(k, 14)  # WM_GETTEXTLENGTH
    if not 0 < size < 65535:
        return None
    bounds = parts.send(k, 176)  # EM_GETSEL, packed offsets for short buffers
    return (k, size, bounds & 65535, (bounds >> 16) & 65535) if bounds != -1 else None


def _clean_for_picker(key, h, title, children):
    if '*' in title or re.search(r'\b(?:modified|unsaved)\b|未保存|已修改', title, re.I):
        return False
    if key not in ('interpreter', 'netlist_editor'):
        return True
    edits = [k for k, cls in children.items() if cls == 'TMemo']
    if len(edits) != 1:
        return False
    k = edits[0]
    try:
        return bool(ui.pid(k) == ui.process and ui.u.IsChild(h, k) and
                    not ui.u.GetWindowLongW(k, -16) & 0x20 and parts.send(k, 0xb8) == 0)
    except (RuntimeError, OSError):
        return False


def _file_controls(parent, w, path):
    """Identify a native file chooser by roles. Do not read paths or file lists."""
    u = ui.u
    if (path is not None and path not in _FILE_DIALOGS) or not (
            parent != w and w in ui.top() and parent in ui.top()
            and ui.pid(w) == ui.pid(parent) == ui.process and ui.process > 0
            and ui.caption(parent, 1) in _CLASSES.values() and ui.caption(w, 1) == '#32770'
            and not u.IsWindowEnabled(parent) and u.IsWindowEnabled(w)
            and not u.IsIconic(w) and u.GetForegroundWindow() == w):
        return None
    owner = u.GetWindow(w, 4)
    if owner != parent and not (owner and owner == u.GetWindow(parent, 4)
                                and ui.pid(owner) == ui.process and ui.caption(owner, 1) == 'TApplication'):
        return None
    title = ui.caption(w).strip()
    default_save=(ui.caption(parent,1)=='TNetlistEditor' and title.casefold()=='save noname.cir as'
                  and ui.caption(parent).strip().casefold()=='<noname.cir> - netlist editor')
    if ui.caption(parent,1)=='TI_Class' and re.fullmatch(r'Save noname[.][a-z0-9]{1,5} As',title,re.I):
        default_save=ui.caption(parent).strip().casefold().startswith('<'+title[5:-3].casefold()+'> - interpreter')
    if not title or inspect._SENSITIVE.search(title) or (inspect._PRIVATE.search(title) and not default_save):
        return None
    if path and not any(ui.caption(parent, 1) == cls and path in _ALLOWED[key]
                        for key, cls in _CLASSES.items()):
        return None
    buttons, fields, filters = {}, [], []
    for k, cls in inspect._safe_children(w).items():
        if cls == 'Button':
            ident = u.GetDlgCtrlID(k)
            if ident not in (1, 2):
                continue
            style = u.GetWindowLongW(k, -16) & 15
            if (ident in buttons or u.GetParent(k) != w
                    or style not in ((0, 1) if ident == 2 else (0, 1, 12, 13))):
                return None
            buttons[ident] = (k, ui.clean(ui.caption(k)).casefold())
        elif cls == 'TApBitBtn':
            # TINA wraps the primary Open button in a VCL panel for netlists.
            # This identifies the dialog only. The only returned action is native IDCANCEL.
            p = u.GetParent(k)
            if (1 in buttons or not p or ui.pid(p)!=ui.process or ui.caption(p,1)!='TForm'
                    or u.GetParent(p)!=w or u.GetWindowLongW(k,-16)&15!=11):
                return None
            buttons[1] = (k, ui.clean(ui.caption(k)).casefold())
        elif cls == 'Edit' and _filename_edit(w, k):
            fields.append(k)
        elif cls == 'ComboBox':
            p = u.GetParent(k)
            ident = u.GetDlgCtrlID(k)
            if ident == 1136 or (p and ident in (-1, 0, 1) and ui.pid(p) == ui.process
                                 and ui.caption(p, 1) == 'ComboBoxEx32' and u.GetDlgCtrlID(p) == 1136):
                filters.append(k)
    if (set(buttons) != {1, 2} or len(fields) != 1 or len(filters) != 1 or
            buttons[2][1] not in ('cancel', '取消') or not ui.enabled(buttons[2][0], w)):
        return None
    opened = buttons[1][1] in ('open', '打开', '開啟', 'import', '导入')
    saving = buttons[1][1] in ('save', 'save as', '保存', '儲存', '另存为', 'export', '导出')
    if not (opened or saving) or (path is not None and opened != (path in _OPEN)):
        return None
    if ((opened and re.match(r'^(?:save|export)\b|^(?:保存|另存|导出)', title, re.I))
            or (saving and re.match(r'^(?:open|import)\b|^(?:打开|导入)', title, re.I))):
        return None
    return buttons[2][0], buttons[1], owner, fields[0], filters[0], title


def file_cancel(parent, w, path=None):
    """Return only a stable IDCANCEL handle. The ticket owner handles cancellation."""
    try:
        first = _file_controls(parent, w, path)
        if first and first == _file_controls(parent, w, path):
            return first[0]
    except (RuntimeError, OSError):
        pass
    return None


def _find_owner(parent,w):
    u=ui.u
    owner=u.GetWindow(w,4)
    if owner==parent:return True
    if not owner or owner not in ui.top() or ui.pid(owner)!=ui.process:return False
    if ui.caption(owner,1)=='TRedirectorWindow':
        if ui.caption(owner) or ui.children(owner):return False
        border=u.GetWindow(owner,4)
        if border==parent:return True
        # Find/Replace can be owned by a hidden screen form in the same Delphi application.
        if not (border and ui.pid(border)==ui.process and ui.caption(border,1) in ('TBorderWindow','TScreen_form1','TAddCurveDlg')
                and not ui.visible(border) and (ui.caption(border,1)!='TAddCurveDlg' or not ui.children(border))):return False
        owner=u.GetWindow(border,4)
    return bool(owner and owner==u.GetWindow(parent,4)==u.GetWindow(ui.editor,4)
                and ui.pid(owner)==ui.process and ui.caption(owner,1)=='TApplication')

def _find_controls(parent, w, path):
    """Match a modeless Windows Find/Replace box without reading either field."""
    u = ui.u
    if not (w != parent and w in ui.top() and parent in ui.top()
            and ui.pid(w) == ui.pid(parent) == ui.process and ui.process > 0
            and ui.caption(parent, 1) in ('TI_Class', 'TNetlistEditor', 'TfrmDesignTool')
            and ui.caption(w, 1) == '#32770'
            and u.GetForegroundWindow() == w and not u.IsIconic(w) and u.IsWindowEnabled(w)):
        return None
    if not _find_owner(parent,w):
        return None
    title = ui.caption(w).strip()
    names = [p for p in ('Edit/Find...', 'Edit/Replace...') if re.fullmatch(_DIALOG[p], title, re.I)]
    if len(names) != 1 or (path is not None and names != [path]):
        return None
    expected = [1152] if names[0] == 'Edit/Find...' else [1152, 1153]
    fields, cancels, nexts = [], [], []
    for k, cls in inspect._safe_children(w).items():
        if cls == 'Edit':
            if u.GetParent(k) != w:
                return None
            fields.append((u.GetDlgCtrlID(k), k))
        elif cls == 'Button' and u.GetDlgCtrlID(k) in (1, 2):
            if u.GetParent(k) != w or u.GetWindowLongW(k, -16) & 15 not in (0, 1):
                return None
            if u.GetDlgCtrlID(k) == 2:
                if ui.clean(ui.caption(k)).casefold() not in ('cancel', '取消', 'close', '关闭'):
                    return None
                cancels.append(k)
            else:
                nexts.append(k)
    if (sorted(ident for ident, _ in fields) == expected and len(nexts) == len(cancels) == 1
            and ui.enabled(cancels[0], w)):
        return cancels[0], nexts[0], tuple(fields), title
    return None


def find_cancel(parent, w, path=None):
    try:
        first = _find_controls(parent, w, path)
        if first and first == _find_controls(parent, w, path):
            return first[0]
    except (RuntimeError, OSError):
        pass
    return None


def _expected_dialog(h, other, path):
    if path in _FILE_DIALOGS:
        return file_cancel(h, other, path) is not None
    if path in ('Edit/Find...', 'Edit/Replace...') and ui.caption(other, 1) == '#32770':
        return find_cancel(h, other, path) is not None
    if ((path not in _DIALOG and path not in _SETUP)
            or ui.pid(other) != ui.process or not ui.visible(other)
            or ui.u.GetForegroundWindow() != other or not ui.u.IsWindowEnabled(other)):
        return False
    owner = ui.u.GetWindow(other, 4)
    if not (owner == h or (owner and not ui.u.IsWindowEnabled(h)
                           and owner == ui.u.GetWindow(h, 4) and ui.pid(owner) == ui.process
                           and ui.caption(owner, 1) == 'TApplication')):
        return False
    cls = ui.caption(other, 1)
    if cls == 'TdlgFlowChartOptions' or (path == 'Tools/Options' and ui.caption(other) == 'Options Dialog'):
        # This TINA 9 form uses a shared application owner. Its only verified return is Cancel.
        if not (path == 'Tools/Options' and cls == 'TdlgFlowChartOptions'
                and ui.caption(other) == 'Options Dialog' and ui.caption(h, 1) == 'TFlowChartMainForm'
                and ui.pid(h) == ui.process and ui.visible(h) and not ui.u.IsWindowEnabled(h)
                and owner and owner != h and owner == ui.u.GetWindow(h, 4)
                and ui.pid(owner) == ui.process and ui.caption(owner, 1) == 'TApplication'):
            return False
        children = inspect._safe_children(other)
        if len(children) != 3 or set(children.values()) != {'TBitBtn'}:
            return False
        buttons = {ui.caption(k): k for k in children}
        return set(buttons) == {'&Help', 'Cancel', 'OK'} and bool(ui.enabled(buttons['Cancel'], other))
    if path in _SETUP:
        if (cls != _SETUP[path] or ui.u.IsWindowEnabled(h)
                or inspect._SENSITIVE.search(ui.caption(other))):
            return False
        labels = [ui.clean(ui.caption(k)).casefold() for k, c in inspect._safe_children(other).items()
                  if c == 'TBitBtn' and ui.enabled(k, other)]
        return labels.count('cancel') == 1 and labels.count('ok') == 1
    if (cls in ('TMessageForm', 'TMessageDlg', 'TErrorDlg') or inspect._SENSITIVE.search(cls)
            or not re.fullmatch(_DIALOG[path], ui.caption(other).strip().rstrip('.'), re.I)):
        return False
    types = inspect._safe_children(other).values()
    return bool(types and (cls != '#32770' or any('edit' in t.lower() for t in types)))


def _observe(key, h, path, stamp, before, selection, result):
    dialog = path in _DIALOG or path in _FILE_DIALOGS or path in _SETUP
    pending = None
    for _ in range(40 if dialog else 8):
        time.sleep(.08)
        now = _tops()
        new = sorted(now - before)
        result['opened'] = new
        if h not in now or stamp[0] != _identity(key, h):
            result['effect'] = 'target_changed'
            return
        if new:
            result['effect'] = 'unclassified_window'
            if pending is not None and pending != new:
                return
            if len(new) == 1 and _expected_dialog(h, new[0], path):
                time.sleep(.08)
                if (_tops() == now and _identity(key, h) == stamp[0]
                        and _expected_dialog(h, new[0], path)):
                    result.update(status='verified', verified=True, effect='dialog_opened')
            elif (len(new) == 1 and path in _FILE_DIALOGS and ui.caption(new[0], 1) == '#32770'
                  and ui.u.GetForegroundWindow() == new[0]):
                # Common dialogs may be visible before their standard children.
                pending = new
                continue
            return
        if dialog and ui.u.GetForegroundWindow() != h and ui.pid(ui.u.GetForegroundWindow())==ui.process:
            # The operating system can switch focus before the new dialog becomes enumerable.
            continue
        if ui.u.GetForegroundWindow() != h:
            result['effect'] = 'focus_changed'
            return
        if selection and stamp[1] == inspect._safe_children(h):
            after = _selection(h, stamp[1])
            if after and after[:2] == selection[:2] and after[2:] == (0, after[1]):
                if after != selection:
                    result.update(status='verified', verified=True, effect='all_selected')
                else:
                    result['effect'] = 'already_selected'
                return


def invoke(key, h, path, guard):
    """Send a single named command. Never close an observed window or retry a post."""
    ui.require(key in _ALLOWED and type(path) is str and path in _ALLOWED[key],
               'Unapproved Tools action')
    ui.require(callable(guard) and guard() is not False, 'Tool guard refused')
    stamp, rows = _snapshot(key, h)
    action = _action(rows, path)
    before = _tops()
    selection = _selection(h, stamp[1]) if path == 'Edit/Select All' else None
    ui.require(guard() is not False, 'Tool guard refused')
    current, latest = _snapshot(key, h)
    ui.require(current == stamp and _action(latest, path) == action and _tops() == before
               and ui.u.GetForegroundWindow() == h and ui.pid(h) == stamp[0][0],
               'Target or command changed before dispatch')
    ui.post(h, 273, action['id'])
    result = dict(path=path, id=action['id'], status='unverified', posted=True,
                  effect='no_confirmed_effect', verified=False, opened=[])
    try:
        _observe(key, h, path, stamp, before, selection, result)
    except (OSError, RuntimeError) as exc:
        result.update(effect='observation_interrupted', error=type(exc).__name__)
    return result
