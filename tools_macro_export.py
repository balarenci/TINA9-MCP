"""Export the known RESISTOR-DIP8 fixture through a single validated Tools ticket.

The caller must bind guard to a fresh export_macro ticket. The module accepts
neither a filename nor a destination from the caller. It never confirms a second
dialog or saves the schematic. Verification covers file creation and readback,
not a subsequent import or circuit simulation.
"""
import ctypes
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import time

import dialog_ops as dialog
import parts
import tools_special as special
import winui as ui

require=ui.require
PACK_SHA='8633458e87fd086bcfdbc659f19657eb45b08d43042e4f35dc671f0f43494b97'
_RUN=re.compile(r'InsideRun_\d{8}_\d{6}_([a-z0-9_]{8})',re.ASCII)
_MAX_BYTES=16*1024*1024


def _directory(path):
    """Do not traverse a symlink, junction or other reparse point."""
    for p in (*reversed(path.parents),path):
        s=p.lstat()
        require(stat.S_ISDIR(s.st_mode) and not s.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT,
                'Unsafe export directory')
    return s.st_dev,s.st_ino


def _file_info(path):
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1
            and not s.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT,
            'Unexpected file type or link')
    require(0<s.st_size<=_MAX_BYTES,'Empty or oversized fixture or macro')
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns


def _read(path):
    info=_file_info(path)
    with path.open('rb') as stream:
        s=os.fstat(stream.fileno())
        require((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns)==info and s.st_nlink==1,
                'Unexpected open file identity')
        digest=hashlib.file_digest(stream,'sha256').hexdigest()
    require(_file_info(path)==info,'File changed during readback')
    return info,digest


def _input(editor):
    root=Path(os.environ.get('TINA9_WORKSPACE',''))
    m=_RUN.fullmatch(root.name)
    require(m and root.is_absolute() and re.fullmatch(r'[a-zA-Z]:',root.drive)
            and '..' not in root.parts and special._fixed_drive(root.anchor),'Expected a local InsideRun workspace')
    stem='InsidePack_'+m[1]
    title=ui.caption(editor)
    require(ui.pid(editor)==ui.process and editor==ui.editor and ui.visible(editor)
            and ui.caption(editor,1)=='TSchematicEditor'
            and title in (stem+' - Schematic Editor',stem+'.TSC - Schematic Editor'),
            'Expected the current unmodified InsidePack test sheet')
    directory=_directory(root)
    info,digest=_read(root/(stem+'.TSC'))
    require(digest==PACK_SHA,'InsidePack fixture digest mismatch')
    return root,directory,info,title,ui.process


def _dialog(h,editor,guard):
    require(guard() is not False,'Stale export ticket')
    stamp=_input(editor)
    title=ui.caption(h)
    require(re.search(r'\b(?:export|save)\s+macro\b',title,re.I),'Unexpected macro export title')
    layout,choice=special._initial('export_macro',h,editor)
    require(choice[2]=='*.TSM' and layout[3] and ui.pid(layout[5])==ui.process
            and ui.u.IsChild(h,layout[5]),'Expected macro filename and Save controls')
    require(guard() is not False,'Stale export ticket')
    return stamp,title,layout,choice


def _empty_target(root,folder,folder_id,path):
    require(folder.parent==root and path.parent==folder and path.suffix=='.TSM'
            and _directory(folder)==folder_id,'Export directory changed')
    require(not any(folder.iterdir()),'Unexpected file in exclusive export directory')
    try:path.lstat()
    except FileNotFoundError:return
    raise RuntimeError('Macro export target already exists')


def _output(root,folder,folder_id,path):
    require(path.parent==folder and folder.parent==root and _directory(folder)==folder_id,
            'Export directory changed')
    children=list(folder.iterdir())
    require(children==[path] and path.suffix=='.TSM','Unexpected macro output set')
    return _read(path)


def _returned(editor,h,stamp):
    return (not ui.u.IsWindowVisible(h) and ui.u.GetForegroundWindow()==editor
            and ui.u.IsWindowEnabled(editor) and _input(editor)==stamp)


def _finish(h,editor,stamp,path,folder_id):
    result=dict(name='macro_export',posted=True,submitted=True,verified=False,restored=False,
                closed=False,editor_restored=False,file=str(path),effect='export_unverified')
    try:
        end=time.monotonic()+8
        while time.monotonic()<end:
            fg=ui.u.GetForegroundWindow()
            if fg and fg not in (editor,h):
                result['reason']='Another window became active. No confirmation was sent.'
                return result
            if _returned(editor,h,stamp):
                result.update(closed=True,editor_restored=True,restored=True)
                if path.exists():break
            time.sleep(.10)
        else:
            result['reason']='Save dialog still open or no new file observed'
            return result
        first=_output(stamp[0],path.parent,folder_id,path)
        time.sleep(.25)
        require(_returned(editor,h,stamp),'Editor changed after save')
        second=_output(stamp[0],path.parent,folder_id,path)
        require(first==second,'Macro file not stable between reads')
        require(_returned(editor,h,stamp),'Fixture changed after readback')
        info,digest=second
        result.update(verified=True,effect='macro_export_readback',bytes=info[2],sha256=digest,
                      evidence=dict(filter='*.TSM',input_unchanged=True,readbacks=2,
                                    bytes=info[2],sha256=digest,import_verified=False))
    except (RuntimeError,OSError,ValueError) as exc:
        result['reason']='Post-save verification stopped: '+type(exc).__name__
    return result


def export(h,editor,guard,execute=False):
    """Preview or submit one export. Never supply a filename, open a path or retry Save."""
    require(type(execute) is bool,'execute must be a boolean')
    context=_dialog(h,editor,guard)
    stamp,_,layout,choice=context
    root=stamp[0]
    field,save=layout[3],layout[5]
    require(len(str(root))+48<250,'Workspace path too long for this TINA version')
    if not execute:
        return dict(name='macro_export',preview=True,posted=False,submitted=False,
                    verified=False,filter=choice[2],overwrite=False,exclusive_folder=True)
    original=dialog._text(field)
    require(special._restorable(original,'TSM'),
            'Unexpected preselected path, refusing to change the filename')
    require(_dialog(h,editor,guard)==context,'Macro form changed')
    folder=Path(tempfile.mkdtemp(prefix='macro_',dir=root))
    folder_id=_directory(folder)
    path=folder/'InsidePack.TSM'
    target=str(path)
    def check_form():
        require(_dialog(h,editor,guard)==context,'Macro form or test sheet changed')
        _empty_target(root,folder,folder_id,path)
    check_form()
    require(dialog._text(field)==original,'Operator changed the filename')
    require(parts.send(field,12,0,ctypes.c_wchar_p(target)),'Filename not accepted')
    time.sleep(.18)
    check_form()
    require(dialog._text(field)==target and ui.enabled(save,h),'Macro export filename was not confirmed')
    check_form()
    _empty_target(root,folder,folder_id,path)
    require(guard() is not False and dialog._text(field)==target and ui.enabled(save,h)
            and ui.u.GetForegroundWindow()==h,'Macro target or Save button changed')
    ui.post(save,245)
    return _finish(h,editor,stamp,path,folder_id)
