"""Ticket-bound operations for the nineteen identified TINA 9 Tools forms."""
import ctypes as c
import hashlib
import re
import time
import lab, parts, winui as ui, tools_ops as ops
import tools_fields as fields, tools_submenu as menus, tools_special as special
import tools_wizard as wizard, tools_menu_probe as menu_probe
from tools_inspect import _SENSITIVE
u=ui.u
require=ui.require
CLASSES=dict(diagram_window='TDFWindow',equation_editor='TEquEditor',interpreter='TI_Class',
 netlist_editor='TNetlistEditor',logic_design='Tintroduction_form',filter_design='TAnalog_form1',
 flowchart_editor='TFlowChartMainForm',component_explorer='TfrmComponentExplorer',
 component_bar_editor='TfrmEditCompRack',find_component='TComponentFinder',
 new_macro_wizard='TfMacroWiz',edit_macro_properties='TMacroPropertiesForm',export_macro='#32770',
 design_tool='TfrmDesignTool',pcb_component_wizard='TfrmPCBOnlyCompWizard',
 footprint_name_editor='TfrmComponentReport',pcb_design='TPCBWizard',backannotate='#32770',
 protect_circuit='TProtectCircDlg')
SPECIAL={'export_macro','backannotate','protect_circuit'}
_FIELD={'TEdit','TFloatEdit','TCheckBox','TRadioButton','TGroupButton','TComboBox','TListBox','ComboBox','ListBox'}
_SKIP={'TPanel','TGroupBox','TTabSheet','TRadioGroup','TMyRadioGroup','TFlowChartEditorFrame','TStaticText','TLabel','Edit'}
_CHILD={}
def session(h,a):
    token=a['ticket']
    ent=ops._TICKETS.get(token)
    require(ent and 0<=time.monotonic()-ent[0]<ops._TTL,'Missing or expired Tools ticket')
    _,editor,title,w,stamp,close,name=ent
    key=name.removeprefix('tina_tools_')
    require(key in CLASSES and close[0] in ('cancel','close_view') and stamp[1]==CLASSES[key]
            and editor==ui.editor and h==w==a['window'] and stamp[2]==a['title']
            and stamp[0]==a['pid']==ui.process,'Ticket does not match this Tools form')
    def guard():
        require(token in ops._TICKETS and ui.pid(editor)==ui.process and ui.caption(editor)==title
                and ui.caption(editor,1)=='TSchematicEditor' and h in ops._top() and ui.pid(h)==ui.process
                and ui.caption(h,1)==stamp[1] and ui.caption(h)==stamp[2] and u.GetWindow(h,4)==stamp[3],
                'Tool identity changed')
        lab.guard(h)
    guard()
    require(ops._fingerprint(h)==stamp,'Form changed outside this ticket')
    return key,guard

def refresh(h,token,guard):
    guard()
    _,editor,title,w,old,close,name=ops._TICKETS[token]
    stamp=ops._fingerprint(h)
    require(old[:4]==stamp[:4] and w==h and ops._cleanup(h,stamp[1],stamp[5],True)==close,
            'Original close action changed')
    guard()
    ops._TICKETS[token]=(time.monotonic(),editor,title,h,stamp,close,name)

def label(k):
    text=ui.clean(ui.caption(k)).strip()
    if len(text)>84 or _SENSITIVE.search(text) or re.search(r'[\\/@\r\n]',text):return ''
    return text

def propose(cls,kind,state,options):
    if kind=='text':
        if re.fullmatch(r'[+-]?[0-9]+',state) and len(state)<10:
            n=int(state)
            return str(n+1 if 0<=n<10000000 else n-1)
        if cls=='TFloatEdit' or re.match(r'^[+-]?[.,0-9]',state.strip()):
            m=re.fullmatch(r'([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))((?:[eE][+-]?\d+)?[a-zA-Zµμ]*)',state.strip())
            if not m:return None
            x=float(m[1].replace(',','.'))
            y=format(x*1.01 if x else 1,'.9g')
            if ',' in m[1]:y=y.replace('.',',')
            return y+m[2] if 'e' not in y else None
        return 'MCP10' if state!='MCP10' else 'MCP11'
    if kind=='check' and state in (0,1):return 1-state
    if kind=='radio' and state==0:return 1
    if kind in ('choice','list') and state>=0 and len(options)>1:return (state+1)%len(options)

def siblings(h,k):
    return [x for x in ui.children(h) if x!=k and u.GetParent(x)==u.GetParent(k) and ui.caption(x,1)==ui.caption(k,1)
            and ui.enabled(x,h) and fields.describe(h,x)['state']==1]

def field_action(h,k,a,guard):
    old=fields.describe(h,k)
    state,kind=old['state'],old['type']
    require(old['editable'],'Field is not editable')
    probe=a.get('probe',False)
    if probe:
        require('before' not in a and 'value' not in a,'Do not combine probe and explicit edits')
        value=propose(ui.caption(k,1),kind,state,old['options'])
    else:
        require(a.get('before')==str(state) and 'value' in a,'Supply exact before and desired value')
        value=a['value']
        if type(state) is int:
            require(re.fullmatch(r'[0-9]{1,5}',value),'Expected a decimal index')
            value=int(value)
    require(value is not None and value!=state,'No distinct safe test value')
    restore=k
    if kind=='radio' and probe:
        choices=siblings(h,k)
        require(len(choices)==1,'Cannot identify original radio selection')
        restore=choices[0]
    if not a.get('execute'):return dict(posted=False,preview=True,restores=probe)
    err=None
    try:
        new=fields.change(h,k,old,value,guard)
        require(new['state']==value,'Unexpected field value')
        if not probe:return dict(posted=True,verified=True,effect='field_changed',state=new['state'],restored=False)
    except (RuntimeError,OSError) as exc:
        if not probe:raise
        err=exc
    guard()
    cur=fields.describe(h,k)
    if cur['state']==value:
        if restore==k:fields.change(h,k,cur,state,guard)
        else:fields.change(h,restore,0,1,guard)
    guard()
    require(fields.describe(h,k)==old and (restore==k or fields.describe(h,restore)['state']==1),
            'Field was not restored. Cancel the form.')
    if err:raise err
    return dict(posted=True,verified=True,restored=True,effect='field_changed_read_restored',type=kind)

def tree(h,k,guard):
    # Tree item handles are opaque scalar values. No pointers to another process are read.
    def send(m,x=0,y=0):
        guard()
        require(ui.pid(k)==ui.process and u.IsChild(h,k) and ui.caption(k,1)=='TTreeView','Tree changed')
        return parts.send(k,m,x,y)
    root=send(0x110a,0)
    count=send(0x1105)
    require(root and count>0,'Empty tree')
    node=root
    for _ in range(min(32,count)):
        if send(0x110a,4,node):break
        node=send(0x110a,1,node)
        if not node:break
    require(node and send(0x110a,4,node),'No expandable branch')
    initial=bool(send(0x1127,node,32)&32)
    try:
        send(0x1102,1 if initial else 2,node)
        time.sleep(.15)
        changed=bool(send(0x1127,node,32)&32)!=initial
    finally:
        if bool(send(0x1127,node,32)&32)!=initial:send(0x1102,2 if initial else 1,node)
    require(bool(send(0x1127,node,32)&32)==initial,'Branch restore failed')
    return dict(posted=True,verified=changed,effect='tree_branch_roundtrip' if changed else 'branch_unchanged',restored=True,count=count)

def memo(h,k,guard):
    def send(m,x=0,y=0):
        guard()
        require(ui.pid(k)==ui.process and u.IsChild(h,k) and ui.caption(k,1)=='TMemo' and
                not u.GetWindowLongW(k,-16)&32,'Memo changed')
        return parts.send(k,m,x,y)
    length=send(14)
    lines=send(0xba)
    require(0<=length<65535 and lines>0,'Unsupported text editor')
    if not length:return dict(posted=False,verified=True,effect='empty_buffer_line_count',lines=lines,length=0)
    selection=send(0xb0)
    lo,hi=selection&65535,(selection>>16)&65535
    require(0<=lo<=hi<=length,'Unrecognized selection')
    a,b=(0,length) if lo or hi!=length else (0,0)
    try:
        send(0xb1,a,b)
        selected=send(0xb0)&0xffffffff==a+(b<<16)
    finally:send(0xb1,lo,hi)
    restored=send(0xb0)==selection and send(14)==length
    return dict(posted=True,verified=selected and restored,effect='memo_selection',restored=restored,length=length,lines=lines)

def _finder(h,k,value,guard):
    require(re.fullmatch(r'[A-Za-z0-9_+./-]{1,48}',value),'Use a short exact model number')
    box=parts.unique([x for x in ui.children(h) if ui.caption(x,1)=='TListBox'])
    edit=parts.unique([x for x in ui.children(h) if ui.caption(x,1)=='Edit' and ui.caption(u.GetParent(x),1)=='TComboBox'])
    require(parts.send(edit,14)<128 and not u.GetWindowLongW(edit,-16)&32,'Unexpected search field')
    buf=c.create_unicode_buffer(256)
    def read():
        parts.send(edit,13,256,buf)
        return buf.value
    old=read()
    guard()
    require(not _SENSITIVE.search(old) and read()==old,'Unexpected search state')
    try:
        parts.send(u.GetParent(edit),12,0,c.c_wchar_p(value))
        if read()!=value:parts.send(edit,12,0,c.c_wchar_p(value))
        time.sleep(.12)
        require(read()==value and label(k).casefold().rstrip('.… ')=='search','Search field changed')
        guard()
        ui.post(k,245)
        time.sleep(.45)
        if u.GetForegroundWindow()!=h:return dict(posted=True,verified=False,effect='search_notice')
        guard()
        n=parts.send(box,0x18B)
        require(0<=n<=5000,'Unexpected result count')
        hit=False
        match=re.compile(r'(?<![a-z0-9_./+-])'+re.escape(value)+r'(?![a-z0-9_./+-])',re.I|re.ASCII)
        for i in range(n):
            if i%32==0:guard()
            size=parts.send(box,0x18a,i)
            require(0<=size<=4096,'Unreadable search result')
            row=c.create_unicode_buffer(65536)
            got=parts.send(box,0x189,i,row)
            if 0<=got<=size and match.search(row[:got]):hit=True;break
        return dict(posted=True,verified=hit,effect='exact_model_found' if hit else 'no_exact_model',count=n,
                    search_history_possible=True)
    finally:
        if u.GetForegroundWindow()==h and ui.pid(edit)==ui.process and u.IsChild(h,edit) and read()==value:
            parts.send(u.GetParent(edit),12,0,c.c_wchar_p(old))
            if read()!=old:parts.send(edit,12,0,c.c_wchar_p(old))

def inventory(key,h,guard,inspect_menu=False):
    items=[]
    if key in SPECIAL:
        for row in special.describe(key,h,ui.editor)['items']:
            items.append(dict(row,feature='special:'+row['name'],kind='special',auto=bool(row['actionable'] and row['enabled'])))
        if key=='export_macro':
            import tools_macro_export
            try:
                tools_macro_export.export(h,ui.editor,guard,execute=False)
                why=''
            except (ValueError,RuntimeError,OSError) as ex:
                why=str(ex)[:100]
            items.append(dict(feature='special:macro_export',kind='special',name='macro_export',
                              enabled=not why,actionable=not why,auto=not why,reason=why))
        return items
    if key=='flowchart_editor':
        import tools_flowchart
        if tools_flowchart.available(h):
            items.append(dict(feature=tools_flowchart.FEATURE,name='flowchart_picture',kind='special',
                              auto=False,actionable=True,enabled=True,reason=''))
    if key in wizard.ROUTES:
        for row in wizard.describe(key,h,ui.editor)['items']:
            items.append(dict(row,feature='wizard:'+row['name'],kind='wizard',auto=bool(row['actionable'])))
    reads=menu_probe.inspect_menu(key,h,guard) if inspect_menu and menus.auto_paths(key) else {}
    for row in (menus.list_actions(key,h) if menus.auto_paths(key) else ()):
        evidence=reads.get(row['path'])
        if not evidence or evidence['id']!=row['id'] or evidence['enabled']!=row['enabled']:
            evidence=menu_probe.classify(key,row['path'],row['enabled'])
        if evidence:row['inspection']=evidence
        items.append(dict(row,kind='menu',name=row['path'],feature='menu:'+str(row['id']),
                          auto=bool(row['actionable'] and row['enabled'] and row['path'] in menus.auto_paths(key))))
    for k in ui.children(h):
        cls=ui.caption(k,1)
        if cls in _SKIP:continue
        guard()
        enabled=bool(ui.enabled(k,h))
        info=dict(control=k,cls=cls,enabled=enabled,kind='structural',actionable=False,auto=False,
                  feature='control:'+str(k),name=cls,reason='custom_control')
        if key=='find_component' and cls in ('TComboBox','TListBox'):
            info.update(kind='search_control',reason='use_search_button')
        elif cls in _FIELD:
            try:data=fields.describe(h,k)
            except (OSError,RuntimeError):data=dict(type='other',state=None,options=[],editable=False)
            kind=data['type']
            allowed=data['editable'] and kind in ('text','check','radio','choice','list')
            auto=allowed and propose(cls,kind,data['state'],data['options']) is not None
            if key=='logic_design' and kind=='text':
                auto=allowed and (data['state']=='Fout' or bool(re.fullmatch('[2-7]',str(data['state']))))
            if auto and kind=='radio':auto=len(siblings(h,k))==1
            info.update(kind=kind,actionable=allowed,auto=auto,state=data['state'],options=data['options'],
                        reason='' if allowed else 'no_safe_edit')
            if kind in ('check','radio'):info['name']=label(k) or cls
        elif cls in ('TBitBtn','TButton','TApBitBtn','Button'):
            name=label(k)
            finder=key=='find_component' and name.lower().rstrip('.… ')=='search'
            test=(key=='filter_design' and name.lower()=='check') or (key=='logic_design' and name.lower() in
                ('truth table','karnaugh map','boolean equation','boolean expression','logic equation','logic circuit',
                 'quine-mccluskey method','veitch-karnaugh table'))
            info.update(name=name or cls,kind='button',actionable=enabled and (finder or test),
                        auto=enabled and (finder or test),reason='' if finder or test else 'requires_specific_workflow')
        elif cls in ('TTreeView','TMemo'):
            info.update(kind='tree' if cls=='TTreeView' else 'memo',actionable=enabled,auto=enabled,reason='')
        elif cls in ('TStringGrid','TImpStringgrid','TPageControl','TTabControl','TScrollBox'):
            info.update(kind='viewport',actionable=enabled,auto=enabled,reason='')
        if not enabled:info['reason']='disabled'
        items.append(info)
    if key=='logic_design':
        valid=any(r['kind']=='text' and re.fullmatch('[2-7]',str(r.get('state'))) for r in items)
        for r in items:
            if r['kind']=='button' and not valid:r['auto']=False
    return items

def viewport(h,k,guard):
    # Read the scroll range or the selected tab without editing a design/grid.
    guard()
    cls=ui.caption(k,1)
    if cls in ('TPageControl','TTabControl'):
        count=parts.send(k,0x1304)
        idx=parts.send(k,0x130b)
        if count==0 and idx in (-1,0xffffffff,0xffffffffffffffff):
            guard()
            empty=parts.send(k,0x1304)==0 and parts.send(k,0x130b)==idx
            return dict(posted=False,verified=empty,effect='empty_tab_control_read',count=count,index=-1)
        return dict(posted=False,verified=0<=idx<count,effect='tab_state_read',count=count,index=idx)
    bounds=[]
    for axis in (0,1):
        minimum,maximum=c.c_int(),c.c_int()
        if u.GetScrollRange(k,axis,c.byref(minimum),c.byref(maximum)):
            bounds.append([minimum.value,maximum.value,u.GetScrollPos(k,axis)])
    guard()
    return dict(posted=False,verified=bool(bounds),effect='viewport_read',axes=bounds)

def companion(parent,w):
    """Some Delphi result forms share the application owner and leave the input form enabled."""
    owner=u.GetWindow(parent,4)
    if not (ui.visible(parent) and ui.visible(w) and ui.pid(w)==ui.process==ui.pid(parent)
            and owner and owner==u.GetWindow(w,4)==u.GetWindow(ui.editor,4)
            and ui.pid(owner)==ui.process and ui.caption(owner,1)=='TApplication'):return False
    cls=ui.caption(w,1)
    title=ui.caption(w).strip().casefold()
    if ui.caption(parent,1)=='TAnalog_form1' and cls=='TResponse_form1' and title=='filter check':
        return sum(ui.caption(x,1)=='TMemo' for x in ui.children(w))==3 and any(
                ui.caption(x,1)=='TBitBtn' and label(x).casefold()=='draw' for x in ui.children(w))
    if ui.caption(parent,1)=='Tintroduction_form':
        return bool(re.fullmatch('T[A-Za-z0-9_]{2,50}',cls) and
                    title in ('truth table','quine-mccluskey method','veitch-karnaugh table','karnaugh map')
                    and any(ui.caption(x,1)=='TBitBtn' and label(x).casefold() in ('cancel','close')
                            for x in ui.children(w)))
    return False

def _notice(code='unknown_notice',severity='unknown',manual_only=True):
    # Do not return arbitrary dialog contents or infer the result of the original command.
    return dict(code=code,severity=severity,manual_only=manual_only,operation_verified=False)

def _classify_notice(parent,w,stamp):
    pid,cls,title,owner,children,buttons=stamp
    if cls not in ops._NOTICE|{'#32770','TDesignToolConfDlg'}:return None
    if (parent==w or pid!=ui.process or not pid or ui.pid(parent)!=pid
            or not ui.visible(parent) or not ui.visible(w) or u.GetForegroundWindow()!=w
            or not u.IsWindowEnabled(w) or _SENSITIVE.search(title)):
        return _notice()
    if cls=='#32770' and any(c not in ('Button','Static') for _,c in children):
        # Native file and Find dialogs use their own strict layout checks. Never inspect edits.
        if menus.file_cancel(parent,w) or menus.find_cancel(parent,w):return None
        return _notice()
    if (u.IsWindowEnabled(parent) or not owner or (owner!=parent and not
            (owner==u.GetWindow(parent,4) and ui.pid(owner)==pid and ui.caption(owner,1)=='TApplication'))):
        return _notice()
    source=ui.caption(parent,1)
    classes=sorted(c for _,c in children)
    if source=='TfrmDesignTool':
        if cls=='TMessageForm' and classes==['TButton','TButton'] and len(buttons)==2:
            # This is a layout match only. The question and button meanings are unknown.
            return _notice('design_tool_two_button','confirmation')
        if (cls=='TDesignToolConfDlg' and title=='Confirm' and classes==['TBitBtn']*3+['TCheckBox']
                and sorted(s for _,s,_ in buttons)==['cancel','no','yes']
                and all(label(k)=='Restore component colors' for k,c in children if c=='TCheckBox')):
            return _notice('design_tool_restore_colors','confirmation')
    if (cls!='#32770' or len(buttons)!=1 or not buttons[0][2]
            or classes not in (['Button','Static'],['Button','Static','Static'])
            or set(ui.enum(w))!={k for k,_ in children}
            or any(ui.pid(k)!=pid or u.GetParent(k)!=w for k,_ in children)):
        return _notice()
    # GetDlgCtrlID can expose IDC_STATIC as the signed integer -1 on some builds.
    layout={(c,u.GetDlgCtrlID(k)):k for k,c in children}
    text=layout.get(('Static',65535)) or layout.get(('Static',-1))
    if not text or layout.get(('Button',2))!=buttons[0][0] or ui.caption(buttons[0][0]) not in ('确定','OK'):
        return _notice()
    if (source=='TFlowChartMainForm' and title=='TINA' and len(children)==3
            and ('Static',20) in layout and ui.caption(layout['Static',20])==''
            and ui.caption(text)=='Out of system resources.'):
        return _notice('flowchart_out_of_resources','error',False)
    if (source=='Tintroduction_form' and title=='Error' and len(children)==2
            and ui.caption(text)=='The number of the variables is minimum 2'):
        return _notice('logic_minimum_variables','error',False)
    return _notice()

def classify_notice(parent,w):
    """Read-only observation. Only child() can dismiss a ticket-bound, known error."""
    if not parent or not w or ui.pid(w)!=ui.process or ui.pid(parent)!=ui.process:return _notice()
    return _classify_notice(parent,w,ops._fingerprint(w))

def _design_no(parent,w,stamp,path):
    # Confirmed wording: Are you sure you want to start a new session?
    if (path!='File/Open...' or stamp[1:3]!=('TMessageForm','Confirm') or
        ui.caption(parent,1)!='TfrmDesignTool' or ui.caption(parent)!='Design Tool' or
        sorted((s,b) for _,s,b in stamp[5])!=[('no',True),('yes',True)] or
        u.GetForegroundWindow()!=w or not special._test_copy(ui.editor)):
        return None
    import grid_capture
    try:
        w0,b,pixels=grid_capture.raster(w)
        if ((w0,b)!=(351,117) or len(pixels)!=w0*b*4 or
            hashlib.sha256(pixels[:351*60*4]).hexdigest()!=
            '250280150fc56a77f1ddbe784e98999f41da9460be48109bf63b84c4f027dd57'):
            return None
        no=next(k for k,s,b in stamp[5] if s=='no')
        if u.GetForegroundWindow()==w and u.GetParent(no)==w and ui.caption(no)=='&No':return no
    except (OSError,RuntimeError):return None

def _child_action(parent,w,stamp,path):
    notice=_classify_notice(parent,w,stamp)
    if notice:
        if notice['code']=='design_tool_two_button':
            no=_design_no(parent,w,stamp,path)
            if no:return _notice('design_new_session','confirmation',False),no
        if (notice['code']=='flowchart_out_of_resources' and path!='File/Save Flowchart Picture As...'):
            notice=dict(notice,manual_only=True)
        return notice,None if notice['manual_only'] else stamp[5][0][0]
    candidates=[b for b,s,en in stamp[5] if en and s in ('cancel','取消','close','关闭')]
    if len(candidates)!=1:return None,None
    if stamp[1]=='#32770':
        target=menus.file_cancel(parent,w,path) or menus.find_cancel(parent,w,path)
        return None,target if target==candidates[0] else None
    if companion(parent,w) or (path and menus._expected_dialog(parent,w,path)):
        return None,candidates[0]
    return _notice(),None

def child(w,a):
    token=a['ticket']
    x=_CHILD.get(token)
    ent=ops._TICKETS.get(token)
    require(x and ent and 0<=time.monotonic()-ent[0]<ops._TTL,'No current child ticket')
    parent,handle,stamp,path,initial_target=x
    require(a['control']==parent==ent[3] and w==handle==a['window'] and w in ops._top()
            and ui.editor==ent[1] and ui.pid(ui.editor)==ui.process and ui.caption(ui.editor)==ent[2]
            and ui.caption(parent,1)==ent[4][1] and ui.caption(parent)==ent[4][2]
            and a['title']==ui.caption(w) and ui.pid(w)==a['pid']==ui.process and ops._fingerprint(w)==stamp
            and parent in ops._top() and ui.pid(parent)==ui.process and (not u.IsWindowEnabled(parent) or companion(parent,w)
                or (stamp[1]=='#32770' and menus.find_cancel(parent,w)))
            and u.GetWindow(w,4) and (u.GetWindow(w,4) in (parent,ui.editor,u.GetWindow(ui.editor,4),u.GetWindow(parent,4))
                                     or (stamp[1]=='#32770' and menus.find_cancel(parent,w)))
            and not _SENSITIVE.search(ui.caption(w)+' '+ui.caption(w,1)),'Child or ownership changed')
    lab.guard(w)
    buttons=stamp[5]
    notice,target=_child_action(parent,w,stamp,path)
    if target and target!=initial_target:
        # A previously unknown prompt cannot acquire permission by changing static text.
        notice,target=_notice(),None
    decline=bool(notice and target and notice['code']=='design_new_session')
    validation=bool(notice and target and not decline)
    out=dict(cls=stamp[1],child_classes=[cls for _,cls in stamp[4]],button_count=len(buttons),
             can_cancel=bool(target),posted=False,verified=False,validation=validation)
    if notice:out.update(notice=notice,operation_verified=False)
    def nested_guard():
        lab.guard(w)
        require(ops._TICKETS.get(token)==ent and _CHILD.get(token)==x and ui.editor==ent[1]
                and ui.pid(ui.editor)==ui.process and ui.caption(ui.editor)==ent[2]
                and parent in ops._top() and ui.pid(parent)==ui.process and (not u.IsWindowEnabled(parent) or companion(parent,w))
                and (ui.caption(parent,1),ui.caption(parent),u.GetWindow(parent,4))==ent[4][1:4]
                and ops._fingerprint(w)[:5]==stamp[:5],'Nested dialog identity changed')
    if (target and not validation and stamp[1].startswith('T') and
            any(b==target and s in ops._CANCEL for b,s,_ in buttons)
            and ((stamp[1] in ('TAnalysisOptionDlg','TAnalParametersDlg') and ent[4][1]=='TNetlistEditor')
                 or (stamp[1]=='TResponse_form1' and companion(parent,w))
                 or (ent[4][1] in ('TEquEditor','TFlowChartMainForm','TfrmDesignTool') and
                     re.fullmatch(r'(?:(?:equation|flowchart|design tool)(?: editor)? )?(?:options|settings|preferences)',
                                  stamp[2].strip().strip('.'),re.I)))):
        nested_guard()
        out['features']=[r for r in inventory('nested',w,nested_guard)
                         if r['kind'] in ('text','choice','list','check','radio','viewport')]
        nested_guard()
    if 'feature' in a:
        require('features' in out,'No mapped fields on this child')
        row=parts.unique([r for r in out['features'] if r['feature']==a['feature']])
        require(row['enabled'] and row['auto'] and row['actionable'],'No reversible probe for this control')
        if row['kind']=='viewport':
            if not a.get('execute'):return dict(preview=True,posted=False)
            result=viewport(w,row['control'],nested_guard)
        else:
            result=field_action(w,row['control'],dict(a,probe=True),nested_guard)
        nested_guard()
        require(ops._fingerprint(w)==stamp,'Child layout not restored')
        ops._TICKETS[token]=(time.monotonic(),*ent[1:])
        return result
    if not a.get('execute'):return out
    require(target and ops._fingerprint(w)==stamp,'No verified child dismissal')
    # Static text and control IDs are not included in a generic window fingerprint.
    require(_child_action(parent,w,stamp,path)==(notice,target) and ops._fingerprint(w)==stamp
            and ops._TICKETS.get(token)==ent and _CHILD.get(token)==x
            and 0<=time.monotonic()-ent[0]<ops._TTL and ui.pid(parent)==ui.process
            and (ui.caption(parent,1),ui.caption(parent),u.GetWindow(parent,4))==ent[4][1:4]
            and ui.pid(ui.editor)==ui.process and ui.caption(ui.editor)==ent[2],'Child changed before dismissal')
    lab.guard(w)
    ui.post(target,245)
    ui.wait(lambda:not ui.visible(w) and u.IsWindowEnabled(parent),'Child still open',4)
    if (u.GetForegroundWindow()==ui.editor and ui.caption(ui.editor)==ent[2] and ui.pid(parent)==ui.process
            and ops._fingerprint(parent)[:4]==ent[4][:4] and parent in ops._top()):
        u.SetForegroundWindow(parent)
    ui.wait(lambda:u.GetForegroundWindow()==parent and u.IsWindowEnabled(parent),'Did not return to tool',4)
    _CHILD.pop(token,None)
    refresh(parent,token,lambda:lab.guard(parent))
    return dict(out,verified=True,posted=True,effect='new_session_declined' if decline else 'dismissed_error' if validation else 'cancelled_child')

def dispatch(name,h,a):
    if name=='tina_inside_child':return child(h,a)
    key,guard=session(h,a)
    token=a['ticket']
    for old in list(_CHILD):
        if old not in ops._TICKETS:_CHILD.pop(old,None)
    items=inventory(key,h,guard,inspect_menu=name=='tina_inside_map')
    guard()
    if name=='tina_inside_map':
        refresh(h,token,guard)
        return dict(tool=key,features=items,count=len(items))
    item=parts.unique([x for x in items if x['feature']==a['feature']])
    require(item['enabled'] and item['actionable'],'Feature unavailable: '+item['reason'])
    prior=ops._top()
    kind=item['kind']
    k=item.get('control')
    if key=='flowchart_editor' and a['feature']=='special:flowchart_picture':
        import tools_flowchart
        require(a.get('probe') and 'value' not in a and 'before' not in a,
                'Only the fixed TFC sample and generated picture target are supported')
        try:
            return tools_flowchart.invoke(h,guard,a.get('execute',False))
        finally:
            if a.get('execute'):ops._TICKETS.pop(token,None)
    if key=='export_macro' and a['feature']=='special:macro_export':
        import tools_macro_export
        result=tools_macro_export.export(h,ui.editor,guard,execute=a.get('execute',False))
        if result.get('closed'):ops._TICKETS.pop(token,None)
        return result
    if kind in ('text','check','radio','choice','list'):
        try:
            reply=field_action(h,k,a,guard)
        except (RuntimeError,OSError) as exc:
            other=u.GetForegroundWindow()
            if not a.get('execute') or not other or other in prior or ui.pid(other)!=ui.process or u.IsWindowEnabled(h):
                if a.get('execute') and other==h:refresh(h,token,guard)
                raise
            reply=dict(posted=True,verified=False,effect='field_validation_dialog',error=type(exc).__name__)
    elif not a.get('execute'):return dict(posted=False,preview=True,kind=kind)
    elif kind=='special':reply=special.invoke(key,h,ui.editor,item['name'],guard)
    elif kind=='wizard':reply=wizard.invoke(key,h,ui.editor,item['name'],guard)
    elif (kind=='menu' and item['path']=='Edit/Select All' and a.get('probe')
          and key in ('netlist_editor','interpreter') and special._test_copy(ui.editor)):
        import tools_selection
        reply=tools_selection.probe(key,h,guard)
    elif kind=='menu':reply=menus.invoke(key,h,item['path'],guard)
    elif kind=='tree':reply=tree(h,k,guard)
    elif kind=='memo':reply=memo(h,k,guard)
    elif kind=='viewport':reply=viewport(h,k,guard)
    elif kind=='button' and key=='find_component':
        reply=_finder(h,k,a.get('value','LM741'),guard)
    elif kind=='button':
        guard()
        require(label(k)==item['name'] and ui.enabled(k,h),'Button changed')
        ui.post(k,245)
        time.sleep(.5)
        reply=dict(posted=True,verified=False,effect='button_posted')
    else:raise RuntimeError('Unsupported operation')
    if not a.get('execute'):return reply
    fg=u.GetForegroundWindow()
    if fg==h:
        refresh(h,token,guard)
    elif fg and fg not in prior and ui.pid(fg)==ui.process and (not u.IsWindowEnabled(h) or u.GetWindow(fg,4)==h
            or companion(h,fg) or (kind=='menu' and item['path'] in ('Edit/Find...','Edit/Replace...')
                                    and ui.caption(fg,1)=='#32770')):
        time.sleep(.15)
        require(u.GetForegroundWindow()==fg and fg in ops._top(),'Child changed')
        cls=ui.caption(fg,1)
        if not _SENSITIVE.search(cls+' '+ui.caption(fg)):
            if cls=='#32770' and kind=='menu':
                previous=ops._fingerprint(fg)
                count=0
                for _ in range(15):
                    time.sleep(.12)
                    current=ops._fingerprint(fg)
                    require(u.GetForegroundWindow()==fg and previous[:4]==current[:4],'Child dialog changed')
                    count=count+1 if current==previous else 0
                    previous=current
                    if count>=4:break
                require(count>=4,'Child dialog not stable')
                if u.IsWindowEnabled(h) and u.GetWindow(fg,4)!=h:
                    require(menus.find_cancel(h,fg,item['path']),'Unexpected search dialog owner or layout')
                if menus._expected_dialog(h,fg,item['path']):
                    reply.update(verified=True,effect='dialog_opened')
            stamp=ops._fingerprint(fg)
            path=item.get('path') if kind=='menu' else None
            reply['child']=dict(pid=ui.process,window=fg,title=ui.caption(fg),control=h,cls=cls)
            notice,initial_target=_child_action(h,fg,stamp,path)
            _CHILD[token]=(h,fg,stamp,path,initial_target)
            if notice:
                reply.update(notice=notice,effect=notice['code'],verified=False,operation_verified=False)
            elif key=='filter_design' and item['name'].casefold()=='check' and companion(h,fg):
                reply.update(verified=True,effect='filter_check_opened')
            elif key=='logic_design' and companion(h,fg) and ui.caption(fg).strip().casefold()==item['name'].casefold():
                reply.update(verified=True,effect='logic_view_opened')
    return reply
