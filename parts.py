"""Read native tab selection and combo items. No process memory access."""
import ctypes as c,time
import winui as ui
u=ui.u
def send(h,m,x=0,y=0):
    v=c.c_ssize_t()
    c.set_last_error(0)
    if not u.SendMessageTimeoutW(h,m,x,y,2,1200,c.byref(v)):raise c.WinError(c.get_last_error())
    return v.value
def unique(items):
    ui.require(len(items)==1,'No unique control')
    return items[0]
def layout(items):
    grid=unique([i for i in items if i['cls']=='TPartGrid'])
    y=grid['rect'][3]
    tab=unique([i for i in items if i['cls']=='TTabControl' and -3<=i['rect'][1]-y<16])
    combos=sorted([i for i in items if i['cls']=='TComboBox' and i['rect'][3]<=grid['rect'][1]],key=lambda i:i['rect'][0])
    ui.require(len(combos)==2,'Expected zoom and component combo')
    return tab['control'],[i['control'] for i in combos]
def names(combo):
    count=send(combo,0x146)
    ui.require(0<=count<=5000,'Invalid item count')
    result=[]
    for i in range(count):
        size=send(combo,0x149,i)
        ui.require(0<=size<16384,'Bad component length')
        buf=c.create_unicode_buffer(16384)
        ui.require(send(combo,0x148,i,buf)>=0,'Component read failed')
        result.append(buf.value)
    return result
def state(items):
    tab,combos=layout(items)
    count=send(tab,0x1304);index=send(tab,0x130b)
    ui.require(0<=index<count<=256,'Invalid tab state')
    return dict(tab=tab,count=count,index=index)
def snapshot(items):
    s=state(items)
    s['components']=names(layout(items)[1][1])
    ui.require(s['index']==state(items)['index'],'Tab changed during read')
    return s
def select(items,index,expected,execute):
    s=state(items)
    ui.require(s['index']==expected and 0<=index<s['count'],'Unexpected or invalid category')
    if not execute:return dict(preview=index,current=s)
    tab=s['tab']
    while s['index']!=index:
        direction=1 if index>s['index'] else -1
        key=39 if direction==1 else 37
        ui.require(ui.visible(tab) and u.IsWindowEnabled(ui.editor),'Tab no longer available')
        send(tab,256,key,1)
        send(tab,257,key,-1073741823)
        time.sleep(.22)
        new=state(items)
        ui.require(new['index']==s['index']+direction,'Category did not advance one step')
        s=new
    return s

