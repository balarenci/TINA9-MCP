"""Field operations for a ticket-verified Tools form. No OK, Apply or file actions.

The caller owns the ticket, validates the form, and supplies a no-argument
guard for each change. Restore by reversing a verified change. For a radio
group the caller must reselect the previously checked sibling.
"""
import ctypes as c
import re
import time

import parts
import winui as ui
from dialog_ops import COMBO, LIST
from tools_inspect import _SENSITIVE, _FILE_WINDOW


_PRIVATE = re.compile(r'[\x00-\x1f\x7f\\@]|(?:^|\s)(?:[a-z]:|/|\.\.?/)', re.I)
_CREDENTIAL = re.compile(r'\b(?:pwd|passwd|passcode|token|keyfile|pin code|private key)\b|'
                         r'验证码|通行码|密碼|口訣|授权码', re.I)
_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)'
                     r'(?:[eE][+-]?[0-9]+)?(?:[TGMkmunpfaµμ]|[Mm]eg)?')
_MAX_TEXT, _MAX_ITEMS, _MAX_TOTAL = 512, 1024, 65536
_CHOICES = {'TComboBox': COMBO, 'ComboBox': COMBO, 'TListBox': LIST, 'ListBox': LIST}
_BUTTONS = {'tbutton', 'tbitbtn', 'tapbitbtn'}


class _Excluded(Exception):
    """Unsupported or sensitive value. No field contents in exceptions."""


def _allow(condition):
    if not condition:
        raise _Excluded()


def _sensitive(value):
    return _SENSITIVE.search(value) or _CREDENTIAL.search(value)


def _safe(value):
    return (type(value) is str and len(value.encode('utf-16-le', 'surrogatepass')) <= 2*_MAX_TEXT
            and not re.search(r'[\ud800-\udfff]', value)
            and not _sensitive(value) and not _PRIVATE.search(value))


def _identity(h, k):
    u = ui.u
    ui.require(h != k and ui.pid(h) == ui.process == ui.pid(k) and ui.visible(h)
               and ui.visible(k) and u.IsChild(h, k), 'Field lost its tool window')
    parent = u.GetParent(k)
    ui.require((parent == h or u.IsChild(h, parent)) and ui.pid(parent) == ui.process,
               'Field parent changed')
    return ui.caption(k, 1), parent, u.GetDlgCtrlID(k), u.GetWindowLongW(k, -16) & 0xffff


def _ordinary(h):
    cls = ui.caption(h, 1)
    _allow(cls.startswith('T') and cls not in ('TSchematicEditor', 'TPartPicker', 'TMacroPicker')
           and not _sensitive(cls))
    title = ui.caption(h)
    _allow(not _sensitive(title) and not _FILE_WINDOW.match(title.strip()))
    for child in ui.children(h):
        name = ui.caption(child, 1)
        _allow(not _sensitive(name))
        if 'edit' in name.lower():
            _allow(not (ui.u.GetWindowLongW(child, -16) & 0x20))
        elif name in ('Static', 'TStaticText', 'TLabel', 'TGroupBox', 'TRadioGroup'):
            _allow(not _sensitive(ui.caption(child)))


def _text(k):
    buf = c.create_unicode_buffer(_MAX_TEXT + 2)
    n = parts.send(k, 13, len(buf), buf)
    _allow(0 <= n <= _MAX_TEXT and n == len(buf.value.encode('utf-16-le')) // 2 and _safe(buf.value))
    return buf.value


def _choices(k, codes, style):
    _allow(not style & 0x30)  # No owner-draw, even if HASSTRINGS is set.
    if codes == LIST:
        _allow(not style & (0x8 | 0x800 | 0x2000 | 0x4000))
    else:
        _allow(style & 3 and not parts.send(k, 0x157))
    count, selected = parts.send(k, codes[0]), parts.send(k, codes[1])
    _allow(0 <= count <= _MAX_ITEMS and -1 <= selected < count)
    items = []
    total = 0
    # GETLBTEXT / LB_GETTEXT have no buffer-size argument. Use ample spare
    # capacity and reject changes in length, selection, count or expansion.
    buf = c.create_unicode_buffer(_MAX_TOTAL + 1)
    for i in range(count):
        length = parts.send(k, codes[2], i)
        total += length
        _allow(0 <= length <= _MAX_TEXT and total <= _MAX_TOTAL)
        n = parts.send(k, codes[3], i, buf)
        _allow(0 <= n <= length and n == len(buf.value.encode('utf-16-le')) // 2 and _safe(buf.value))
        items.append(buf.value)
    if codes == COMBO:
        _allow(not parts.send(k, 0x157))
        if style & 3 != 3:
            _allow(_text(k) == (items[selected] if selected >= 0 else ''))
    ui.require(parts.send(k, codes[0]) == count and parts.send(k, codes[1]) == selected,
               'Options changed during read')
    return selected, items


def _info(h, k, ident):
    cls, parent, _, style = ident
    _ordinary(h)
    kind, state, options = 'other', None, []
    editable = bool(ui.enabled(k, h))
    if cls in ('TEdit', 'TFloatEdit'):
        _allow(not style & (0x4 | 0x20 | 0x800) and not parts.send(k, 0xD2))
        _allow(ui.caption(parent, 1) not in _CHOICES)
        kind, state = 'text', _text(k)
        _allow(cls == 'TEdit' or not state or _NUMBER.fullmatch(state.strip()))
    elif cls in _CHOICES:
        kind = 'choice' if _CHOICES[cls] == COMBO else 'list'
        state, options = _choices(k, _CHOICES[cls], style)
        editable = editable and state >= 0 and len(options) >= 2
    elif cls.lower() in _BUTTONS or (cls == 'Button' and style & 15 in (0, 1)):
        kind, editable = 'button', False
    elif cls in ('Button', 'TCheckBox', 'TRadioButton', 'TGroupButton'):
        button = style & 15
        if cls in ('Button', 'TCheckBox') and button in (2, 3, 5, 6):
            kind = 'check'
        elif cls in ('Button', 'TRadioButton', 'TGroupButton') and button in (4, 9):
            kind = 'radio'
        else:
            raise _Excluded()
        _allow(_safe(ui.caption(k)))
        state = parts.send(k, 0xF0)
        _allow(state in (0, 1, 2))
        editable = editable and state != 2 and button != 6
    else:
        editable = False
    return dict(type=kind, state=state, options=options, editable=editable)


def describe(h, k):
    """Read one ordinary field. Opaque fields have no value and cannot be changed."""
    ident = _identity(h, k)
    try:
        info = _info(h, k, ident)
    except (_Excluded, UnicodeError):
        info = dict(type='other', state=None, options=[], editable=False)
    ui.require(_identity(h, k) == ident, 'Field changed during read')
    return info


def change(h, k, old, new, guard):
    """Change one field and return its verified description. Never auto-accept a form."""
    ui.require(callable(guard) and guard() is not False, 'Field guard rejected')
    ident = _identity(h, k)
    cls, parent, cid, style = ident

    def verify():
        ui.require(guard() is not False and _identity(h, k) == ident and ui.enabled(k, h),
                   'Field changed or disabled')

    before = describe(h, k)
    kind, state = before['type'], before['state']
    if isinstance(old, dict):
        ui.require(all(old.get(key) == value for key, value in before.items()), 'Stale field description')
        old = old['state']
    ui.require(before['editable'] and type(old) is type(state) and old == state
               and type(new) is type(state), 'Field not editable or unexpected value')
    if kind == 'text':
        ui.require(_safe(new) and (cls != 'TFloatEdit' or not new or _NUMBER.fullmatch(new.strip()))
                   and (not style & 0x2000 or not new or re.fullmatch('[0-9]+', new)),
                   'Unsupported field text')
        # WM_SETTEXT can ignore the UI length limit. Both directions must fit.
        limit = parts.send(k, 0xD5)  # EM_GETLIMITTEXT
        ui.require(0 < limit and all(len(v.encode('utf-16-le')) <= 2*limit for v in (state, new)),
                   'Text exceeds field limit')
    elif kind in ('choice', 'list'):
        ui.require(0 <= new < len(before['options']), 'Invalid option index')
    else:
        ui.require(kind in ('check', 'radio') and new in (0, 1) and
                   (kind != 'radio' or new == 1), 'Reselect the original radio sibling to restore')
    verify()
    if new == state:
        return before
    ui.require(describe(h, k) == before, 'Field changed before edit')
    verify()
    if kind == 'text':
        ui.require(parts.send(k, 12, 0, c.c_wchar_p(new)) == 1, 'Text rejected')
    elif kind in ('choice', 'list'):
        codes = _CHOICES[cls]
        ui.require(parts.send(k, codes[4], new) == new, 'Selection rejected')
        verify()
        ui.require(describe(h, k) == dict(before, state=new), 'Selection changed before notification')
        verify()
        parts.send(parent, 0x111, (1 << 16) | (cid & 0xffff), k)
    else:
        parts.send(k, 0xF5)  # BM_CLICK on a verified check or radio only.
    time.sleep(.08)
    verify()
    after = describe(h, k)
    verify()
    ui.require(after == dict(before, state=new), 'Field readback mismatch')
    return after
