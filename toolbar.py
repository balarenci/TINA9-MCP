"""Resolve by live menu paths, native combos or verified foreground hints."""
import time,ctypes as c
import winui as ui,parts,surfaces
u=ui.u
routes={
'Open':'File/Open...',
'Open files from the web':'File/Open from the Web...',
'Save':'File/Save',
'Close (Ctrl+F4)':'File/Close',
'Copy':'Edit/Copy',
'Paste':'Edit/Paste',
'Editing tool':'hint:11',
'Last component':'Insert/Last Component',
'Wire':'Insert/Wire',
'Text':'Insert/Text',
'Hide/Reconnect':'Edit/Hide/Reconnect',
'Delete':'Edit/Delete',
'Rotate left':'Edit/Rotate Left',
'Rotate right':'Edit/Rotate Right',
'Mirror':'Edit/Mirror',
'Grid On/Off':'View/Grid',
'Zoom':'combo:0',
'Interactive mode On/Off':'Interactive/Start',
'Select interactive mode':'hint:395',
'Interactive probe':'hint:414',
'Select optimization target':'Analysis/Select Optimization Target',
'Select control object':'Analysis/Select Control Object',
'Faults enabled':'Analysis/Faults enabled',
'2D/3D View':'View/3D View',
'PCB Design':'Tools/PCB Design...',
'Find Component':'Tools/Find Component...',
'Component list':'combo:1'}
def resolve(w,items,label):
    route=routes[label]
    a=dict(label=label,route=route,kind='menu',status='missing',verified=False)
    try:
        if route.startswith('combo:'):
            h=parts.layout(items)[1][int(route[-1])]
            a.update(kind='combo',control=h,status='ready' if ui.enabled(h,w) else 'disabled')
        elif route.startswith('hint:'):
            panels=[i for i in surfaces.surfaces(w,items) if i['role']=='toolbar-panel' and i['rect'][0]>0 and i['rect'][2]-i['rect'][0]>440 and i['rect'][3]-i['rect'][1]==27]
            panels=[i for i in panels if any(k['cls']=='TComboBox' and u.GetParent(k['control'])==i['control'] for k in items)]
            a.update(kind='hint',status='needs live hint',control=parts.unique(panels)['control'])
        else:
            entries=list(ui.actions(w))
            match=parts.unique([r for r in entries if r[0]==route])
            a.update(id=match[1],status='ready' if match[3] and match[4] and sum(r[1]==match[1] for r in entries)==1 else 'disabled')
    except RuntimeError as exc:a.update(status='unresolved',reason=str(exc))
    if not ui.visible(w) or not u.IsWindowEnabled(w):a.update(status='window blocked')
    return a
def act(w,items,label,execute,probe):
    ui.require(label in routes,'Use exact toolbar label')
    a=resolve(w,items,label)
    if not execute:return a
    ui.require(a['status'] in ('ready','needs live hint'),'Toolbar target unavailable')
    if a['kind']=='menu':
        if not probe:
            ui.post(w,273,a['id']);a['posted']=True
        return a
    h=a['control']
    if a['kind']=='combo':
        if probe:
            a.update(items=parts.names(h),read=True)
        else:
            ui.require(not parts.send(h,0x157),'Already open')
            parts.send(h,0x14f,1)
            a.update(verified=bool(parts.send(h,0x157)))
        return a
    item=parts.unique([i for i in items if i['control']==h])
    x=int(a['route'].split(':')[1])
    y=(item['rect'][3]-item['rect'][1])//2
    data=surfaces.hover(w,item,x,1)['samples'][0]
    ui.require(data['hints']==[label],'Hint mismatch. No click sent')
    a['matched']=True
    if not probe:
        ui.require(u.GetForegroundWindow()==w and ui.visible(h) and u.GetParent(h) and ui.pid(h)==ui.process,'Focus changed')
        rect=(c.c_long*4)();u.GetWindowRect(h,c.byref(rect))
        ui.require(list(rect)==item['rect'],'Panel moved')
        parts.send(h,0x201,1,x+(y<<16))
        parts.send(h,0x202,0,x+(y<<16))
        a['sent']=True
    return a

