"""Read-only match for the observed blank Design Tool close prompt. No window messages."""
import ctypes as c
import hashlib
import re
import struct
from collections import Counter

import winui as ui

u = ui.u
check = ui.require
STAMPS = {
    'TDesignToolConfDlg': (316, 100, 'ec10767caa65962cf784de5e0a9ea36744553cc5a96f75c09ab0f44de4c7b3c6'),
    # Includes the exact checked Restore component colors box and its caption.
    'TCheckBox': (228, 17, 'dea52d6155bf3fcc2f4fb7f55a7364f61da32d400bb613b4c82ef00c198befcb'),
    'TEdit': (500, 17, 'd1beec753bc02cb5a31405b3aeaf0135576e0b15c8f9e14babefc6834a2a980f'),
    'TMemo': (482, 283, '74c72510ff9e36118e2bb1006c46922412701f21f89de8aeaf407ce514c94c0f'),
    'TStringGrid': (481, 203, '49ea548075d1b4c20e234e91413fafc0d1dbfb02a8f52bba158c36a3aeed6157'),
}
_LAYOUT = Counter(TPanel=8, TGroupBox=1, TBitBtn=6, TButton=1, TEdit=1, TMemo=1, TStringGrid=1)


def _pixels(h, cls):
    w, b, expected = STAMPS[cls]
    rect = (c.c_long * 4)()
    check(u.GetClientRect(h, c.byref(rect)) and tuple(rect) == (0, 0, w, b), 'Design layout changed')
    if cls == 'TDesignToolConfDlg':
        b = 56
    g = c.WinDLL('gdi32')
    src = u.GetDC(h)
    check(src, 'No client area')
    dc = g.CreateCompatibleDC(src)
    bmp = g.CreateCompatibleBitmap(src, w, b)
    try:
        check(dc and bmp, 'Cannot inspect client area')
        old = g.SelectObject(dc, bmp)
        check(old and old != -1, 'Cannot read canvas')
        try:
            check(g.BitBlt(dc, 0, 0, w, b, src, 0, 0, 0x00CC0020), 'Canvas read failed')
        finally:
            g.SelectObject(dc, old)
        header = struct.pack('<IiiHHIIiiII', 40, w, -b, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = c.create_string_buffer(w*b*4)
        check(g.GetDIBits(dc, bmp, 0, b, buf, header, 0) == b
              and hashlib.sha256(buf.raw).hexdigest() == expected, 'Original Design Tool prompt or fields changed')
    finally:
        if bmp: g.DeleteObject(bmp)
        if dc: g.DeleteDC(dc)
        u.ReleaseDC(h, src)


def _identity(parent, editor, prompt):
    owner = u.GetWindow(editor, 4)
    windows = {owner, editor, parent, prompt}
    check(editor == ui.editor and len(windows) == 4 and owner and ui.process > 0
          and all(ui.pid(h) == ui.process for h in windows) and set(ui.top()) == windows
          and ui.caption(editor, 1) == 'TSchematicEditor'
          and re.fullmatch(r'InsideR_[a-z0-9_]{8} - Schematic Editor', ui.caption(editor))
          and ui.caption(owner, 1) == 'TApplication'
          and u.GetWindow(prompt, 4) == owner == u.GetWindow(parent, 4)
          and ui.caption(parent, 1) == 'TfrmDesignTool' and ui.caption(parent) == 'Design Tool'
          and ui.caption(prompt, 1) == 'TDesignToolConfDlg' and ui.caption(prompt) == 'Confirm'
          and not u.IsWindowEnabled(parent) and u.IsWindowEnabled(prompt)
          and u.GetForegroundWindow() == prompt and not u.IsIconic(prompt), 'Wrong design session')
    buttons = {}
    controls = {'TDesignToolConfDlg': prompt}
    stamps = []
    for h in (parent, prompt):
        children = ui.children(h)
        if h == parent:
            check(Counter(ui.caption(k, 1) for k in children) == _LAYOUT, 'Unexpected design layout')
        else:
            check(len(children) == 4, 'Unexpected prompt layout')
        for k in children:
            cls = ui.caption(k, 1)
            p = u.GetParent(k)
            check(ui.pid(k) == ui.process and u.IsWindowEnabled(k) and u.IsChild(h, k), 'Changed control')
            stamps.append((k, cls, p))
            if h == prompt:
                check(p == prompt, 'Unexpected prompt owner')
                if cls == 'TBitBtn':
                    buttons[ui.caption(k)] = k
                else:
                    check(cls == 'TCheckBox' and ui.caption(k) == 'Restore component colors', 'Unexpected checkbox')
                    controls[cls] = k
            elif cls in ('TEdit', 'TMemo', 'TStringGrid'):
                check(cls == 'TStringGrid' or not u.GetWindowLongW(k, -16) & 32, 'Protected field')
                controls[cls] = k
    check(set(buttons) == {'Yes','No','Cancel'} and controls.keys() == STAMPS.keys(), 'Changed prompt')
    return owner, ui.caption(editor), tuple(sorted(stamps)), controls, buttons


def match(parent, editor, prompt):
    """Return the No HWND only. Caller must still validate the original ticket and fixture."""
    try:
        first = _identity(parent, editor, prompt)
        for cls, k in first[3].items():
            _pixels(k, cls)
        if first == _identity(parent, editor, prompt):
            return first[4]['No']
    except (RuntimeError, OSError, ValueError):
        pass
    return None
