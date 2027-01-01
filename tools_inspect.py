"""Read structural metadata from a visible TINA tool window.

No execution, keyboard input, edit-buffer reads, list queries or file access.
The Netlist menu alone does not identify a safe read-only text control.
"""
import re

import winui as ui


_DENY_CLASSES = {
    'tapplication', 'tschematiceditor', 'tmessageform', 'thintwindow',
    'tform', 'topendialog', 'tsavedialog', 'tprintdialog',
}
_SENSITIVE = re.compile(
    r'password|passphrase|credentials?|sign[ -]?in|log[ -]?in|'
    r'protection|protect(?:ed)?|authorization|authentication|licen[cs]e|'
    r'activation|registration|serial number|api[ _-]?key|secret|access token|'
    r'密码|保护|授权|注册|激活|口令|密钥|登录', re.I)
_FILE_WINDOW = re.compile(
    r'^(?:open|save(?: as)?|export|import|browse|select file|choose file|'
    r'打开|保存|另存为|导出|导入)(?:\b|$)', re.I)
_TOOL_TITLE = re.compile(
    r'(?:TINA(?: 9)? - )?(?:Diagram Window|Equation Editor|Interpreter|Netlist Editor|'
    r'Logic Design|Filter Design|Flowchart Editor|Component Explorer|Component Bar Editor|'
    r'Find Component|Component Finder|New Macro Wizard|Macro Wizard|Macro Properties|'
    r'Design Tool|PCB Component Wizard|Footprint Name Editor|PCB Design)(?:\.{3})?', re.I)
_PRIVATE = re.compile(
    r'[:\\@\r\n\t]|(?:^|/)\.{1,2}/|(?:^|/)\s*\d+\s+|'
    r'\.[^\s./\\*][^\s./\\]*\b|(?:^|/)(?:recent\b|recently\b|history\b|mru\b|'
    r'last files\b|最近|历史)', re.I)
_BASIC_BUTTONS = {'tbitbtn', 'tapbitbtn', 'tbutton', 'button'}
_STATIC_BUTTON_TEXT = re.compile(
    r'OK|Cancel|Close|Help|Yes|No|Next|Back|Finish|Apply|Reset|Select|Insert|Find|'
    r'Find Next|Search|Replace|Replace All|Clear|Delete|Copy|Paste|Cut|Add|Remove|'
    r'Open|Save|Save As|Print|Edit|Browse|Exit|Options|Settings|Preview|Import|Export|'
    r'Run|Stop|New|Check|Undo|Redo|Refresh|Calculate|[<>]|\.{3}', re.I)
_SHORTCUT = re.compile(r'(?:(?:Alt|Ctrl|Shift)\+)*(?:[A-Z0-9]|F\d\d?|Del|Ins|Esc|'
                       r'Enter|Space|Tab|Home|End|PgUp|PgDn|Backspace|[+\-])', re.I)


def _identity(w):
    ui.require(type(w) is int and w > 0 and ui.process > 0 and ui.pid(w) == ui.process
               and w in ui.top() and ui.visible(w) and w != ui.editor,
               'Expected a visible TINA tool window in this session')
    cls = ui.caption(w, 1)
    ui.require(re.fullmatch(r'T[A-Za-z0-9_]{1,100}', cls) and
               cls.lower() not in _DENY_CLASSES and not _SENSITIVE.search(cls),
               'Excluded window class')
    title = ui.caption(w)
    ui.require(not _SENSITIVE.search(title) and not _FILE_WINDOW.match(title.strip()),
               'Excluded tool window')
    return ui.process, cls, title


def _safe_children(w):
    result = {}
    for k in ui.children(w):
        ui.require(ui.pid(k) == ui.process and ui.u.IsChild(w,k) and ui.visible(k),
                   'Tool child lost its owner or visibility')
        cls = ui.caption(k, 1)
        ui.require(not _SENSITIVE.search(cls), 'Sensitive control present')
        if 'edit' in cls.lower() or cls.lower() in ('tmemo','tmemoex'):
            ui.require(not ui.u.GetWindowLongW(k,-16) & 0x20, 'Password control present')
        result[k] = cls
    return result


def _control(row, children):
    k, cls = row['control'], row['cls']
    ui.require(row['visible'] and children.get(k) == cls, 'Unexpected child in tool window')
    label = ''
    if cls.lower() in _BASIC_BUTTONS and (cls.lower() != 'button'
                                          or ui.u.GetWindowLongW(k,-16) & 15 in (0,1)):
        candidate = row['label']
        if _STATIC_BUTTON_TEXT.fullmatch(candidate):
            label = candidate
    # Keep only the public server.controls fields. Never forward text or values.
    return dict(control=k, cls=cls, label=label, rect=list(row['rect']),
                visible=True, enabled=bool(row['enabled']))


def _menu(rows, enabled):
    for path, ident, key, on, allowed in rows:
        # VCL may put a path in the menu, shortcut or the list of open documents.
        private = (not allowed or _SENSITIVE.search(path) or _PRIVATE.search(path)
                   or path.lower().startswith(('window/', 'windows/')))
        yield dict(path='[hidden]' if private else path, id=ident,
                   shortcut=key if not private and _SHORTCUT.fullmatch(key) else '',
                   enabled=bool(enabled and on), supported=bool(not private and allowed))


def inspect(w, controls):
    """Inspect one verified top-level form. Cancel is a handle only, never clicked."""
    pid, cls, title = initial = _identity(w)
    children = _safe_children(w)
    enabled = bool(ui.u.IsWindowEnabled(w))
    items = [_control(row, children) for row in controls(w, False)]
    ui.require(len(items) == len(children) and {r['control'] for r in items} == children.keys(),
               'Unexpected tool controls')
    menus = list(_menu(ui.actions(w), enabled))
    ui.require(_identity(w) == initial and _safe_children(w) == children
               and bool(ui.u.IsWindowEnabled(w)) == enabled, 'Tool window changed during inspection')
    cancels = [item for item in items if item['label'].casefold() == 'cancel']
    cancel = (cancels[0]['control'] if len(cancels)==1 and enabled and cancels[0]['enabled']
              else None)
    public_title = title if _TOOL_TITLE.fullmatch(title) else '[hidden]'
    return dict(window=w, title=public_title, cls=cls, pid=pid,
                foreground=ui.u.GetForegroundWindow()==w, enabled=enabled,
                controls=items, menus=menus, cancel_control=cancel)
