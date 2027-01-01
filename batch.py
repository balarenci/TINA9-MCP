"""TINA 9.3 English lab-only component audit."""
import csv,json,time,re,traceback,os
from pathlib import Path
import lab as L,winui as ui,parts,surfaces
from decimal import Decimal
u=ui.u
base=Path(__file__).resolve().parent
def icons():
    with (base/'TINA9_Icon_Map.csv').open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    ui.require(len(rows)==len({i['icon_id'] for i in rows})==234 and len({i['tab'] for i in rows})==14,'Bad icon index')
    for i in rows:ui.require(i['icon_id']==f"{int(i['tab']):02}-{int(i['slot']):02}",'Bad ID')
    return rows
def target(v):
    m=re.fullmatch(r'([0-9]{1,8}(?:[.,][0-9]{1,8})?)\s*([fpnumkKMGTVFAHWRΩ%]*)',v)
    if not m:return ''
    n=Decimal(m[1].replace(',','.'))
    if not n:return ''
    a=format(n*Decimal('1.1'),'f').rstrip('0').rstrip('.')
    return (a.replace('.',',') if ',' in v else a)+m[2]
def test_value(name,v):
    if name in ('Ascii Key','Hex Key','Hex KeyPad'):
        if not v.isdigit():return ''
        maximum=126 if name=='Ascii Key' else 15
        if not 0<=int(v)<=maximum:return ''
        return str(int(v)+1 if int(v)<maximum else int(v)-1)
    if name=='Fuse' and v=='1.25A':return '1.5'
    if name in ('Battery','Voltage Source','Bulb','Motor'):return target(v)
    if re.fullmatch(r'[0-9]+',v):
        return str(int(v)+1) if 0<int(v)<65535 else ''
    return target(v)

def finish_edit(w,p,h,title,r):
    for _ in range(12):
        if u.GetForegroundWindow()==w and u.IsWindowEnabled(w):
            L.current(w,p);return True
        if u.GetForegroundWindow()!=h:break
        time.sleep(.1)
    f=u.GetForegroundWindow()
    if f!=h and ui.visible(f) and ui.caption(f,1) in ('#32770','TMessageForm','TForm') and u.GetWindow(f,4)==h:
        buttons=[k for k in ui.children(f) if ui.caption(k,1).lower() in ('button','tbutton','tbitbtn') and u.IsWindowEnabled(k)]
        if len(buttons)==1 and ui.caption(buttons[0]).replace('&','').lower()=='ok':
            L.guard(f);r['error']='validation message '+ui.caption(f)
            ui.post(buttons[0],245);time.sleep(.4)
    if u.GetForegroundWindow()==h and ui.visible(h) and ui.caption(h)==title and ui.caption(h,1)=='TSchPropertyEditor' and not u.IsWindowEnabled(w):
        r['write']='rejected or still open'
        close(w,p,h);return False
    raise RuntimeError('Unexpected dialog after edit: '+ui.caption(u.GetForegroundWindow(),1))

def clear_page(w,p):
    for attempt in range(3):
        L.current(w,p)
        if not cmd(w,p,'Delete'):
            time.sleep(.45)
            if not select(w,p):
                time.sleep(.35)
                if not select(w,p):
                    if attempt:return
                    raise RuntimeError('Selection lost before first delete')
            continue
        time.sleep(.4+attempt*.25)
        L.current(w,p)
        if not select(w,p):
            time.sleep(.2)
            if not select(w,p):return
    raise RuntimeError('Objects remain after three checks')

def active(w,path):
    return any(a==path and b and ok for a,_,_,b,ok in ui.actions(w))
def cmd(w,p,path):
    L.current(w,p)
    hits=[i for a,i,_,b,ok in ui.actions(w) if a=='Edit/'+path and b and ok]
    if len(hits)!=1:return False
    ui.post(w,273,hits[0]);time.sleep(.09 if getattr(ui,'parameter_mode',False) else .18)
    return True
def modal(w):
    h=u.GetForegroundWindow()
    if h==w and u.IsWindowEnabled(w):return 0
    ui.require(h!=w and ui.visible(h) and ui.pid(h)==ui.process and u.GetWindow(h,4) in (w,u.GetWindow(w,4),u.GetAncestor(w,3),ui.editor) and not u.IsWindowEnabled(w),'Focus lost or unknown owner')
    L.guard(h)
    return h
def close(w,p,h,ok=False):
    L.guard(h)
    buttons=[k for k in ui.children(h) if ui.caption(k,1).lower() in ('tbutton','tbitbtn','button') and ui.caption(k).replace('&','').strip().lower()==('ok' if ok else 'cancel') and u.IsWindowEnabled(k)]
    if len(buttons)==1:ui.post(buttons[0],245)
    elif not ok:L.esc(h)
    else:raise RuntimeError('No unique OK')
    if getattr(ui,'parameter_mode',False):
        time.sleep(.10)
        if not ok:ui.wait(lambda:u.GetForegroundWindow()==w and u.IsWindowEnabled(w),'Cancel did not return to lab',2)
    else:time.sleep(.28)
    if not ok:L.current(w,p)
def field(h):
    if ui.caption(h,1)!='TSchPropertyEditor':return
    kids=ui.children(h)
    grids=[k for k in kids if ui.caption(k,1)=='TAttributeGrid']
    edits=[k for k in kids if ui.caption(k,1)=='TpiMaskEdit' and ui.caption(u.GetParent(k),1)=='TAttributeEditor' and u.IsWindowEnabled(k)]
    if len(grids)!=1 or len(edits)!=1:return
    k=edits[0];g=grids[0]
    x,y,r,b=L.rect(g);a,t,c,d=L.rect(k)
    if not (x<a<c<=r and y+16<=t<d<=b):return
    return k,t-y,L.read_edit(k)
def select(w,p):
    for delay in (.15,.3,.6,1):
        if cmd(w,p,'Select All'):break
        time.sleep(delay)
    else:raise RuntimeError('Select All unavailable')
    time.sleep(.06 if getattr(ui,'parameter_mode',False) else .12)
    L.current(w,p)
    return active(w,'Edit/Delete')
def properties(w,p,out,r):
    if not select(w,p) or not cmd(w,p,'Properties...'):return
    time.sleep(.2)
    h=modal(w)
    if not h:return
    title=ui.caption(h)
    r['dialog']=title
    if ui.caption(h,1)!='TSchPropertyEditor':
        r['read']='other dialog';close(w,p,h);return
    for stage in ('before','after'):
        L.guard(h)
        rc=L.wt.RECT();u.GetClientRect(h,L.c.byref(rc))
        if 0<rc.right<=1600 and 0<rc.bottom<=1100:L.crop(h,0,0,rc.right,rc.bottom,out/(stage+'.png'))
        f=field(h)
        if not f:
            if stage=='before':r['read']='no active value'
            close(w,p,h);return
        k,dy,v=f;r[stage]=v
        if stage=='after':
            if ui.caption(h)==title and dy==r['row_y'] and v.replace(',','.')==r['requested'].replace(',','.') and v!=r['before']:r['write']='readback matched'
            close(w,p,h);return
        r['row_y']=dy;r['read']='active value' if v else 'empty'
        new='2.2k' if L.get_field(h) and v=='1k' else test_value(r['hint'],v)
        if not new:
            r['write']='unsupported value';close(w,p,h);return
        r['requested']=new
        L.click(h,k,*L.center(k))
        if field(h)!=f:close(w,p,h);return
        parts.send(k,0xB1,0,-1)
        for ch in new:
            L.guard(h);parts.send(k,0x102,ord(ch),1)
        time.sleep(.08)
        if L.read_edit(k)!=new:
            r['write']='input rejected';close(w,p,h);return
        r['write']='unverified'
        close(w,p,h,True)
        if not finish_edit(w,p,h,title,r):return
        if not select(w,p) or not cmd(w,p,'Properties...'):return
        time.sleep(.18);h=modal(w)
        if not h:return
        if ui.caption(h,1)!='TSchPropertyEditor' or ui.caption(h)!=title:
            close(w,p,h);return
def shot(w,p,out,name):
    L.current(w,p)
    h=L.one('TSchEditBox');x,y=L.center(h);l,t,_,_=L.rect(h)
    return L.crop(h,x-l-170,y-t-125,340,250,out/(name+'.png'))
def attempt(w,p,items,i,out,r,blank,a):
    L.current(w,p)
    review=os.environ.get('TINA9_PICK_MODE')=='review' and a.get('picker')
    if review:
        import placement
        baseline=placement.canvas(w,p,out,'canvas_empty')
    parts.select(items,int(i['tab']),parts.state(items)['index'],True)
    grid=L.one('TPartGrid');x,y,b,d=L.rect(grid)
    x+=18+int(i['slot'])*33
    ui.require(d-y==34 and x<b,'Grid layout mismatch')
    y=(y+d)//2
    L.move(w,grid,x,y)
    for _ in range(16):
        time.sleep(.08)
        if surfaces.hints()==[i['hint']]:break
    else:r['place']='hint mismatch';return
    r['hint_verified']=True
    L.click(w,grid,x,y)
    h=modal(w)
    if not h:
        L.current(w,p)
        canvas=L.one('TSchEditBox')
        L.click(w,canvas,*L.center(canvas))
        h=modal(w)
    if h and a.get('picker'):
        import picker
        model=a.get('value','')
        if review:
            requested=json.loads(os.environ['TINA9_REVIEW_MODELS'])
            model=requested[i['icon_id']]
            ui.require(isinstance(model,str) and model,'No exact model for review')
        if not picker.choose(w,p,h,out,r,model,a.get('probe',False)):
            r['place']='dialog cancelled';L.esc(w);return
        canvas=L.one('TSchEditBox')
        if a.get("picker"):
            # Move away from the closing dialog, then settle over the insertion point.
            L.current(w,p)
            x0,y0=L.center(canvas)
            L.move(w,canvas,x0-90,y0-70);time.sleep(.35)
            L.move(w,canvas,x0-30,y0-20);time.sleep(.3)
        L.click(w,canvas,*L.center(canvas))
        h=modal(w)
    if h:
        r['dialog']=ui.caption(h,1)+' '+ui.caption(h);r['place']='dialog cancelled'
        close(w,p,h)
    L.current(w,p);L.esc(w)
    canvas=L.one('TSchEditBox');x,y=L.center(canvas)
    L.move(w,canvas,x+205,y+155)
    if not select(w,p):
        if not h:r['place']='no selectable object'
        return
    if a.get('parameter_test'):
        r['place']='selected object'
        return
    if review:
        r['full_canvas_changed']=placement.canvas(w,p,out,'canvas_placed')!=baseline
        placement.snapshot(w,p,out,r)
        select(w,p)
    elif a.get('picker'):
        L.current(w,p)
        u.InvalidateRect(canvas,None,1)
        time.sleep(.24)
    prev=shot(w,p,out,'placed')
    r['place']='selected + image' if prev!=blank else 'selection only'
    if review:
        # Inspect the as-placed object before any transformation, without changing values.
        if select(w,p) and cmd(w,p,'Properties...'):
            time.sleep(.4)
            hh=modal(w)
            if hh:
                r['dialog']=ui.caption(hh)
                r['dialog_class']=ui.caption(hh,1)
                if ui.caption(hh,1)=='TSchPropertyEditor':
                    picker.shot(hh,out/'before.png')
                close(w,p,hh)
        return
    for op,key in [('Rotate Left','left'),('Rotate Right','right'),('Mirror','mirror'),('Mirror','mirror_back')]:
        if not active(w,'Edit/'+op):select(w,p)
        if not cmd(w,p,op):r[key]='disabled';continue
        now=shot(w,p,out,key)
        r[key]='image changed' if now!=prev else 'visually unchanged'
        prev=now
    properties(w,p,out,r)
def run(w,items,root,a):
    selected=a.get('query','').split()
    rows=icons()
    if selected:
        ui.require(set(selected)<={r['icon_id'] for r in rows},'Unknown icon')
        rows=[r for r in rows if r['icon_id'] in selected]
    if not a.get('execute'):return dict(count=len(rows),preview='New disposable project only')
    if a.get('picker'):
        # Only cancel a pending placement on one of our own disposable pages.
        stem=ui.caption(w).split(' - Schematic Editor')[0].strip(' *')
        if re.fullmatch(r'Probe_Lab_[a-zA-Z0-9_-]+',stem):
            last=root/stem[6:]/(stem+'.TSC')
            if last.is_file():
                L.current(w,last);L.esc(w);L.current(w,last)
        for _ in range(16):
            L.guard(w)
            if active(w,'File/New'):break
            time.sleep(.2)
        else:raise RuntimeError('File/New disabled; finish active operation')
    p=L.create(w,root);folder=p.parent
    blank=shot(w,p,folder,'blank')
    ui.require(not select(w,p),'New page not empty')
    n=0
    for i in rows:
        if (root/'STOP').exists():break
        out=folder/i['icon_id'];out.mkdir()
        r={k:i[k] for k in ('icon_id','category','hint')}
        r.update(dict.fromkeys('place left right mirror mirror_back read write delete'.split(),'untested'))
        r.update(status='running',lab=folder.name)
        (out/'start.json').write_text(json.dumps(r),'utf8')
        try:
            attempt(w,p,items,i,out,r,blank,a)
            L.current(w,p);L.esc(w)
            if select(w,p):
                clear_page(w,p)
                r['delete']='no selection'
                if shot(w,p,out,'deleted')==blank:r['delete']='blank match'
                if r.get('full_canvas_changed') is not None:
                    import placement
                    placement.canvas(w,p,out,'canvas_deleted')
            elif r['place'] in ('selected + image','selection only'):raise RuntimeError('Lost selection before delete')
            r['status']='recorded'
        except Exception as e:
            r.update(status='interrupted',error=str(e))
            ui.log(traceback.format_exc())
            raise
        finally:
            with (folder/'results.jsonl').open('a',encoding='utf8') as f:
                print(json.dumps(r),file=f,flush=True);os.fsync(f.fileno())
            ui.log(i['icon_id'],r['status'],r['place'],r['write'])
        n+=1
    return dict(folder=str(folder),recorded=n)

