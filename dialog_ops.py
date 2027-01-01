"""Inspect known TINA dialogs and change one standard control without pressing OK."""
import ctypes
import re
import time

import lab
import parts
import winui as ui

u = ui.u
require = ui.require
DIALOGS = frozenset("""
TACTransferDlg TEditorOpsDlg TAnalModeDlg TAnalParametersDlg TDCTransferDlg
TTempAnalDlg TACTimeFunctionDlg TTranAnalDlg TSteadyStateAnalDlg THarmonicDistorsionDlg
TFrequencySpectrumDlg TNoiseAnalDlg TAnalysisOptionDlg TInteractiveModeOptionDlg
TMeasOptionDlg TComponentFinder TCatalogEditorDlg TTlrCatalogEditorDlg TFPGAPinSettings
TMacroPicker TPartPicker TSchPropertyEditor TCplxForm TfrmSpiceMacroParamEditor
""".split())
# GETCOUNT, GETCURSEL, GETTEXTLEN, GETTEXT, SETCURSEL
COMBO = (0x146, 0x147, 0x149, 0x148, 0x14E)
LIST = (0x18B, 0x188, 0x18A, 0x189, 0x186)
CHOICES = {'TComboBox': COMBO, 'ComboBox': COMBO, 'TListBox': LIST, 'ListBox': LIST}
NUMBERS = {'TFloatEdit', 'TIntEdit', 'TEdit'}
BUTTONS = {'TCheckBox', 'TRadioButton', 'TGroupButton', 'Button'}
MAX_TEXT = 4096


def _dialog(a, write=False):
    h = a['window']
    cls = ui.caption(h, 1)
    require(a['pid'] == ui.process == ui.pid(h) == ui.pid(ui.editor)
            and ui.caption(ui.editor, 1) == 'TSchematicEditor'
            and h in ui.top() and cls in DIALOGS and a['title']
            and ui.caption(h) == a['title'] and u.IsWindowEnabled(h)
            and not u.IsIconic(h), 'Expected a visible supported TINA dialog and exact title')
    if write:
        lab.guard(h)
    return cls


def _identity(h, k):
    require(ui.visible(k) and ui.pid(k) == ui.process and u.IsChild(h, k),
            'Control is hidden, detached or owned by another process')
    parent = u.GetParent(k)
    require((parent == h or u.IsChild(h, parent)) and ui.pid(parent) == ui.process,
            'Control parent changed')
    cls = ui.caption(k, 1)
    style = u.GetWindowLongW(k, -16)
    return cls, parent, u.GetDlgCtrlID(k), style & 0xffff


def _text(k):
    buf = ctypes.create_unicode_buffer(MAX_TEXT)
    n = parts.send(k, 13, len(buf), buf)  # WM_GETTEXT for known fields only
    require(0 <= n < MAX_TEXT - 1, 'Control text too long')
    return buf.value


def _option(k, codes, index):
    length = parts.send(k, codes[2], index)
    require(0 <= length < MAX_TEXT, 'Invalid item length')
    buf = ctypes.create_unicode_buffer(MAX_TEXT)
    n = parts.send(k, codes[3], index, buf)
    require(0 <= n <= length, 'Cannot read option text')
    return buf.value


def _choice(k, codes, style, page=None):
    if codes == LIST:
        # Unsupported multi/extended/virtual/no-selection or non-string list.
        require(not style & (0x8 | 0x800 | 0x2000 | 0x4000) and
                (not style & 0x30 or style & 0x40), 'Unsupported list style')
    else:
        require((not style & 0x30 or style & 0x200) and not parts.send(k, 0x157),
                'Unsupported or currently expanded combo box')
    count = parts.send(k, codes[0])
    index = parts.send(k, codes[1])
    require(0 <= count <= 100000 and -1 <= index < count, 'Unexpected list state')
    label = _option(k, codes, index) if index >= 0 else ''
    result = dict(index=index, label=label, total=count)
    if page:
        start, limit = page
        result['items'] = [dict(index=i, value=_option(k, codes, i))
                           for i in range(start, min(start + limit, count))]
    require(parts.send(k, codes[0]) == count and parts.send(k, codes[1]) == index,
            'List changed during inspection')
    return result


def _state(h, k, page=None):
    identity = _identity(h, k)
    cls, _, _, style = identity
    result = dict(control=k, cls=cls, enabled=bool(ui.enabled(k, h)))
    if cls in CHOICES:
        result.update(kind='choice', **_choice(k, CHOICES[cls], style, page))
    elif cls in BUTTONS:
        button_type = style & 15
        require(cls != 'Button' or button_type in (2,3,4,5,6,9), 'Not a checkable button')
        kind = 'checkbox' if cls in ('TCheckBox','Button') and button_type in (2,3) else 'read_only'
        state = parts.send(k, 0xF0)  # BM_GETCHECK
        require(state in (0,1,2), 'Invalid check state')
        result.update(kind=kind, label=ui.clean(_text(k)), state=state)
    elif cls in NUMBERS:
        require(not style & 0x20, 'Password field excluded')
        value = _text(k)
        require(re.fullmatch(r'[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?[TGMkmunpfaµμ]?',
                             value.strip()), 'Non-numeric field excluded')
        result.update(kind='number', value=value.strip())
    else:
        raise RuntimeError('Unsupported control')
    require(_identity(h, k) == identity, 'Control changed during inspection')
    return identity, result


def _read(a):
    h = a['window']
    cls = _dialog(a)
    start, limit = a.get('offset', 0), a.get('limit', 50)
    require(start >= 0 and 1 <= limit <= 300, 'Invalid page')
    base = dict(window=h, title=a['title'], cls=cls)
    children = ui.children(h)
    if 'control' in a:
        k = a['control']
        require(k in children, 'Missing dialog control')
        result = dict(base, item=_state(h, k, (start,limit))[1])
    else:
        rows = []
        excluded = 0
        for k in children:
            if ui.caption(k, 1) not in CHOICES.keys() | NUMBERS | BUTTONS:
                continue
            try:
                rows.append(_state(h, k)[1])
            except (OSError,RuntimeError):
                excluded += 1
        result = dict(base, total=len(rows), items=rows[start:start+limit], skipped=excluded)
    require(_dialog(a) == cls, 'Dialog changed during inspection')
    return result


def run(name, a):
    if name == 'tina_dialog_values':
        return _read(a)
    require(name in ('tina_dialog_select','tina_dialog_check'), 'Unknown dialog tool')
    h, k = a['window'], a['control']
    cls = _dialog(a, True)
    require(cls != 'TPartPicker', 'This picker closes on single selection. Use tina_pick.')
    require(k in ui.children(h), 'Expected a child control of this dialog')
    ident, initial = _state(h, k)
    require(initial['enabled'], 'Control disabled')
    control_cls, parent, cid, style = ident
    target, expected = a['index'], a['expected']
    choice = name == 'tina_dialog_select'

    def verify():
        require(_dialog(a, True) == cls and _identity(h, k) == ident and ui.enabled(k, h),
                'Dialog or control changed')

    def check_target():
        if choice:
            require(_option(k, codes, target) == a['value'], 'Target text changed')
            if codes == COMBO and style & 3 != 3:
                require(_text(k) == a['label'], 'Uncommitted combo input')

    if choice:
        require(initial['kind'] == 'choice' and initial['index'] == expected
                and initial['label'] == a['label'] and 0 <= target < initial['total']
                and a['value'].strip(), 'Expected exact current selection and valid target')
        codes = CHOICES[control_cls]
    else:
        require(initial['kind'] == 'checkbox' and initial['state'] == expected
                and target in (0,1) and expected in (0,1)
                and a['label'] and initial['label'] == a['label'], 'Expected a matching binary checkbox')
    check_target()
    verify()
    report = dict(window=h, title=a['title'], before=initial, target=target, confirmed=False)
    if choice:
        report['requested'] = a['value']
    if not a.get('execute'):
        return dict(report, preview=True)
    require(_state(h, k) == (ident, initial), 'Control state changed before action')
    check_target()
    verify()
    if expected != target:
        if choice:
            require(parts.send(k, codes[4], target) == target, 'Selection rejected')
            verify()
            require(parts.send(k, codes[1]) == target and _option(k, codes, target) == a['value'],
                    'Selection changed before notification')
            # SETCURSEL does not notify the enclosing VCL control. Both native
            # CBN_SELCHANGE and LBN_SELCHANGE have notification code 1.
            verify()
            parts.send(parent, 0x111, (1 << 16) | (cid & 0xffff), k)
        else:
            parts.send(k, 0xF5)  # BM_CLICK, after verifying the binary checkbox style
        time.sleep(.1)
    verify()
    after = _state(h, k)[1]
    if choice:
        require(after['index'] == target and after['label'] == a['value'],
                'Selection readback mismatch. Inspect the dialog before retrying.')
    else:
        require(after['state'] == target and after['label'] == a['label'],
                'Checkbox readback mismatch. Inspect the dialog before retrying.')
    verify()
    return dict(report, after=after, changed=expected != target, verified=True)
