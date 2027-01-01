"""Collect additional evidence only on an app-created temporary schematic."""
from pathlib import Path
import ctypes as c,time,hashlib
import lab as L
import winui as ui
u=ui.u

def canvas(w,p,out,name):
    L.current(w,p)
    h=L.one('TSchEditBox')
    r=L.wt.RECT()
    ui.require(u.GetClientRect(h,c.byref(r)) and 200<=r.right<=6000 and 180<=r.bottom<=4000,'Unexpected schematic size')
    # Paint the actual VCL canvas after a placement. Avoid including unrelated desktop pixels.
    u.InvalidateRect(h,None,1)
    time.sleep(.24)
    L.current(w,p)
    return L.crop(h,0,0,r.right,r.bottom,out/(name+'.png'))

def snapshot(w,p,out,r):
    L.current(w,p)
    ui.require(p.is_file() and p.parent==out.parent and p.name=='Probe_'+out.parent.name+'.TSC' and out.parent.name.startswith('Lab_'),'Foreign page')
    before=p.stat().st_mtime_ns
    L.command(w,'File/Save')
    for _ in range(20):
        L.current(w,p)
        if p.exists() and p.stat().st_mtime_ns!=before and p.stat().st_size>0:break
        time.sleep(.1)
    else:
        r['project_check']='no update'
        return
    b=p.read_bytes()
    time.sleep(.15)
    if not b or b!=p.read_bytes():
        r['project_check']='unstable file'
        return
    (out/'placed.TSC').write_bytes(b)
    r['project_size']=len(b)
    r['project_hash']=hashlib.sha256(b).hexdigest()
    name=r.get('model','')
    found=name and any(name.encode(enc) in b for enc in ('utf8','utf-16-le'))
    r['project_check']='model string present' if found else 'model string not found'
    ui.log('Saved isolated item',r['icon_id'],r['project_check'],len(b))

