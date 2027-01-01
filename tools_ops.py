"""Dispatch one exact Tools route. Report visible effects separately from completion."""
import re
import hashlib
import secrets
import time
from collections import Counter

import lab
import tools_catalog
import winui as ui

u = ui.u
_TICKETS = {}
_TTL = 45
_RENEWALS = {}
_RENEW_WITHIN = 180
_RENEW_LIMIT = 2
# Only these observed English forms have a complete state check. In particular,
# never extend file, protection, library, confirmation or wizard tickets.
_RENEWABLE = {
    'tina_tools_interpreter': ('TI_Class', 'Interpreter-<noname.ipr>'),
    'tina_tools_netlist_editor': ('TNetlistEditor', '<noname.cir> - Netlist Editor'),
    'tina_tools_logic_design': ('Tintroduction_form', 'Logic Design'),
    'tina_tools_filter_design': ('TAnalog_form1', 'Filter Design'),
}
_IGNORED = {'TApplication', 'THintWindow', 'TBorderWindow', 'TPUtilWindow', 'TSplashScreen',
            'tooltips_class32', 'TTooltipWindow'}
_NOTICE = {'TMessageForm', 'TMessageDlg', 'TErrorDlg', 'TDesignToolConfDlg', 'TMessageBoxDlg'}
_BUTTONS = {'button', 'tbutton', 'tbitbtn', 'tapbitbtn'}
_CANCEL = {'cancel', '取消'}
# Match known static labels or classes. An unexpected window is only an observation.
_HINT = {
    'diagram_window': r'tdfwindow|diagram window',
    'equation_editor': r'equation|teqedit',
    'interpreter': r'interpret',
    'netlist_editor': r'netlist|spice editor',
    'logic_design': r'logic|truth table|logicconv',
    'filter_design': r'filter',
    'flowchart_editor': r'flow.?chart',
    'component_explorer': r'comp(onent)?.?explor|comp(onent)?.?browser',
    'component_bar_editor': r'tfrmeditcomprack|comp(onent)?.?bar',
    'find_component': r'find component|component.?finder',
    'new_macro_wizard': r'macro.?wizard|new.?macro|newmodule',
    'edit_macro_properties': r'macro prop|macroprop',
    'export_macro': r'export macro|save macro',
    'design_tool': r'design.?tool',
    'pcb_component_wizard': r'tfrmpcbonlycompwizard|pcb.?comp|newcomp',
    'footprint_name_editor': r'footprint',
    'renumber_components': r'renumber',
    'pcb_design': r'pcb',
    'backannotate': r'back.?annotat',
    'protect_circuit': r'protect|password',
    'unprotect_circuit': r'unprotect|password',
}


def _row(w, name):
    return next(r for r in tools_catalog.catalog(w) if r['name'] == name)


def _top():
    return {h for h in ui.top() if ui.caption(h, 1) not in _IGNORED}


def _layout(w):
    return Counter(ui.caption(k, 1) for k in ui.children(w))


def _target(w, a):
    ui.require((ui.process, ui.editor) == (a['pid'], w) and w == a['window'] and
               ui.pid(w) == a['pid'] and ui.caption(w, 1) == 'TSchematicEditor'
               and ui.caption(w) == a['title'], 'Editor changed')


def _buttons(w):
    # Avoid reading edit contents even for dialogs we cannot inspect.
    return tuple(sorted((k, ui.clean(ui.caption(k)).casefold(), bool(ui.enabled(k, w)))
                        for k in ui.children(w) if ui.caption(k, 1).lower() in _BUTTONS
                        and (ui.caption(k, 1).lower() != 'button' or
                             u.GetWindowLongW(k, -16) & 15 in (0, 1))))


def _fingerprint(h):
    return (ui.pid(h), ui.caption(h, 1), ui.caption(h), u.GetWindow(h, 4),
            tuple(sorted((k, ui.caption(k, 1)) for k in ui.children(h))), _buttons(h))


def _cleanup(h, cls, buttons, matched):
    # WM_CLOSE can accept the default action of a notice. A single OK button
    # does not prove what it means. Recognized child errors use tools_inside.
    if cls in _NOTICE or (cls == '#32770' and not matched):
        return None
    cancel = [k for k, label, enabled in buttons if label in _CANCEL and enabled]
    if len(cancel) == 1:
        return ('cancel', cancel[0])
    if not cancel and not any(label in _CANCEL for _, label, _ in buttons):
        labels = {label for _, label, enabled in buttons if enabled}
        if labels & {'yes', 'no', '是', '否', 'retry', 'abort', 'ignore'}:
            return None
        if matched and cls.startswith('T') and cls not in {'TSchematicEditor', 'TApplication'}:
            return ('close_view', h)
    return None


def _renew_guard(editor, entry):
    _, original, title, h, stamp, action, name = entry
    ui.require(name in _RENEWABLE and (stamp[1],stamp[2].rstrip(' ')) == _RENEWABLE[name] and
               action[0] in ('cancel', 'close_view') and editor == original == ui.editor
               and editor != h and ui.process == stamp[0] == ui.pid(editor)
               and ui.caption(editor, 1) == 'TSchematicEditor' and ui.caption(editor) == title
               and _top() == {editor, h} and _fingerprint(h) == stamp
               and _cleanup(h, stamp[1], stamp[5], True) == action, 'Tool identity or layout changed')
    owner = stamp[3]
    ui.require(owner and (owner == editor or (owner == u.GetWindow(editor, 4)
               and ui.pid(owner) == ui.process and ui.caption(owner, 1) == 'TApplication')),
               'Tool owner changed')
    lab.guard(h)


def _renew_state(editor, entry):
    """Fail closed on any unknown field. Never copy, read or return memo text."""
    import parts
    import tools_fields as fields
    import tools_inspect as inspect
    _renew_guard(editor, entry)
    h = entry[3]
    inspect._identity(h)
    children = inspect._safe_children(h)
    blank = entry[6] in ('tina_tools_interpreter', 'tina_tools_netlist_editor')
    ui.require(0 < len(children) <= 64 and list(children.values()).count('TMemo') == int(blank),
               'Unsupported tool layout for renewal')
    values = [u.GetWindow(editor, 4), bool(u.IsWindowEnabled(editor))]
    for k, cls in sorted(children.items()):
        item = (k, cls, u.GetParent(k), bool(ui.enabled(k, h)))
        if cls == 'TMemo':
            ui.require(not parts.send(k, 0xD2) and not parts.send(k, 14)
                       and not parts.send(k, 0xB8), 'Editor must be empty and unmodified')
        elif cls == 'TPageControl':
            count, index = parts.send(k, 0x1304), parts.send(k, 0x130b)
            ui.require(0 <= index < count <= 64, 'Unknown page state')
            item += (count, index)
        elif cls in ('TPanel', 'TGroupBox', 'TTabSheet', 'TRadioGroup', 'TMyRadioGroup',
                     'TLabel', 'TStaticText', 'TBitBtn', 'TButton', 'TAPBitBtn'):
            label = ui.caption(k)
            ui.require(not inspect._SENSITIVE.search(label), 'Sensitive context')
            item += (label,)
        else:
            ui.require(cls in ('TEdit', 'TFloatEdit', 'TListBox', 'TComboBox', 'TRadioButton',
                               'TCheckBox', 'TGroupButton'), 'Unknown control')
            value = fields.describe(h, k)
            ui.require(value['type'] != 'other', 'Cannot verify field state')
            item += (value,)
        values.append(item)
    _renew_guard(editor, entry)
    return hashlib.sha256(repr(values).encode('utf8')).digest()


def _register_renewal(token):
    entry = _TICKETS[token]
    if entry[6] not in _RENEWABLE or (entry[4][1],entry[4][2].rstrip(' ')) != _RENEWABLE[entry[6]]:
        return False
    try:
        state = _renew_state(entry[1], entry)
    except (RuntimeError, OSError, UnicodeError):
        # Opening and closing a normal tool never depends on renewal support.
        return False
    _RENEWALS[token] = (entry, state, 0)
    return True


def renew(editor, token, execute=False):
    """Revalidate one exact form, without posting, replaying, or accepting anything."""
    import tools_inside
    record = _RENEWALS.get(token)
    entry = _TICKETS.get(token)
    ui.require(record and entry and type(execute) is bool, 'No renewable Tools ticket')
    original, expected, used = record
    child = tools_inside._CHILD.get(token)

    def check():
        now = time.monotonic()
        ui.require(used < _RENEW_LIMIT and original[0] <= entry[0] <= now < original[0] + _RENEW_WITHIN
                   and entry[1:] == original[1:] and _TICKETS.get(token) == entry
                   and _RENEWALS.get(token) == record, 'Ticket changed or renewal limit reached')
        ui.require(tools_inside._CHILD.get(token) == child and
                   (not child or (child[0] == entry[3] and not u.IsWindow(child[1]))),
                   'Outstanding child dialog')
        return now

    now = check()
    for _ in range(2 if execute else 1):
        ui.require(_renew_state(editor, entry) == expected, 'Tool controls changed since opening')
        now = check()
    if execute:
        used += 1
        _TICKETS[token] = (now, *entry[1:])
        _RENEWALS[token] = (original, expected, used)
        if child:
            tools_inside._CHILD.pop(token, None)
    return dict(name=entry[6], ticket=token, posted=False, renewed=execute,
                expires_in=_TTL if execute else max(0, int(entry[0] + _TTL - now)),
                renewals_left=_RENEW_LIMIT - used)


def _observe(h, w, name, result):
    pid, cls, title, owner, children, buttons = stamp = _fingerprint(h)
    if cls=='#32770' and name in ('tina_tools_export_macro','tina_tools_backannotate'):
        # The shell adds list/header/scroll controls after the common dialog first appears.
        # Wait for stability before issuing a ticket. Never relax the live ticket comparison.
        stable=0
        for _ in range(20):
            time.sleep(.15)
            current=_fingerprint(h)
            ui.require(current[:4]==stamp[:4] and h in _top() and u.GetForegroundWindow()==h,
                       'File dialog identity changed')
            stable=stable+1 if current==stamp else 0
            stamp=current
            if stable>=5:break
        ui.require(stable>=5,'File dialog not stable')
        pid,cls,title,owner,children,buttons=stamp
    ui.require(h != w and pid == ui.process and h in _top() and
               u.GetForegroundWindow() == h and u.IsWindowEnabled(h), 'New surface changed')
    is_notice = cls in _NOTICE or (cls == '#32770' and
                not any('edit' in c.lower() or 'list' in c.lower() for _, c in children))
    pattern = _HINT.get(name.removeprefix('tina_tools_'))
    matched = bool(not is_notice and pattern and re.search(pattern, cls + ' ' + title, re.I))
    if name=='tina_tools_backannotate' and cls=='#32770' and not is_notice:
        # An Open dialog alone cannot establish which command is being handled.
        from tools_ban import inspect_ban
        details = inspect_ban(h,w)
        if not details['matched'] and details['reason'] in (
                'no_file_type_selected','open_cancel_not_unique','file_type_not_unique','dialog_changed'):
            time.sleep(.25)
            details = inspect_ban(h,w)
        ui.require(_fingerprint(h)==stamp and u.GetForegroundWindow()==h,
                   'File dialog changed during inspection')
        result['ban_dialog'] = details
        matched = details['matched']
    result.update(effect='notice' if is_notice else 'window_opened' if matched else 'unclassified_window',
                  surface=dict(pid=pid, window=h, title=title, cls=cls, child_count=len(children)),
                  window_matched=matched, verified=matched and result['kind']=='open')
    owned_modal = (not u.IsWindowEnabled(w) and (owner == w or
                   (owner and owner == u.GetWindow(w,4) and ui.pid(owner)==ui.process
                    and ui.caption(owner,1)=='TApplication')))
    action = (_cleanup(h, cls, buttons, matched)
              if matched or owned_modal or cls in _NOTICE | {'#32770'} else None)
    if action and cls != 'TSchematicEditor':
        token = secrets.token_urlsafe(18)
        _TICKETS[token] = (time.monotonic(), w, ui.caption(w), h, stamp, action, name)
        result.update(ticket=token, close_action=action[0], expires_in=_TTL,
                      renewable=bool(matched and _register_renewal(token)))
    return result


_DISCARD = 'discard_component_bar_changes'
_DESIGN_NO = 'decline_blank_design_save'

def _blank_design(parent,editor,prompt):
    import tools_design_close, tools_special
    if _top()!={editor,parent,prompt} or not tools_special._test_copy(editor):return None
    return tools_design_close.match(parent,editor,prompt)



def _discard_pixels(image):
    """Only the text rectangle of the verified English TINA9 VCL prompt, excluding buttons."""
    width, height, raw = image
    if (width,height)!=(417,117) or len(raw)!=width*height*4:
        return False
    rgb = bytearray()
    for y in range(7,46):
        line = raw[4*(y*width+51):4*(y*width+413)]
        rgbline = bytearray(362*3)
        for j in range(3):
            rgbline[j::3] = line[2-j::4]
        rgb.extend(rgbline)
    # "The changes you have made will be discarded. Continue?"
    return hashlib.sha256(rgb).hexdigest()=='c81d35e63e08e88ec4839fdda91fe67c61aac66be030e0714ee23c9b904eb8a9'


def _discard_question(prompt):
    import grid_capture
    try:
        return (ui.pid(prompt)==ui.process and ui.caption(prompt,1)=='TMessageForm' and
                u.GetForegroundWindow()==prompt and _discard_pixels(grid_capture.raster(prompt))
                and u.GetForegroundWindow()==prompt)
    except (OSError,RuntimeError):
        return False


def _rack_parent(parent, editor):
    return (parent in _top() and ui.caption(parent,1)=='TfrmEditCompRack' and
            ui.pid(parent)==ui.process and not u.IsWindowEnabled(parent) and
            editor in _top() and not u.IsWindowEnabled(editor))


def _followup(parent, editor, name, original, prompt, before):
    """A new modal is evidence, never an instruction to press its default button."""
    if (not prompt or prompt in before or _top()-before != {prompt}
            or prompt!=u.GetForegroundWindow() or ui.pid(prompt)!=ui.process
            or ui.caption(prompt,1) not in _NOTICE | {'#32770'} or not u.IsWindowEnabled(prompt)):
        return None
    basic = dict(cls=ui.caption(prompt,1), window=prompt, buttons=[], action='inspect',
                 reason='New modal after close')
    if name=='tina_tools_design_tool' and original=='cancel' and basic['cls']=='TDesignToolConfDlg':
        no=_blank_design(parent,editor,prompt)
        if not no:return basic
        stamp=_fingerprint(prompt)
        if no!=_blank_design(parent,editor,prompt):return basic
        token=secrets.token_urlsafe(18)
        _TICKETS[token]=(time.monotonic(),editor,ui.caption(editor),prompt,stamp,
                         (_DESIGN_NO,no,parent,ui.caption(parent)),name)
        return dict(basic,buttons=['cancel','no','yes'],action=_DESIGN_NO,ticket=token,expires_in=_TTL,
                    reason='Blank R1 regression only. No exits the test without saving.')
    if name!='tina_tools_component_bar_editor' or original!='cancel' or basic['cls']!='TMessageForm':
        return basic
    if not _rack_parent(parent,editor):
        return basic
    pid, cls, title, owner, children, buttons = stamp = _fingerprint(prompt)
    if (pid!=ui.process or cls!='TMessageForm' or not owner or
            owner not in (parent,editor,u.GetWindow(editor,4)) or
            any(c.lower() not in _BUTTONS | {'tpanel','tstatictext'} for _,c in children)):
        return basic
    labels = [label for k,label,enabled in buttons if enabled]
    if len(buttons)!=2 or set(labels)!={'yes','no'}:
        return basic
    if not _discard_question(prompt):
        return dict(basic,buttons=labels,reason='Unrecognized prompt text or layout')
    yes = next(k for k,label,_ in buttons if label=='yes')
    token = secrets.token_urlsafe(18)
    _TICKETS[token] = (time.monotonic(), editor, ui.caption(editor), prompt, stamp,
                       (_DISCARD, yes, parent, ui.caption(parent)), name)
    return dict(basic, buttons=labels, action=_DISCARD, ticket=token, expires_in=_TTL,
                reason='Matched the Component Bar discard question. Yes discards unsaved bar edits.')


def close(w, a):
    entry = _TICKETS.get(a['ticket'])
    ui.require(entry and 0 <= time.monotonic() - entry[0] < _TTL, 'No current ticket. Inspect the window.')
    _, editor, title, handle, stamp, action, name = entry
    ui.require(w == handle == a['window'] and w != editor and editor == ui.editor and
               ui.pid(editor) == ui.process == a['pid'] and ui.caption(editor) == title and
               ui.caption(editor, 1)=='TSchematicEditor' and w in _top() and
               ui.caption(w) == a['title'] and _fingerprint(w) == stamp, 'Window or buttons changed')
    design = action[0]==_DESIGN_NO
    discard = design or action[0]==_DISCARD
    if design:
        ui.require(name=='tina_tools_design_tool' and ui.caption(action[2])==action[3] and
                   _blank_design(action[2],editor,w)==action[1], 'Design Tool prompt changed')
    elif discard:
        ui.require(_rack_parent(action[2],editor) and ui.caption(action[2])==action[3],
                   'Original component bar editor changed')
    else:
        ui.require('confirm' not in a, 'Confirmation is only for a second component bar ticket')
    if not a.get('execute'):
        return dict(preview='tina_tools_close', action=action[0], posted=False, confirm_required=discard)
    if discard:
        ui.require(a.get('confirm')==action[0], 'Explicit approval required for this second close ticket')
    before = _top()
    lab.guard(w)
    if design:
        ui.require(_blank_design(action[2],editor,w)==action[1], 'Blank design state changed')
    elif discard:
        ui.require(_discard_question(w), 'Discard question changed')
    ui.require(_fingerprint(w)==stamp and u.GetForegroundWindow()==w, 'Tool changed')
    del _TICKETS[a['ticket']]
    _RENEWALS.pop(a['ticket'], None)
    ui.post(action[1], 245 if discard or action[0]=='cancel' else 16)
    follow = None
    for _ in range(40):
        if not ui.visible(w) and (not discard or not ui.visible(action[2])):
            break
        time.sleep(.075)
        fg = u.GetForegroundWindow()
        if not discard and fg and fg not in before and ui.pid(fg)==ui.process:
            time.sleep(.15)
            follow = _followup(w,editor,name,action[0],fg,before)
            if follow:
                break
    time.sleep(.16)
    closed = not ui.visible(w) and (not discard or not ui.visible(action[2]))
    restored = bool(ui.visible(editor) and ui.caption(editor) == title and
                    u.IsWindowEnabled(editor) and u.GetForegroundWindow() == editor)
    reply = dict(posted=True, action=action[0], closed=closed, editor_restored=restored,
                 verified=closed and restored and not follow)
    if follow:
        reply['followup']=follow
    return reply


def _toggle(w, name, a, result):
    for _ in range(24):
        time.sleep(.1)
        if u.GetForegroundWindow()!=w or ui.caption(w)!=a['title']:
            break
        row = _row(w, name)
        if row['id'] != result['id'] or not row['available']:
            break
        if row['checked'] == bool(a['index']):
            time.sleep(.12)
            again = _row(w, name)
            if (again == row and again['foreground'] and ui.caption(w)==a['title']):
                return dict(result, effect='state_changed', verified=True, after=row['checked'])
    return dict(result, effect='state_unconfirmed')


def run(name, w, a):
    _target(w, a)
    row = _row(w, name)
    kind = row['kind']
    result = dict(name=name, path=row['path'], id=row['id'], kind=kind,
                  posted=False, verified=False, checked=row['checked'])
    guarded = kind in ('library', 'document', 'protection')
    if not a.get('execute'):
        return dict(result, preview=name, target=row, confirm_required=guarded,
                    needs_state=(kind=='toggle'))
    ui.require(row['available'] and row['foreground'], 'Route unavailable: '+(row['blocked_by'] or 'focus'))
    if guarded:
        ui.require(a.get('confirm') == row['path'], 'Explicit approval and exact confirm path required')
    if kind=='toggle':
        ui.require(all(type(a.get(k)) is int and a[k] in (0, 1) for k in ('expected','index')),
                   'Expected old and desired states 0 or 1')
        ui.require(row['checked'] is bool(a['expected']), 'Stale checked state')
    before, layout = _top(), _layout(w)
    ui.require(w in before and _row(w, name) == row, 'Route changed')
    _target(w, a)
    lab.guard(w)
    if kind == 'toggle' and a['expected'] == a['index']:
        return dict(result, effect='already_set', verified=True, after=row['checked'])
    _TICKETS.clear()
    _RENEWALS.clear()
    ui.post(w, 273, row['id'])
    result['posted'] = True
    if kind == 'toggle':
        return _toggle(w, name, a, result)
    # The first response may be a splash screen. Sample again after focus settles.
    external = False
    for _ in range(48):
        time.sleep(.1)
        fg = u.GetForegroundWindow()
        if fg and fg != w:
            if ui.pid(fg) != ui.process:
                external = True
                continue
            time.sleep(.23)
            if fg != u.GetForegroundWindow():
                continue
            if ui.pid(fg) != ui.process:
                external = True
                continue
            if fg not in before and fg in _top() and u.IsWindowEnabled(fg):
                return _observe(fg, w, name, result)
            if fg in before:
                return dict(result, effect='existing_window_focused')
        if name=='tina_tools_netlist_editor' and fg == w and _layout(w)!=layout:
            time.sleep(.3)
            change = _layout(w) - layout
            if change:
                return dict(result, effect='layout_changed', new_classes=dict(change))
    if external and ui.pid(u.GetForegroundWindow())!=ui.process:
        return dict(result, effect='external_foreground')
    if not ui.visible(w) or ui.caption(w)!=a['title']:
        return dict(result, effect='editor_changed')
    return dict(result, effect='no_confirmed_effect')
