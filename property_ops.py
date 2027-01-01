"""Inspect an existing selection. Never select the full sheet, guess a ref or save."""
import re
import lab
import param_lab as params
import parts
import winui as ui

u = ui.u
require = ui.require
NUMBER = re.compile(r'[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d{1,3})?[TGMkmunpfaµμ]?', re.ASCII)


def profile(a):
    key = a['icon']
    items = params.table('params.csv')
    fields = params.table('field_profiles.csv')
    require(key in items and key in fields, 'Unknown icon. See tina_param_profiles.')
    field, ref = fields[key], a['ref']
    require(re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_+.\-]{0,39}', ref), 'Invalid reference')
    _, sep, device = items[key]['dialog'].partition(' - ')
    require(sep and device and field['field'] and field['kind'] != 'unsupported',
            'No usable direct profile for this device')
    row = int(field['row'])
    require(1 <= row < 12, 'Row outside supported property grid')
    return dict(ref=ref, icon=key, property_title=ref+' - '+device, row=row,
                field=field['field'], kind=field['kind'])


def check_dialog(h, p, foreground=False):
    require(h != ui.editor and ui.visible(h) and u.IsWindowEnabled(h)
            and ui.caption(h, 1) == 'TSchPropertyEditor'
            and ui.caption(h) == p['property_title'], 'Wrong component, model or dialog')
    require(not u.IsWindowEnabled(ui.editor), 'Expected a modal component editor')
    if foreground:
        lab.guard(h)


def active_field(h, p):
    """Read only an editor that TINA has already made visible. No clicks."""
    check_dialog(h, p)
    children = ui.children(h)
    grid = parts.unique([k for k in children if ui.caption(k, 1) == 'TAttributeGrid'])
    editors = [k for k in children if ui.caption(k, 1) == 'TpiMaskEdit'
               and ui.enabled(k, h) and ui.caption(u.GetParent(k), 1) == 'TAttributeEditor']
    k = parts.unique(editors)
    left, top, right, bottom = lab.rect(grid)
    x, y, r, b = lab.rect(k)
    require(left <= x < r <= right and top <= y < b <= bottom
            and abs(y - top - 15*p['row'] - 1) <= 2,
            'Expected row is not active. Use tina_property_focus and check the visible field.')
    value = lab.read_edit(k)
    check_dialog(h, p)
    require(k in ui.children(h) and lab.rect(k) == (x,y,r,b) and lab.read_edit(k) == value,
            'Property changed during read')
    return dict(p, window=h, title=ui.caption(h), control=k, value=value,
                field_source='reference profile and active row', saved=False)


def properties_menu(w):
    rows = list(ui.actions(w))
    item = parts.unique([r for r in rows if r[0] == 'Edit/Properties...' and r[3] and r[4]])
    require(sum(r[1] == item[1] for r in rows) == 1, 'Ambiguous Properties command')
    return item[1]


def open_selected(w, a, p):
    require(w == ui.editor, 'Use schematic editor window')
    command = properties_menu(w)
    require('before' not in a or (a.get('probe') and a['before']), 'Comparison requires probe and expected value')
    if not a.get('execute'):
        return dict(p, preview='Open Properties for current selection. No edits.',
                    read_row=bool(a.get('probe')), selection_verified=False)
    lab.guard(w)
    before = set(ui.top())
    require(ui.caption(w) == a['title'] and command == properties_menu(w), 'Selection changed')
    ui.post(w, 273, command)
    def opened():
        h = u.GetForegroundWindow()
        return h if h not in before and h in ui.top() and h != w else None
    h = ui.wait(opened, 'No new foreground TINA property window. Inspect current windows.', 5)
    check_dialog(h, p, True)
    if a.get('probe'):
        require(params.locate(h,p['row']), 'No visible mapped property. Inspect the dialog.')
        result = active_field(h,p)
        result['selection_verified'] = True
        if 'before' in a:
            result['matches_expected'] = params.same(result['value'],a['before'])
        return result
    return dict(p, window=h, title=ui.caption(h), selection_verified=True, saved=False)


def numeric(text):
    return len(text) <= 32 and bool(NUMBER.fullmatch(text))


def run(name, w, a):
    require(ui.caption(w) == a['title'], 'Window title changed')
    p = profile(a)
    if name == 'tina_property_open':
        return open_selected(w, a, p)
    check_dialog(w, p)
    if name == 'tina_property_read':
        return active_field(w, p)
    if name == 'tina_property_focus':
        if not a.get('execute'):
            return dict(p, preview='Focus mapped row only. This may validate the previous row.')
        check_dialog(w, p, True)
        require(params.locate(w, p['row']), 'Cannot activate mapped row')
        return active_field(w, p)
    require(name in ('tina_property_stage', 'tina_property_apply'), 'Unknown property operation')
    current = active_field(w, p)
    require(p['kind'] == 'numeric' and a['field'] == p['field'], 'Expected exact numeric field')
    require(current['control'] == a['control'] and current['value'] == a['before']
            and numeric(a['before']), 'Stale control, value or unsupported format')
    stage = name == 'tina_property_stage'
    if stage:
        require(numeric(a['value']) and not params.same(a['before'], a['value']),
                'Supply a changed scalar with an optional engineering prefix')
    if not a.get('execute'):
        return dict(current, preview='stage' if stage else 'apply all pending edits with OK',
                    requested=a.get('value', a['before']))
    check_dialog(w, p, True)
    require(active_field(w, p) == current, 'Editor changed. Read the field again.')
    if stage:
        require(params.enter(w, a['control'], a['before'], a['value'], p['row']),
                'Input incomplete. Inspect the open dialog or cancel.')
        check_dialog(w, p, True)
        after = active_field(w, p)
        require(after['value'] == a['value'] and after['control'] == a['control'],
                'Stage mismatch. Inspect or cancel the open dialog.')
        return dict(after, previous=a['before'], staged=True, confirmed=False)
    ok = parts.unique([k for k in ui.children(w) if ui.caption(k, 1).lower()
                       in ('tbutton','tbitbtn','tapbitbtn','button') and
                       ui.clean(ui.caption(k)).lower() == 'ok' and ui.enabled(k, w)])
    check_dialog(w, p, True)
    ui.post(ok, 245)
    try:
        ui.wait(lambda: not ui.visible(w) and u.IsWindowEnabled(ui.editor)
                and u.GetForegroundWindow() == ui.editor, 'Not back at editor', 4)
    except TimeoutError:
        return dict(p, posted=True, dialog_closed=not bool(ui.visible(w)), verified=False,
                    saved=False, warning='Check validation dialog and active window. Do not auto-retry.')
    return dict(p, posted=True, dialog_closed=True, verified=False, saved=False,
                editor=ui.editor, editor_title=ui.caption(ui.editor),
                next_step='Reopen Properties and read the field before saving a separate copy.')
