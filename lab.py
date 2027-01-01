"""Disposable TINA9 drawing test. Do not use coordinates on a user circuit."""
import ctypes as c, ctypes.wintypes as wt, time,json,re,hashlib,tempfile
from pathlib import Path
import winui as ui,parts,grid_capture as gc
u=ui.u
require=ui.require
def rect(h):
    a=wt.RECT()
    require(u.GetWindowRect(h,c.byref(a)),'Window disappeared')
    return a.left,a.top,a.right,a.bottom
def center(h):
    x,y,r,b=rect(h)
    return (x+r)//2,(y+b)//2
def guard(w):
    require(ui.visible(w) and u.GetForegroundWindow()==w and u.IsWindowEnabled(w) and not u.IsIconic(w),'Check foreground window')
    require(not any(u.GetAsyncKeyState(k)&32768 for k in (1,2,4,16,17,18,27)),'User interruption')
def move(w,h,x,y):
    guard(w)
    require(u.SetCursorPos(x,y),'Cursor blocked')
    time.sleep(.14)
    p=wt.POINT()
    require(u.GetCursorPos(c.byref(p)) and (p.x,p.y)==(x,y),'Pointer moved')
    guard(w)
    owner=u.WindowFromPoint(p)
    require(owner==h or u.IsChild(h,owner),'Wrong control')
def click(w,h,x,y):
    move(w,h,x,y)
    u.mouse_event(2,0,0,0,0)
    u.mouse_event(4,0,0,0,0)
    time.sleep(.4)
def crop(h,x,y,width,height,path):
    require(0<width<=6000 and 0<height<=4000 and width*height<=24000000,'Bad crop')
    g=gc.g
    src=u.GetDC(h);dc=g.CreateCompatibleDC(src)
    bmp=g.CreateCompatibleBitmap(src,width,height);old=g.SelectObject(dc,bmp)
    try:
        require(g.BitBlt(dc,0,0,width,height,src,x,y,0xcc0020),'Image read failed')
        g.SelectObject(dc,old)
        import struct
        header=struct.pack('<IiiHHIIiiII',40,width,-height,1,32,0,0,0,0,0,0)
        buf=c.create_string_buffer(width*height*4)
        require(g.GetDIBits(dc,bmp,0,height,buf,header,0)==height,'No image')
        gc.save(path,[(width,height,buf.raw)])
        return hashlib.sha256(buf.raw).hexdigest()
    finally:
        g.SelectObject(dc,old);g.DeleteObject(bmp);g.DeleteDC(dc);u.ReleaseDC(h,src)
def one(cls):
    return parts.unique([k for k in ui.children(ui.editor) if ui.caption(k,1)==cls])
def current(w,p):
    guard(w)
    require(ui.caption(w).split(' - Schematic Editor')[0].strip(' *').casefold() in (p.stem.casefold(),p.name.casefold()),'Not the lab project')
def command(w,path):
    guard(w)
    m=parts.unique([r for r in ui.actions(w) if r[0]==path and r[3] and r[4]])
    ui.log(path);ui.post(w,273,m[1]);time.sleep(.16 if getattr(ui,'parameter_mode',False) and path in ('File/Open...','File/Close','File/Save') else .42)
def create(w,root):
    guard(w)
    root.mkdir(exist_ok=True,parents=True)
    ui.folder=Path(tempfile.mkdtemp(prefix='Lab_',dir=root))
    p=ui.folder/('Probe_'+ui.folder.name+'.TSC')
    ui.log('Source title',ui.caption(w))
    command(w,'File/New')
    guard(w)

    ui.wait(lambda:re.fullmatch(r'Noname ?\d*(?:\.TSC)? - Schematic Editor',ui.caption(w),re.I),'No blank editor detected',5)
    command(w,'File/Save As...')
    ui.filebox(p,True)
    ui.wait(lambda:p.is_file() and p.stat().st_size>0,'No new project on disk')
    time.sleep(.5);current(w,p);ui.log('New',p)
    return p
def canvas_shot(w,p,name):
    current(w,p)
    h=one('TSchEditBox');x,y=center(h);l,t,_,_=rect(h)
    move(w,h,x+205,y+155)
    time.sleep(.18)
    value=crop(h,x-l-170,y-t-125,340,250,p.parent/(name+'.png'))
    ui.log(name,value)
    return value
def esc(w):
    guard(w);u.keybd_event(27,0,0,0);u.keybd_event(27,0,2,0);time.sleep(.3)
def place(w,p,items,index,label,tab=0):
    current(w,p)
    s=parts.state(items)
    parts.select(items,tab,s['index'],True)
    grid=one('TPartGrid')
    x,y,r,b=rect(grid);require(b-y==34 and r-x>33*index+30,'Unsupported grid')
    x+=2+index*33+16;y=(y+b)//2
    move(w,grid,x,y);time.sleep(.8)
    import surfaces
    hint=surfaces.hints()
    ui.log('Hint',hint)
    require(hint==[label],'Hint mismatch')
    click(w,grid,x,y)
    current(w,p)
    h=one('TSchEditBox')
    click(w,h,*center(h))
    esc(w);current(w,p)
def read_edit(k):
    buf=c.create_unicode_buffer(512)
    parts.send(k,13,len(buf),buf)
    return buf.value.strip()
def get_field(dlg):
    if ui.caption(dlg,1)!='TSchPropertyEditor' or ui.caption(dlg).strip()!='R1 - Resistor':return None
    ks=ui.children(dlg)
    grids=[h for h in ks if ui.caption(h,1)=='TAttributeGrid']
    fields=[k for k in ks if ui.caption(k,1)=='TpiMaskEdit' and ui.visible(k) and u.IsWindowEnabled(k) and ui.caption(u.GetParent(k),1)=='TAttributeEditor']
    if len(grids)!=1 or len(fields)!=1:return None
    k=fields[0]
    if not 43<=rect(k)[1]-rect(grids[0])[1]<=49:return None
    v=read_edit(k)
    ui.log('Resistance field',v)
    if re.fullmatch(r'(?:1\s*k|1000|2[.,]2\s*k|2200)(?:\s*(?:ohm|Ω))?',v,re.I):return k,v
def props(w,p,stage):
    current(w,p)
    if any(m[0]=='Edit/Properties...' and m[3] for m in ui.actions(w)):
        command(w,'Edit/Properties...')
    else:
        h=one('TSchEditBox')
        move(w,h,*center(h))
        for _ in range(2):
            u.mouse_event(2,0,0,0,0);u.mouse_event(4,0,0,0,0);time.sleep(.07)
    dlg=ui.wait(lambda:next((h for h in ui.top() if h!=w and h==u.GetForegroundWindow() and ui.children(h)),0),'No property dialog',4)
    time.sleep(.4);guard(dlg)
    info=[(ui.caption(k,1),ui.caption(k),rect(k)) for k in ui.children(dlg)]
    ui.log('Dialog',ui.caption(dlg,1),ui.caption(dlg),info)
    rc=wt.RECT();u.GetClientRect(dlg,c.byref(rc))
    crop(dlg,0,0,rc.right,rc.bottom,p.parent/f'properties_{stage}.png')
    field=get_field(dlg)
    edit=False
    if field and stage=='before' and re.match(r'^(1\s*[kK]|1000)',field[1]):
        k,value=field;guard(dlg)
        ui.log('Resistance before',value)
        click(dlg,k,*center(k))
        guard(dlg)
        require(get_field(dlg)==field,'Field changed')
        parts.send(k,0xB1,0,-1)
        for digit in '2200':
            guard(dlg)
            parts.send(k,0x102,ord(digit),1)
        time.sleep(.18)
        edit=read_edit(k)=='2200'
        if edit:
            ui.log('Editor readback 2200')
            guard(dlg);ui.button(dlg)
    if not edit:
        cancel=parts.unique([k for k in ui.children(dlg) if ui.clean(ui.caption(k)).lower() in ('cancel','取消')])
        guard(dlg);ui.post(cancel,245)
    time.sleep(.5);current(w,p)
    return field[1] if field else '',edit
def choose(w,p):
    current(w,p)
    command(w,'Edit/Select All')
def trial(w,items,root):
    p=create(w,root)
    initial=canvas_shot(w,p,'00_blank')
    place(w,p,items,6,'Resistor')
    placed=canvas_shot(w,p,'01_placed')
    require(placed!=initial,'No canvas change')
    current(w,p);command(w,'File/Save')
    original=p.read_bytes();(p.parent/'Placed.TSC').write_bytes(original)
    choose(w,p)
    shots=[]
    for i,op in enumerate(['selected','Rotate Left','Rotate Right','Mirror','Mirror']):
        current(w,p)
        if i:
            if not any(m[0]=='Edit/'+op and m[3] for m in ui.actions(w)):choose(w,p)
            command(w,'Edit/'+op)
        shots.append(canvas_shot(w,p,str(i+2)+'_'+op.replace(' ','_')))
    ui.log('Rotate change, inverse, mirror change, inverse',shots[0]!=shots[1],placed==shots[2],shots[2]!=shots[3],shots[2]==shots[4])
    # Click the only symbol, then use its properties command.
    h=one('TSchEditBox')
    current(w,p)
    choose(w,p)
    old,changed=props(w,p,'before')
    value=''
    if changed:
        current(w,p);command(w,'File/Save')
        choose(w,p)
        value,_=props(w,p,'after')
        ui.log('Read after reopening',value)
    choose(w,p)
    current(w,p);command(w,'Edit/Delete')
    deleted=canvas_shot(w,p,'08_deleted')
    ui.log('Blank restored',initial==deleted)
    if initial==deleted:
        # An asymmetric symbol can distinguish an actual horizontal mirror.
        place(w,p,items,2,'Diode',4)
        choose(w,p)
        for i,op in enumerate(['placed','Mirror','Mirror','Rotate Left','Rotate Right','Delete']):
            current(w,p)
            if i:
                if not any(m[0]=='Edit/'+op and m[3] for m in ui.actions(w)):choose(w,p)
                command(w,'Edit/'+op)
            diode=canvas_shot(w,p,'D'+str(i)+'_'+op.replace(' ','_'))
        parts.select(items,0,4,True)
        ui.log('D5 exact blank match',diode==initial)
    return dict(project=str(p),deleted_to_blank=initial==deleted,before=old,after=value)

