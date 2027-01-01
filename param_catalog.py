"""Select a named item in an already-open TINA 9 Catalog Editor.

The caller verifies the enclosing property dialog and owns both modal
dialogs. This helper never confirms, cancels or edits catalog definitions.
"""
import json
from pathlib import Path

import lab as L
import parts
import picker
import winui as ui
from param_choice import _options, _point, _text

u = ui.u
LB_GETCURSEL = 0x188
LB_GETCOUNT = 0x18B
CB_GETCURSEL = 0x147
CB_GETDROPPEDSTATE = 0x157


def _state(d):
    L.guard(d)
    ui.require(ui.process and ui.pid(d) == ui.process and ui.visible(d)
               and u.IsWindowEnabled(d) and ui.caption(d, 1) in ('TCatalogEditorDlg', 'TTlrCatalogEditorDlg')
               and ui.caption(d) == 'Catalog Editor', 'Unexpected catalog dialog')
    children = ui.children(d)

    def one(cls, name=None):
        matches = [k for k in children if ui.caption(k, 1) == cls and
                   (name is None or ui.clean(ui.caption(k)).lower() == name)]
        ui.require(len(matches) == 1, 'Expected one catalog ' + (name or cls))
        k = matches[0]
        ui.require(u.IsChild(d, k) and ui.pid(k) == ui.process and ui.visible(k)
                   and u.IsWindowEnabled(k), 'Catalog control disabled or detached')
        return k

    z=one('TListBox')
    extra=()
    if ui.caption(d,1)=='TTlrCatalogEditorDlg':
        combos=sorted((k for k in children if ui.caption(k,1)=='TComboBox'),key=lambda k:L.rect(k)[1])
        ui.require(len(combos)==2,'Expected library and model lists')
        lib,combo=combos
        for box in combos:
            ui.require(u.IsChild(d,box) and ui.pid(box)==ui.process and ui.visible(box) and u.IsWindowEnabled(box),'Invalid library or model control')
        extra=(lib,parts.send(lib,CB_GETCURSEL))
        ui.require(extra[1]>=0 and parts.send(lib,CB_GETDROPPEDSTATE)==0,'Library selector unset or open')
    else:combo=one('TComboBox')
    ok, cancel = one('TBitBtn', 'ok'), one('TBitBtn', 'cancel')
    # LBS_MULTIPLESEL, LBS_EXTENDEDSEL, LBS_NODATA and LBS_NOSEL.
    ui.require(not u.GetWindowLongW(z, -16) & (0x8 | 0x800 | 0x2000 | 0x4000),
               'Unsupported catalog list style')
    model = parts.send(combo, CB_GETCURSEL)
    ui.require(model >= 0 and parts.send(combo, CB_GETDROPPEDSTATE) == 0,
               'Model selector unset or open')
    return z, L.rect(z), combo, model, ok, cancel, u.GetWindow(d, 4), extra


def select(d, old, new, out):
    """Return (success, reason) after one exact single-click selection."""
    out = Path(out)
    data = dict(current=old, target=new)

    def log(stage):
        data['stage'] = stage
        (out / 'catalog.json').write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    try:
        out.mkdir(exist_ok=True, parents=True)
        state = _state(d)
        z = state[0]
        options = _options(z)
        initial = parts.send(z, LB_GETCURSEL)
        data.update(options=options, index_before=initial, model_index=state[3],
                    before=options[initial] if 0 <= initial < len(options) else None)
        log('inspected')
        ui.require(_state(d) == state, 'Catalog changed during inspection')
        picker.shot(d, out / 'catalog.png')
        ui.require(isinstance(old, str) and old.strip() and isinstance(new, str)
                   and new.strip() and old != new, 'Expected two distinct catalog names')
        ui.require(data['before'] == old and options.count(old) == 1,
                   'Current catalog selection differs or is ambiguous')
        ui.require(options.count(new) == 1, 'Catalog target missing or ambiguous')
        target = options.index(new)
        data['index_target'] = target

        def verify(index, name):
            ui.require(_state(d) == state, 'Catalog controls or model changed')
            ui.require(parts.send(z, LB_GETCOUNT) == len(options)
                       and parts.send(z, LB_GETCURSEL) == index
                       and _text(z, index) == name, 'Catalog selection mismatch')

        verify(initial, old)
        point = _point(z, target)
        verify(initial, old)
        ui.require(_options(z) == options and _text(z, target) == new,
                   'Catalog options changed before click')
        data.update(point=point)
        log('verified')
        verify(initial, old)
        L.click(d, z, *point)
        ui.require(_state(d) == state, 'Catalog changed after selection')
        actual = parts.send(z, LB_GETCURSEL)
        data.update(index_after=actual, readback=_text(z, actual)
                    if 0 <= actual < len(options) else None)
        picker.shot(d, out / 'catalog_selected.png')
        ui.require(actual == target and data['readback'] == new and _options(z) == options,
                   'Catalog did not select the exact target')
        verify(target, new)
        log('selected')
        return True, 'Exact catalog selection verified'
    except (RuntimeError, OSError) as exc:
        data['error'] = str(exc)
        try:
            log('failed')
        except OSError:
            pass
        return False, str(exc)


def select_pin(d,old,new,out):
    def state():
        L.guard(d)
        ui.require(ui.visible(d) and ui.pid(d)==ui.process and ui.caption(d,1)=='TFPGAPinSettings'
                   and ui.caption(d)=='FPGA Pin Setting','FPGA pin settings not verified')
        boxes=[z for z in ui.children(d) if ui.caption(z,1)=='TListBox' and u.IsWindowEnabled(z)]
        groups={ui.caption(u.GetParent(z)).strip():z for z in boxes if ui.caption(u.GetParent(z),1)=='TGroupBox'}
        ui.require(len(boxes)==3 and set(groups)=={'Pin Type Setting','Group Setting','Device Setting'},'Unexpected pin control layout')
        key=[]
        for field in ('Device Setting','Group Setting'):
            z=groups[field]
            n=parts.send(z,LB_GETCURSEL)
            ui.require(n>=0,'FPGA group not selected')
            key.append((z,n,_text(z,n)))
        ui.require(key[1][2]=='Slide switches','Wrong FPGA group')
        return groups['Pin Type Setting'],key
    try:
        z,key=state()
        names=_options(z)
        idx=parts.send(z,LB_GETCURSEL)
        (out/'pins.json').write_text(json.dumps(dict(device=key[0][2],group=key[1][2],pins=names,before=idx,target=new),indent=2),'utf8')
        ui.require(0<=idx<len(names) and names[idx]==old and names.count(new)==names.count(old)==1 and old!=new,'FPGA pin mismatch')
        i=names.index(new)
        pt=_point(z,i)
        ui.require(state()==(z,key) and _options(z)==names and parts.send(z,LB_GETCURSEL)==idx,'FPGA options changed')
        L.click(d,z,*pt)
        ui.require(state()==(z,key) and _text(z,i)==new and parts.send(z,LB_GETCURSEL)==i,'FPGA pin selection did not match')
        picker.shot(d,out/'pin_selected.png')
        return True,'FPGA selection verified'
    except (RuntimeError,OSError) as exc:return False,str(exc)
