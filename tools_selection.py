"""Probe Select All on specifically identified, empty test buffers only."""
import ctypes as c
import parts
import time
import tools_special
import tools_submenu as menus
import winui as ui

_TITLES = {'interpreter': 'Interpreter-<noname.ipr>',
           'netlist_editor': '<noname.cir> - Netlist Editor'}
_SAMPLE = '   '  # spaces only. Never run the interpreter or submit a file.

def probe(key, h, guard):
    ui.require(key in _TITLES and tools_special._test_copy(ui.editor),
               'Select All probe requires a disposable R1 fixture')
    guard()
    stamp = menus._identity(key, h)
    ui.require(stamp[2].strip() == _TITLES[key], 'Not the original unnamed editor')
    children = menus.inspect._safe_children(h)
    k = parts.unique([x for x, cls in children.items() if cls in ('TMemo','TEdit')])
    def send(m, a=0, b=0):
        guard()
        ui.require(menus._identity(key,h)==stamp and ui.pid(k)==ui.process
                   and ui.caption(k,1)=='TMemo' and ui.u.IsChild(h,k) and ui.enabled(k,h)
                   and ui.visible(k) and not (ui.u.GetWindowLongW(k,-16) & 0x820)
                   and ui.u.GetForegroundWindow()==h, 'Editor changed during Select All test')
        return parts.send(k,m,a,b)
    def pristine():
        return send(14)==0 and send(0xb8)==0 and send(0xc6)==0 and send(0xb0)==0
    def unchanged():
        buf=c.create_unicode_buffer(8)
        return (send(14)==len(_SAMPLE) and send(0xb8)==0 and send(0xc6)==0
                and send(13,8,buf)==len(_SAMPLE) and buf.value==_SAMPLE)
    ui.require(pristine() and tools_special._test_copy(ui.editor) and pristine(),
               'Editor has content, unsaved changes or undo history')
    expected=3
    indirect=False
    ui.require(send(12,0,c.c_wchar_p(_SAMPLE)), 'Editor did not accept test spaces')
    try:
        ui.require(unchanged(), 'Test spaces were not read back')
        def bounds():
            # Delphi via WOW64 can return a length in the packed result. Prefer
            # the two independent output parameters of the native EM_GETSEL.
            lo,hi=c.c_uint(0xffffffff),c.c_uint(0xffffffff)
            raw=send(0xb0,c.byref(lo),c.byref(hi))
            if lo.value<=hi.value<=len(_SAMPLE):return lo.value,hi.value
            return raw & 0xffff,(raw>>16)&0xffff
        def read_spaces():
            buf=c.create_unicode_buffer(8)
            size=send(14)
            ui.require(1<=size<=4 and send(13,8,buf)==size and buf.value==' '*size
                       and send(0xc6)==0,'Unexpected test buffer')
            return size
        full=(0,len(_SAMPLE))
        initial=bounds()
        if initial==full:
            send(0xb1,len(_SAMPLE),len(_SAMPLE))
            time.sleep(.08)
            initial=bounds()
        indirect=not 0<=initial[0]<=initial[1]<=len(_SAMPLE)
        if indirect:
            # Demonstrate an insertion at a collapsed caret, then repeat on an
            # identical buffer after the single menu action. No clipboard/Undo.
            send(0xb1,1,1)
            ui.require(unchanged(),'Test field changed before calibration')
            send(0xc2,0,c.c_wchar_p(' '))
            expected=read_spaces()
            ui.require(expected==4,'Could not establish a collapsed selection')
            ui.require(read_spaces()==4 and send(12,0,c.c_wchar_p(_SAMPLE)),'Calibration reset failed')
            expected=3
            send(0xb1,1,1)
            initial=bounds()
        ui.require(unchanged(), 'Selection test field changed')
        if initial==full:
            result=dict(status='unverified',verified=False,posted=False,effect='already_selected')
            selected=False
        else:
            result=menus.invoke(key,h,'Edit/Select All',guard)
            if indirect:
                ui.require(result.get('posted') and not result.get('opened')
                           and unchanged(),'Unconfirmed selection action')
                last=bounds()
                send(0xc2,0,c.c_wchar_p(' '))
                expected=read_spaces()
                selected=expected==1
                result.update(test_lengths=[4,expected],initial_range=initial,final_range=last)
            else:
                result.update(initial_range=initial,final_range=bounds())
                selected=(result.get('posted') and not result.get('opened')
                          and initial!=full and result['final_range']==full and bounds()==full)
        if selected:result['effect']='all_selected'
    finally:
        # Never erase an unexpected buffer, even after a focus or application error.
        ui.require(tools_special._test_copy(ui.editor) and (read_spaces()==expected if indirect and expected!=3 else unchanged()),
                   'Buffer changed externally, not restored')
        ui.require(send(12,0,c.c_wchar_p('')) and pristine(), 'Empty buffer not restored')
    result.update(verified=selected, restored=True, evidence='replacement_length_and_blank_readback' if indirect else 'selection_range_and_blank_readback',
                  status='verified' if selected else 'unverified')
    return result
