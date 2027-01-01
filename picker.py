"""Select a real component only from a known foreground TINA picker."""
import ctypes as c, json,time,csv
from pathlib import Path
import lab as L,winui as ui,parts
u=ui.u
base=Path(__file__).resolve().parent
def catalog():
    with (base/'pickers.csv').open(encoding='utf-8-sig') as f:
        rows={i['icon_id']:i['dialog'] for i in csv.DictReader(f)}
    ui.require(len(rows)==80,'Incomplete picker inventory')
    return rows
def shot(h,file):
    L.guard(h)
    rect=L.wt.RECT();u.GetClientRect(h,c.byref(rect))
    L.crop(h,0,0,min(1800,rect.right),min(1200,rect.bottom),file)
def inventory(h,out):
    L.guard(h)
    ks=ui.children(h)
    coords=L.rect(h)
    data=[]
    for k in ks:
        a,b,x,y=L.rect(k)
        cls=ui.caption(k,1)
        row=dict(cls=cls,label=ui.caption(k)[:120],rect=[a-coords[0],b-coords[1],x-a,y-b],enabled=bool(u.IsWindowEnabled(k)))
        if 'listbox' in cls.lower():
            row.update(count=parts.send(k,0x18B),index=parts.send(k,0x188))
        data.append(row)
    (out/'controls.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    shot(h,out/'picker.png')
    return ks
def value(k,index):
    if index<0:return ''
    size=parts.send(k,0x18A,index)
    if not 0<size<8192:return ''
    buf=c.create_unicode_buffer(8192)
    if parts.send(k,0x189,index,buf)<0:return ''
    return buf.value.strip()
def choose(w,p,h,out,r,exact='',probe=False):
    import batch
    title=ui.caption(h,1)+' '+ui.caption(h)
    r['picker']=title
    if title!=catalog().get(r['icon_id']):
        raise RuntimeError('Unexpected picker: '+title)
    time.sleep(.18)
    controls=inventory(h,out)
    boxes=[k for k in controls if 'listbox' in ui.caption(k,1).lower() and u.IsWindowEnabled(k) and 0<parts.send(k,0x18B)<100000]
    if probe or len(boxes)!=1:
        r['selection']='inspection only' if probe else 'unknown list'
        batch.close(w,p,h);return False
    k=boxes[0]
    count=parts.send(k,0x18B)
    old=parts.send(k,0x188)
    index=1 if count>1 and old==0 else 0
    if exact:
        index=next((i for i in range(count) if value(k,i)==exact),-1)
    if index<0:
        r['selection']='name missing';batch.close(w,p,h);return False
    r.update(count=count,index=index)
    L.guard(h)
    parts.send(k,0x197,index)
    rc=L.wt.RECT()
    ui.require(parts.send(k,0x198,index,c.byref(rc))>=0,'Bad row')
    pt=L.wt.POINT(max(5,min(rc.right-5,40)),(rc.top+rc.bottom)//2)
    u.ClientToScreen(k,c.byref(pt))
    name=value(k,index)
    if not name or (exact and name!=exact):
        r['selection']='unreadable or changed';batch.close(w,p,h);return False
    r['model']=name
    single=title.startswith('TPartPicker ')
    if single:
        # TPartPicker has only Cancel. Identify the visible row before the click destroys it.
        L.guard(h)
        shot(h,out/'picker.png')
    ui.log('List choice',title,index,count,name)
    L.click(h,k,pt.x,pt.y)
    for _ in range(25):
        if u.GetForegroundWindow()==w and u.IsWindowEnabled(w):
            L.current(w,p)
            r['selection']='click accepted'
            return True
        if not single and u.GetForegroundWindow()==h:break
        time.sleep(.08)
    if u.GetForegroundWindow()!=h:
        extra=batch.modal(w)
        if extra and ui.caption(extra,1) in ('TMacroPicker','TPartPicker','TSchPropertyEditor'):
            r['selection']='secondary dialog'
            r['dialog']=ui.caption(extra)
            batch.close(w,p,extra)
            return False
    L.guard(h)
    actual=parts.send(k,0x188)
    model=value(k,actual)
    r['model']=model
    shot(h,out/'picker.png')
    if actual!=index or model!=name or (exact and model!=exact):
        r['selection']='mismatch';batch.close(w,p,h);return False
    r['selection']='row confirmed' if model else 'index only'
    buttons=[k for k in ui.children(h) if ui.caption(k,1).lower() in ('tbitbtn','tbutton','tapbitbtn','button') and ui.clean(ui.caption(k)).lower() in ('ok','select','insert') and u.IsWindowEnabled(k)]
    if len(buttons)!=1:
        r['selection']='no confirm button';batch.close(w,p,h);return False
    L.guard(h);ui.post(buttons[0],245)
    for _ in range(40):
        time.sleep(.1)
        if u.GetForegroundWindow()==w and u.IsWindowEnabled(w):break
    if u.GetForegroundWindow()==h:
        r['selection']='not accepted';batch.close(w,p,h);return False
    L.current(w,p)
    return True

