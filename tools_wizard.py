"""Non-submitting dependent-control probes on two known PCB first pages.

The caller supplies a current Tools ticket guard. No buttons, project names,
project selectors, group lists, external files or library commands are accessed.
"""
from collections import Counter

import tools_fields as fields
import tools_special as special
import winui as ui


require=ui.require
ROUTES={
    'pcb_component_wizard':dict(
        name='pcb_group_name_roundtrip',cls='TfrmPCBOnlyCompWizard',title='PCB Component Wizard',
        parent='TGroupBox',first='select an existing group',second='or define a new group',
        kind='text',child='TEdit',layout=Counter(TGroupBox=2,TEdit=3,TComboBox=2,
                                                 TRadioButton=2,TListBox=1,TBitBtn=3)),
    'pcb_design':dict(
        name='pcb_show_all_roundtrip',cls='TPCBWizard',title='PCB Design',parent='TPanel',
        first='start new project',second='modify existing project',kind='check',child='TCheckBox',
        layout=Counter(TPanel=2,TCheckBox=3,TRadioButton=4,TComboBox=1,TFloatEdit=2,TBitBtn=3)),
}


def _key(key):
    return key.removeprefix('tina_tools_')


def _form(route,h,editor):
    u=ui.u
    owner=u.GetWindow(h,4)
    require(editor and h and editor!=h and editor==ui.editor and
            ui.pid(h)==ui.pid(editor)==ui.process and ui.process>0 and
            ui.caption(editor,1)=='TSchematicEditor' and ui.caption(h,1)==route['cls']
            and ui.caption(h)==route['title'] and ui.visible(h) and ui.visible(editor)
            and u.GetForegroundWindow()==h and u.IsWindowEnabled(h) and not u.IsIconic(h)
            and not u.IsWindowEnabled(editor) and (owner==editor or
                 (owner and owner==u.GetWindow(editor,4) and ui.pid(owner)==ui.process
                  and ui.caption(owner,1)=='TApplication')),'Unexpected PCB form')
    require(special._test_copy(editor),'Expected a fresh InsideR test copy')
    return owner


def _label(k):
    return ' '.join(ui.clean(ui.caption(k)).casefold().strip(' .…').split())


def _one(items):
    require(len(items)==1,'Ambiguous or missing PCB control')
    return items[0]


def _layout(route,h,editor,initial=False):
    owner=_form(route,h,editor)
    entries=[(k,ui.caption(k,1)) for k in ui.children(h)]
    if initial:
        require(Counter(cls for _,cls in entries)==route['layout'],'Unknown PCB page')
    first,second=(_one([k for k,cls in entries if cls=='TRadioButton' and _label(k)==route[name]])
                  for name in ('first','second'))
    parent=ui.u.GetParent(first)
    require(parent and parent==ui.u.GetParent(second) and ui.caption(parent,1)==route['parent']
            and ui.pid(parent)==ui.process and ui.u.IsChild(h,parent),'PCB radio group changed')
    child=_one([k for k,cls in entries if cls==route['child'] and ui.u.GetParent(k)==parent])
    if route['kind']=='check':
        require(_label(child)=='show all projects','Unexpected PCB project option')
    identities=tuple((k,ui.caption(k,1),ui.u.GetDlgCtrlID(k)) for k in (first,second,child))
    require(all(ui.pid(k)==ui.process and ui.u.IsChild(h,k) and ui.visible(k) for k,_,_ in identities),
            'Foreign or hidden PCB control')
    return (owner,parent,identities),first,second,child


def _radios(h,first,second):
    pair=[fields.describe(h,k) for k in (first,second)]
    require(all(r['type']=='radio' and r['editable'] for r in pair),'PCB radio not available')
    result=tuple(r['state'] for r in pair)
    require(result in ((1,0),(0,1)),'Unrecognized PCB mode')
    return result


def _dependent(h,k,route,active):
    # Never read any list or project combo. The only text input must start empty.
    info=fields.describe(h,k)
    require(info['type']==route['kind'] and bool(ui.enabled(k,h))==active
            and bool(info['editable'])==active,'PCB option is not in the expected mode')
    state=info['state']
    if route['kind']=='check':require(state in (0,1),'Non-binary PCB option')
    else:require(state in ('','MCP10'),'Unexpected group field contents')
    return state


def _initial(route,h,editor):
    layout=_layout(route,h,editor,initial=True)
    _,first,second,child=layout
    require(_radios(h,first,second)==(1,0),'Expected the initial PCB mode')
    value=_dependent(h,child,route,False)
    if route['kind']=='text':require(value=='','Expected empty group field')
    return layout,value


def describe(key,h,editor):
    route=ROUTES.get(_key(key))
    if not route:return dict(items=[])
    try:
        _initial(route,h,editor)
        reason=''
    except (RuntimeError,OSError,ValueError):
        reason='Requires the exact R1 test copy and the unmodified first PCB page'
    return dict(items=[dict(name=route['name'],enabled=not reason,actionable=not reason,reason=reason)])


def invoke(key,h,editor,name,guard):
    route=ROUTES.get(_key(key))
    require(route and name==route['name'],'Unsupported PCB workflow')
    require(callable(guard) and guard() is not False,'Inactive Tools ticket')
    layout,original=_initial(route,h,editor)
    _,first,second,child=layout

    def live():
        require(guard() is not False and _layout(route,h,editor)==layout,'Stale PCB target')

    def mode():
        live()
        return _radios(h,first,second)

    def editing():
        require(mode()==(0,1),'PCB alternate mode changed')

    def value():
        editing()
        return _dependent(h,child,route,True)

    trial=1-original if route['kind']=='check' else 'MCP10'
    unexpected=False
    try:
        live()
        fields.change(h,second,0,1,live)
        require(value()==original,'Dependent option changed during mode switch')
        try:
            fields.change(h,child,original,trial,editing)
            require(value()==trial,'Dependent option readback failed')
        finally:
            unexpected=True
            current=value()
            unexpected=current not in (original,trial)
            require(not unexpected,'Operator changed dependent option')
            if current==trial:fields.change(h,child,trial,original,editing)
            require(value()==original,'Dependent option not restored')
    finally:
        if not unexpected and mode()==(0,1):
            fields.change(h,first,0,1,live)
    live()
    require(_initial(route,h,editor)==(layout,original),'PCB initial mode not restored')
    return dict(name=name,posted=True,submitted=False,restored=True,verified=True,
                effect='pcb_dependent_control_roundtrip',
                evidence=dict(mode=[0,1,0],enabled=[False,True,False],type=route['kind'],
                              changed_readback=True,restored_readback=True))
