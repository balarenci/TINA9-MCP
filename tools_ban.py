"""Recognize only a selected *.BAN open-file filter on the new Backannotate form.

The caller checks that this form was newly opened by the exact command.
No filename, file list, dialog title, or list of alternative filters is read.
"""
import re

import dialog_ops as dialog
import winui as ui

_TYPE_ID = 0x470  # cmb1. cmb13 (1148) is the filename field and is excluded.
_BUTTONS = {'button', 'tbutton', 'tbitbtn', 'tapbitbtn'}
_OPEN = {'open', '打开', '開啟'}
_CANCEL = {'cancel', '取消'}
_FILTER = re.compile(r'(?:[^*?();|:/\\\r\n]*\(\s*(\*\.[a-zA-Z]{1,6})\s*\)|(\*\.[a-zA-Z]{1,6}))')


def _modal(h, w):
    u = ui.u
    if not (h and w and h != w and w == getattr(ui, 'editor', None)
            and ui.pid(h) == ui.pid(w) == getattr(ui, 'process', None) and ui.pid(w) > 0
            and ui.caption(h, 1) == '#32770' and ui.caption(w, 1) == 'TSchematicEditor'
            and ui.visible(h) and ui.visible(w) and u.GetForegroundWindow() == h
            and u.IsWindowEnabled(h) and not u.IsIconic(h) and not u.IsWindowEnabled(w)):
        return None
    owner = u.GetWindow(h, 4)
    if owner == w or (owner and owner == u.GetWindow(w, 4)
                      and ui.pid(owner) == ui.process and ui.caption(owner, 1) == 'TApplication'):
        return owner
    return None


def _controls(h):
    u = ui.u
    opens, cancels, filters = [], [], []
    for k in ui.children(h):
        cls = ui.caption(k, 1).lower()
        if cls == 'combobox':
            parent = u.GetParent(k)
            ident = u.GetDlgCtrlID(k)
            wrapper = parent and ui.caption(parent, 1) == 'ComboBoxEx32'
            if wrapper:
                if (ident in (-1, 0, 1, _TYPE_ID) and ui.pid(parent) == ui.process
                        and u.GetDlgCtrlID(parent) == _TYPE_ID):
                    filters.append(k)
            elif ident == _TYPE_ID:
                filters.append(k)
        elif cls in _BUTTONS:
            if cls == 'button' and u.GetWindowLongW(k, -16) & 15 not in (0, 1, 12, 13):
                continue
            label = ui.clean(ui.caption(k).strip()).casefold()
            if label in _OPEN:
                opens.append(k)
            if label in _CANCEL:
                cancels.append(k)
    if len(opens) != 1 or len(cancels) != 1 or not ui.enabled(cancels[0], h):
        return None, 'open_cancel_not_unique'
    if len(filters) != 1 or not ui.enabled(filters[0], h):
        return None, 'file_type_not_unique'
    return (opens[0], cancels[0], filters[0]), ''


def _failure(reason):
    return dict(matched=False, reason=reason)


def inspect_ban(h, w):
    """Return a fixed verdict and, when safe, just one normalized filter suffix."""
    try:
        owner = _modal(h, w)
        if not owner:
            return _failure('unexpected_modal')
        controls, reason = _controls(h)
        if reason:
            return _failure(reason)
        k = controls[2]
        identity = dialog._identity(h, k)
        # Do not query editable or owner-drawn non-string fields.
        if identity[0] != 'ComboBox' or identity[3] & 3 != 3:
            return _failure('unsupported_file_type')
        if (_modal(h, w) != owner or _controls(h)[0] != controls
                or dialog._identity(h, k) != identity):
            return _failure('dialog_changed')
        selection = dialog._choice(k, dialog.COMBO, identity[3])
        if selection['index'] < 0:
            return _failure('no_file_type_selected')
        if (_modal(h, w) != owner or _controls(h)[0] != controls
                or dialog._identity(h, k) != identity
                or dialog._choice(k, dialog.COMBO, identity[3]) != selection
                or _modal(h, w) != owner or _controls(h)[0] != controls
                or dialog._identity(h, k) != identity):
            return _failure('dialog_changed')
        match = _FILTER.fullmatch(selection['label'].strip())
        if not match:
            return _failure('unrecognized_filter')
        suffix = (match[1] or match[2]).upper()
        good = suffix == '*.BAN'
        return dict(matched=good, reason='ban_filter' if good else 'other_filter',
                    filter=suffix, control_id=_TYPE_ID, index=selection['index'])
    except (OSError, RuntimeError, ValueError):
        # A timeout or permission error cannot establish the file type.
        return _failure('control_read_failed')
