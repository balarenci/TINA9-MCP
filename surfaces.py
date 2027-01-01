import ctypes as c,time
import winui as ui
u=ui.u
def surfaces(w,items):
    # Identify likely toolbar containers by their location relative to the part grid.
    grid=next((i for i in items if i['cls']=='TPartGrid'),None)
    for i in items:
        x,y,r,b=i['rect']
        if r<=x or b<=y:continue
        t=i['cls']
        role=None
        if t=='TPartGrid':role='component-grid'
        elif t=='TTabControl':role='tabs'
        elif t in ('ToolbarWindow32','TToolBar','TCoolBar'):role='toolbar'
        elif t=='TPanel' and grid:
            edge=grid['rect'][1]
            if b<=edge and edge-b<=12 and b-y<=100:role='toolbar-panel'
            elif y<=edge and b>=grid['rect'][3] and b-y<=140:role='component-panel'
        elif t=='TPanel' and ui.caption(w,1)=='TDFWindow' and b-y<=100:role='chart-panel'
        if role:yield dict(i,role=role)
def hints():
    return [ui.caption(h) for h in ui.top() if ('hint' in ui.caption(h,1).lower() or 'tooltip' in ui.caption(h,1).lower()) and ui.caption(h)]
def hover(w,item,offset,limit):
    # No clicks. Stop when the user changes focus or moves the pointer.
    class Point(c.Structure):
        _fields_=[('x',c.c_long),('y',c.c_long)]
    def pos():
        p=Point();ui.require(u.GetCursorPos(c.byref(p)),'Cannot read pointer')
        return p.x,p.y
    def check():
        ui.require(u.GetForegroundWindow()==w and ui.visible(w) and not u.IsIconic(w),'Keep target foreground')
        ui.require(not any(u.GetAsyncKeyState(k)&32768 for k in [1,2,4,16,17,18,27]),'Mouse/key pressed')
    check()
    left,top,right,bottom=item['rect']
    step=max(8,min(18,(bottom-top)//2))
    ui.require(0<=offset<right-left and 1<=limit<=32,'Invalid pixel offset or sample limit')
    orig=last=pos();out=[]
    try:
        for dx in range(offset,right-left,step):
            if len(out)>=limit:break
            check()
            x,y=left+dx,(top+bottom)//2
            owner=u.WindowFromPoint(Point(x,y))
            ui.require(owner==item['control'] or u.IsChild(item['control'],owner),'Covered or moved')
            ui.require(pos()==last and u.SetCursorPos(x,y),'Pointer moved or blocked')
            last=x,y
            time.sleep(.75)
            check()
            ui.require(pos()==last,'Pointer moved')
            out.append(dict(offset=dx,hints=hints()))
    finally:
        if pos()==last and u.GetForegroundWindow()==w:u.SetCursorPos(*orig)
    return dict(samples=out,next_offset=out[-1]["offset"]+step if out[-1]["offset"]+step<right-left else None)

