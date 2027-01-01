"""Finite nonempty TFC regression. No user filenames, compilation or circuit save."""
import ctypes as c
import os
from pathlib import Path
import re
import tempfile
import time

import dialog_ops as dialog
import parts
import tools_macro_export as files
import tools_ops as ops
import tools_picture
import tools_special as special
import tools_submenu as menus
import winui as ui

require=ui.require
SAMPLE='36cf13f37682ef0c5042118490446f08557855777b09b4d9386b3a673e71a822'
OPEN='File/Open Flowchart'
IMAGE='File/Save Flowchart Picture As...'
FEATURE='special:flowchart_picture'

def _input():
    root=Path(os.environ.get('TINA9_WORKSPACE',''))
    m=files._RUN.fullmatch(root.name)
    require(m and special._test_copy(ui.editor) and special._fixed_drive(root.anchor),
            'Expected the disposable R1 sheet')
    sample=root/('FC'+m[1]+'.TFC')
    stamp=files._directory(root),files._read(sample)
    require(stamp[1][1]==SAMPLE and len(str(sample))<220,'Wrong TFC test copy')
    return sample,stamp

def _title(title,sample=None):
    match=re.fullmatch(r'TINA FlowChart Editor\s*-\s*(?:<\s*([^<>]+?)\s*>|([^<>]+))',title.strip(),re.I)
    if not match:return False
    label=(match[1] or match[2]).strip().casefold()
    return label=='noname' if sample is None else label in {
        sample.name.casefold(),sample.stem.casefold(),str(sample).casefold()}

def available(h):
    if not os.environ.get('TINA9_WORKSPACE') or not _title(ui.caption(h)):return False
    try:_input()
    except (RuntimeError,OSError,ValueError):return False
    return True

def _command(h,path):
    rows=list(ui.actions(h))
    ident=parts.unique([i for label,i,_,enabled,allowed in rows
                        if label==path and enabled and allowed])
    require(type(ident) is int and 0<ident<65536 and sum(r[1]==ident for r in rows)==1
            and not ui.u.GetMenuState(ui.u.GetMenu(h),ident,0)&11,'Unavailable flowchart command')
    return ident

def _filter(k):
    choice=dialog._choice(k,dialog.COMBO,ui.u.GetWindowLongW(k,-16))
    require(0<=choice['index']<choice['total']<=64,'Unexpected filter state')
    mask=choice['label'].strip()
    suffix=special._suffix(mask)
    if not suffix and re.fullmatch(r'[^;*?()]{1,72}\s*\(\s*\*\.(?:bmp|tfc)\s*\)',mask,re.I):
        suffix=re.search(r'\*\.\w+',mask)[0].upper()
    return suffix

def _empty(folder,identifier):
    require(files._directory(folder)==identifier and not any(folder.iterdir()),
            'Picture folder is no longer empty')

def invoke(h,guard,execute=False):
    guard()
    source=_input()
    sample=source[0]
    editor,pid=ui.editor,ui.process
    title=ui.caption(editor)
    initial=ops._fingerprint(h)
    require(initial[0]==pid and initial[1]=='TFlowChartMainForm' and _title(initial[2])
            and ops._cleanup(h,initial[1],initial[5],True)==('close_view',h),
            'Expected the original empty flowchart')
    def guard_sheet():
        require(ui.editor==editor and ui.pid(editor)==ui.pid(h)==pid and ui.caption(editor)==title
                and ui.caption(h,1)==initial[1] and ui.u.GetWindow(h,4)==initial[3]
                and _input()==source,'TFC source or window changed')
    def front(loaded):
        guard_sheet()
        require(ops._top()=={editor,h} and ui.u.GetForegroundWindow()==h and ui.u.IsWindowEnabled(h)
                and _title(ui.caption(h),sample if loaded else None),'Unexpected flowchart title or focus')
        if not loaded:guard()
    front(False)
    _command(h,OPEN)
    if not execute:
        return dict(preview=True,posted=False,verified=False,fixture='dc_converter_copy',
                    output='FlowPicture.bmp or FlowPicture.jpg',overwrite=False)
    result=dict(posted=False,verified=False,submitted=False,closed=False,editor_restored=False,
                effect='picture_unverified',loaded=False)
    folder=Path(tempfile.mkdtemp(prefix='picture_',dir=sample.parent))
    ident=files._directory(folder)
    target=folder/'FlowPicture.bmp'
    require(len(str(target))<240,'Picture path too long')
    for saving,path,dest in ((False,OPEN,sample),(True,IMAGE,target)):
        front(saving)
        ident_cmd=_command(h,path)
        front(saving)
        require(_command(h,path)==ident_cmd,'Flowchart menu changed')
        ui.post(h,273,ident_cmd)
        result['posted']=True
        def picker():
            fg=ui.u.GetForegroundWindow()
            if not fg or fg==h or ui.pid(fg)!=pid:return None
            if ops._top()!={editor,h,fg} or ui.u.IsWindowEnabled(h):return None
            return fg
        ui.wait(picker,'No flowchart chooser',4)
        w=picker()
        time.sleep(.45)
        guard_sheet()
        require(picker()==w and w,'TFC dialog changed')
        layout=menus._file_controls(h,w,None)
        if not layout and saving:
            # A known resource error is a failed export even if the error is dismissed.
            import tools_inside
            stamp=ops._fingerprint(w)
            notice,button=tools_inside._child_action(h,w,stamp,IMAGE)
            if (button and notice and notice['code']=='flowchart_out_of_resources' and picker()==w
                    and ops._fingerprint(w)==stamp and tools_inside._child_action(h,w,stamp,IMAGE)==(notice,button)):
                ui.post(button,245)
                result.update(effect=notice['code'],notice=notice)
                break
        require(layout,'Unrecognized flowchart file window')
        cancel,(primary,label),_,edit,combo,_=layout
        def confirm_form():
            guard_sheet()
            require(picker()==w and menus._file_controls(h,w,None)==layout
                    and _title(ui.caption(h),sample if saving else None),
                    'Original file window changed')
            _empty(folder,ident)
        confirm_form()
        ext='*.BMP' if saving else '*.TFC'
        mask=_filter(combo)
        result['picture_filter' if saving else 'input_filter']=mask
        if saving and mask=='*.JPG':
            ext=mask
            dest=target=folder/'FlowPicture.jpg'
        initial_text=dialog._text(edit).strip().casefold()
        acceptable={'',ext.casefold(),'noname','noname'+ext[1:].lower()}
        if saving:
            acceptable.update({sample.stem.lower(),sample.name.lower(),sample.stem.lower()+ext[1:].lower(),
                               str(sample.with_suffix(ext[1:])).lower()})
            if re.fullmatch(r'[a-z0-9_ ()-]{1,64}(?:[.](?:bmp|jpg|tfc))?',initial_text):
                acceptable.add(initial_text)
        role=('save','save as','保存','另存为','export','导出') if saving else ('open','打开','開啟')
        if mask!=ext or label not in role or initial_text not in acceptable:
            confirm_form()
            require(ui.enabled(cancel,w),'Cancel disabled')
            ui.post(cancel,245)
            result['effect']='unexpected_picker_configuration'
            break
        confirm_form()
        require(dialog._text(edit).strip().casefold()==initial_text,'File field changed')
        require(parts.send(edit,12,0,c.c_wchar_p(str(dest))),'Filename not accepted')
        time.sleep(.2)
        confirm_form()
        require(_filter(combo)==ext and ui.enabled(primary,w) and dialog._text(edit)==str(dest)
                and ui.u.GetForegroundWindow()==w,'Flowchart filename not confirmed')
        ui.post(primary,245)
        if saving:result['submitted']=True
        ui.wait(lambda:not ui.visible(w) and ui.u.GetForegroundWindow()==h and ui.u.IsWindowEnabled(h),
                'Unexpected secondary confirmation; no further click',5)
        time.sleep(.25)
        front(True)
        result['loaded']=True
        if saving:
            try:
                read=tools_picture.read_jpeg if target.suffix=='.jpg' else tools_picture.read_picture
                result.update(read(folder,ident,target))
                result['effect']='picture_readback'
            except (OSError,ValueError,RuntimeError) as exc:
                result['detail']=type(exc).__name__
    ui.wait(lambda:ui.u.GetForegroundWindow()==h and ui.u.IsWindowEnabled(h),'Flowchart remains blocked',4)
    front(result['loaded'])
    current=ops._fingerprint(h)
    require(ops._cleanup(h,current[1],current[5],True)==('close_view',h),'Unexpected close action')
    front(result['loaded'])
    require(ops._fingerprint(h)==current,'Flowchart changed before close')
    ui.post(h,16)
    ui.wait(lambda:not ui.visible(h) and ops._top()=={editor} and ui.u.GetForegroundWindow()==editor
            and ui.u.IsWindowEnabled(editor),'Review flowchart close prompt',5)
    require(ui.pid(editor)==pid and ui.caption(editor)==title and _input()==source,'Original sheet changed')
    result.update(closed=True,editor_restored=True,restored=True,
                  verified=result['effect']=='picture_readback')
    return result
