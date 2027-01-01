"""Bounded dialog checks for TINA 9. Never submit a file or a password form."""
import ctypes
import hashlib
import os
from pathlib import Path
import re
import stat
import time

import dialog_ops as dialog
import parts
import tools_ban as ban
import winui as ui

require=ui.require
FILES={'backannotate':'BAN','export_macro':'TSM'}
PROTECT='protect_circuit'
R1_SHA='eb4044f7cf707a34892a173a418e0478c4e629710ca6d6155ad85c4b762ed5f0'
_SAVE={'save','保存','儲存','另存为','另存新檔'}
_ALL=re.compile(r'(?:[^*?();|:/\\\r\n]*\(\s*\*\.\*\s*\)|\*\.\*)')


def _item(name,enabled=False,actionable=False,reason=''):
    return dict(name=name,enabled=bool(enabled),actionable=bool(enabled and actionable),reason=reason)


def _key(value):
    key=value.removeprefix('tina_tools_')
    require(key in FILES or key==PROTECT,'Unsupported special route')
    return key


def _test_copy(editor):
    work=os.environ.get('TINA9_WORKSPACE','')
    folder=Path(work)
    match=re.fullmatch(r'InsideRun_[0-9]{8}_[0-9]{6}_([a-z0-9_]{8})',folder.name)
    if not (match and folder.is_absolute() and '..' not in folder.parts and
            re.fullmatch('[a-zA-Z]:',folder.drive)):return False
    filename='InsideR_'+match[1]
    if ui.caption(editor) not in (filename+' - Schematic Editor',filename+'.TSC - Schematic Editor'):
        return False
    path=folder/(filename+'.TSC')
    try:
        for x in (*reversed(path.parents),path):
            info=x.lstat()
            if info.st_file_attributes&stat.FILE_ATTRIBUTE_REPARSE_POINT:return False
        if info.st_nlink!=1 or not stat.S_ISREG(info.st_mode) or info.st_size>65536:return False
        return hashlib.sha256(path.read_bytes()).hexdigest()==R1_SHA
    except OSError:return False


def _protect(h,editor):
    u=ui.u
    owner=u.GetWindow(h,4)
    require(h and h!=editor and editor==ui.editor and ui.pid(h)==ui.pid(editor)==ui.process
            and ui.process>0 and ui.caption(editor,1)=='TSchematicEditor'
            and ui.caption(h,1)=='TProtectCircDlg' and ui.visible(h) and ui.visible(editor)
            and u.GetForegroundWindow()==h and u.IsWindowEnabled(h) and not u.IsIconic(h)
            and not u.IsWindowEnabled(editor) and (owner==editor or
                (owner and owner==u.GetWindow(editor,4) and ui.pid(owner)==ui.process
                 and ui.caption(owner,1)=='TApplication')),'Not the active protection form')
    require(_test_copy(editor),'Only the dedicated new R1 test copy is allowed')
    # Only query classes for password controls, never their text, length or state.
    classes=[(k,ui.caption(k,1)) for k in ui.children(h)]
    require(sorted(cls for _,cls in classes)==sorted(['TCheckBox','TEdit','TEdit']+['TBitBtn']*3),
            'Unexpected protection form layout')
    k=next(k for k,cls in classes if cls=='TCheckBox')
    identity=dialog._identity(h,k)
    require(identity[0]=='TCheckBox','Expected fault option')
    text=' '.join(ui.clean(dialog._text(k)).lower().split())
    known=(bool(re.search(r'\bfault(?:s|y)?\b',text)) and
           bool(re.search(r'\bswitch(?:es|ing)?\b|\btoggl(?:e|ing)\b',text))
           and not re.search(r'password|remember|permanent|default|global|files|other|all circuits',text))
    state=parts.send(k,0xf0)
    require(state in (0,1),'Not a binary option')
    return (owner,tuple(classes),k,identity,text),state,bool(ui.enabled(k,h)),known


def _filename_edit(h,k):
    """Accept only edt1 / cmb13. Never use an arbitrary search or path edit."""
    u=ui.u
    node=k
    ids=[]
    for _ in range(4):
        if node==h:break
        if ui.pid(node)!=ui.process or not u.IsChild(h,node):return False
        if node!=k and ui.caption(node,1) not in ('ComboBox','ComboBoxEx32'):break
        ids.append(u.GetDlgCtrlID(node))
        node=u.GetParent(node)
    return bool(ids and (ids[0]==1152 or 1148 in ids) and
                all(x in (-1,0,1,1001,1148,1152) for x in ids))


def _file(h,editor,key):
    owner=ban._modal(h,editor)
    require(owner,'Not the active file dialog')
    accept=ban._OPEN if key=='backannotate' else _SAVE
    fields,filters,buttons,cancels=[],[],[],[]
    u=ui.u
    for k in ui.children(h):
        cls=ui.caption(k,1)
        if cls=='ComboBox':
            parent=u.GetParent(k)
            ident=u.GetDlgCtrlID(k)
            if parent and ui.caption(parent,1)=='ComboBoxEx32':
                if u.GetDlgCtrlID(parent)==1136 and ident in (-1,0,1,1136):filters.append(k)
            elif ident==1136:filters.append(k)
        elif cls=='Edit' and _filename_edit(h,k):fields.append(k)
        elif cls.lower() in ban._BUTTONS:
            if cls.lower()=='button' and u.GetWindowLongW(k,-16)&15 not in (0,1,12,13):continue
            text=ui.clean(ui.caption(k)).strip().casefold()
            if text in accept:buttons.append(k)
            if text in ban._CANCEL:cancels.append(k)
    require(len(filters)==len(buttons)==len(cancels)==1,'Unrecognized file dialog controls')
    combo=filters[0]
    require(ui.enabled(combo,h) and ui.enabled(cancels[0],h),'File dialog unavailable')
    identity=dialog._identity(h,combo)
    require(identity[0]=='ComboBox' and identity[3]&3==3,'Expected fixed file type list')
    field=fields[0] if len(fields)==1 else None
    field_id=dialog._identity(h,field) if field else None
    if field and (field_id[0]!='Edit' or field_id[3]&(0x20|0x800|4) or
                  not ui.enabled(field,h) or parts.send(field,0xd2)):
        field=field_id=None
    return (owner,combo,identity,field,field_id,buttons[0],cancels[0])


def _suffix(label):
    match=ban._FILTER.fullmatch(label.strip())
    if match:return (match[1] or match[2]).upper()
    if _ALL.fullmatch(label.strip()):return '*.*'
    return ''


def _choice(layout):
    choice=dialog._choice(layout[1],dialog.COMBO,layout[2][3])
    require(0<=choice['index']<choice['total']<=64,'No stable file type selection')
    return choice['index'],choice['total'],_suffix(choice['label'])


def _initial(key,h,editor):
    layout=_file(h,editor,key)
    sel=_choice(layout)
    expected='*.'+FILES[key]
    require(sel[2]==expected,'Unexpected file type')
    if key=='backannotate':
        check=ban.inspect_ban(h,editor)
        require(check.get('matched') and check.get('index')==sel[0],'Backannotate filter not verified')
    require(_file(h,editor,key)==layout and _choice(layout)==sel,'File dialog changed')
    return layout,sel


def _alternative(layout,sel):
    for i in range(sel[1]):
        if i!=sel[0] and _suffix(dialog._option(layout[1],dialog.COMBO,i))=='*.*':return i
    return None


def describe(key,h,editor):
    key=_key(key)
    if key==PROTECT:
        try:
            _,_,enabled,known=_protect(h,editor)
            reason='' if enabled and known else 'Unrecognized or disabled fault switching option'
        except (OSError,ValueError,RuntimeError):
            enabled=known=False
            reason='Requires the dedicated fresh R1 copy and the expected protection dialog'
        return dict(items=[_item('fault_switch_roundtrip',enabled,known,reason),
                           _item('password_fields',reason='Password controls are excluded'),
                           _item('apply_protection',reason='Never submit the protection form'),
                           _item('help',reason='External help is excluded'),
                           _item('cancel',reason='Use the existing close ticket')])
    layout,sel=_initial(key,h,editor)
    other=_alternative(layout,sel)
    field=layout[3]
    return dict(items=[_item('file_filter_read',True,True),
                       _item('file_filter_roundtrip',other is not None,True,
                             '' if other is not None else 'No distinct all-files choice'),
                       _item('filename_roundtrip',bool(field),True,
                             '' if field else 'No unique editable filename'),
                       _item('file_submit',ui.enabled(layout[5],h),False,'No open, import or save'),
                       _item('browse',reason='Folder navigation and file lists are excluded'),
                       _item('cancel',True,False,'Use the existing close ticket')])


def _result(name,**evidence):
    return dict(name=name,verified=True,restored=True,submitted=False,evidence=evidence)


def _roundtrip(read,write,old,trial):
    require(old!=trial and read()==old,'Initial control state changed')
    try:
        write(old,trial)
        require(read()==trial,'Test value not confirmed')
    finally:
        now=read()
        require(now in (trial,old),'External change, refusing to overwrite')
        if now==trial:write(trial,old)
        require(read()==old,'Control restoration not confirmed')


def _fixed_drive(root):
    get_type=ctypes.WinDLL('kernel32').GetDriveTypeW
    get_type.argtypes=[ctypes.c_wchar_p]
    get_type.restype=ctypes.c_uint
    return get_type(root)==3


def _restorable(text,extension):
    """Allow a local filename, a drive-qualified path, or this dialog's exact mask.

    No file is opened, enumerated or submitted. The initial text stays local.
    """
    if not text:return True
    if extension not in ('BAN','TSM') or len(text)>259:return False
    value=text.replace('/','\\')
    absolute=bool(re.match(r'^[A-Za-z]:\\',value))
    parts_=(value[3:] if absolute else value).split('\\')
    if not absolute and len(parts_)!=1:return False
    for i,segment in enumerate(parts_):
        if i==len(parts_)-1 and segment.upper()=='*.'+extension:continue
        if (not segment or segment.endswith(('.',' ')) or re.search(r'[:*?"<>|\x00-\x1f]',segment)
                or re.match(r'^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',segment,re.I)):
            return False
    return not absolute or _fixed_drive(value[:3])


def invoke(key,h,editor,name,guard):
    key=_key(key)
    guard()
    if key==PROTECT:
        require(name=='fault_switch_roundtrip','Unsupported protection action')
        stamp,old,enabled,known=_protect(h,editor)
        require(enabled and known,'No enabled, recognized fault switch')
        def state():
            guard()
            ident,checked,on,supported=_protect(h,editor)
            require(ident==stamp and on and supported,'Protection option changed')
            return checked
        def toggle(before,after):
            require(state()==before,'Option changed before toggle')
            parts.send(stamp[2],0xf5)
            time.sleep(.14)
        _roundtrip(state,toggle,old,1-old)
        return _result(name,states=[old,1-old,old],password_accessed=False)
    require(name in ('file_filter_read','file_filter_roundtrip','filename_roundtrip'),
            'Unsupported file action')
    layout,sel=_initial(key,h,editor)
    def current():
        guard()
        require(_file(h,editor,key)==layout,'File control identity changed')
        return _choice(layout)
    require(current()==sel,'File type changed')
    if name=='file_filter_read':
        return _result(name,filter=sel[2],index=sel[0],count=sel[1],control_id=1136)
    if name=='file_filter_roundtrip':
        alt=_alternative(layout,sel)
        require(alt is not None,'No safe alternate file type')
        trial=(alt,sel[1],'*.*')
        def select(before,after):
            require(current()==before,'File type changed before selection')
            require(parts.send(layout[1],dialog.COMBO[4],after[0])==after[0],'Selection not accepted')
            time.sleep(.08)
        _roundtrip(current,select,sel,trial)
        return _result(name,filters=[sel[2],'*.*',sel[2]],indices=[sel[0],alt,sel[0]],notified=False)
    field=layout[3]
    require(field,'No unique safe filename edit')
    def filename():
        require(current()==sel,'File type changed before filename check')
        return dialog._text(field)
    original=filename()
    require(_restorable(original,FILES[key]),'Existing filename cannot safely be restored')
    probe='TINA9_MCP_Test_0210.'+FILES[key]
    if probe==original:probe='TINA9_MCP_Check_0210.'+FILES[key]
    def set_name(before,after):
        require(filename()==before,'Filename changed before edit')
        require(parts.send(field,12,0,ctypes.c_wchar_p(after)),'Filename edit refused')
        time.sleep(.09)
    _roundtrip(filename,set_name,original,probe)
    return _result(name,filter=sel[2],test_name=probe,readback=True,original_restored=True)
