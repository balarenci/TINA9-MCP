"""Round-trip tests in isolated drawings. No changes to the user's source page."""
from pathlib import Path
import csv,time,os,json,tempfile,hashlib,re,traceback
from decimal import Decimal
import batch as B,lab as L,winui as ui,parts,picker
import param_diagnostics as diag
u=ui.u
base=Path(__file__).resolve().parent
def table(name):
    with (base/name).open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    d={r['icon_id']:r for r in rows}
    ui.require(len(rows)==len(d)==234,'Parameter table requires 234 unique entries')
    return d
def plan(a):
    d=table('params.csv');ics={r['icon_id']:r for r in B.icons()}
    ui.require(d.keys()==ics.keys(),'Incomplete inventory')
    ids=a.get('query','').split() or list(d)
    ui.require(len(ids)==len(set(ids)) and set(ids)<=d.keys(),'Invalid icon list')
    ui.require((not a.get('value') and 'model' not in a) or len(ids)==1,'One target per component')
    items=[dict(ics[i],**d[i]) for i in ids]
    if len(items)==1:
        items[0]['diagnostics']=diag.configure(items[0],table('field_profiles.csv')[ids[0]],a)
    return items
def same(v,w):
    if not v or not w:return False
    if v.strip()==w.strip():return True
    def parse(s):
        m=re.fullmatch(r'([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?)\s*([TGMkmunpfaµμ]?)\s*([A-Za-zΩ%]*)',s.strip())
        if not m:return None
        scale={'T':12,'G':9,'M':6,'k':3,'':0,'m':-3,'u':-6,'µ':-6,'μ':-6,'n':-9,'p':-12,'f':-15,'a':-18}
        return (Decimal(m[1].replace(',','.')).scaleb(scale[m[2]]),m[3])
    x,y=parse(v),parse(w)
    return bool(x and y and x==y)
def project(w,p):
    return ui.visible(w) and u.IsWindowEnabled(w) and u.GetForegroundWindow()==w and ui.caption(w).split(' - Schematic Editor')[0].strip(' *').casefold() in (p.name.lower(),p.stem.lower())
def issue(w,p,name):
    L.current(w,p)
    ui.wait(lambda:B.active(w,name),'Unavailable menu '+name,3)
    L.current(w,p)
    L.command(w,name)
def dialog(w,p):
    L.current(w,p)
    for _ in range(3):
        if B.select(w,p) and B.cmd(w,p,'Properties...'):break
        time.sleep(.15)
    else:return 0
    for _ in range(20):
        if u.GetForegroundWindow()!=w:break
        time.sleep(.06)
    time.sleep(.08)
    return B.modal(w)
def locate(h,row):
    L.guard(h)
    grids=[k for k in ui.children(h) if ui.caption(k,1)=='TAttributeGrid']
    if len(grids)!=1:return None
    grid=grids[0];l,t,r,b=L.rect(grid)
    def read():
        editors=[k for k in ui.children(h) if ui.caption(k,1)=='TpiMaskEdit' and u.IsWindowEnabled(k) and ui.caption(u.GetParent(k),1)=='TAttributeEditor']
        if len(editors)!=1:return
        k=editors[0];x,y,rx,by=L.rect(k)
        if l<=x<rx<=r and t<=y<by<=b and abs(y-t-15*row-1)<=2:
            return k,L.read_edit(k)
    result=read()
    if not result and 0<=row<12 and t+15*row+9<b and r-l>=300:
        L.click(h,grid,l+260,t+15*row+8)
        result=read()
    return result
def enter(h,k,old,new,row):
    L.guard(h)
    L.click(h,k,*L.center(k))
    if locate(h,row)!=(k,old):return False
    parts.send(k,0xB1,0,-1)
    for ch in new:
        L.guard(h);parts.send(k,0x102,ord(ch),1)
    time.sleep(.08)
    return L.read_edit(k)==new
def suffix(t):return t.split(' - ',1)[-1].strip()
def read_at(w,p,out,r,stage):
    h=dialog(w,p)
    if not h:
        r['read_error']=stage+'_dialog_missing'
        return ''
    title=ui.caption(h)
    r[stage+'_title']=title
    if ui.caption(h,1)!='TSchPropertyEditor' or suffix(title)!=suffix(r['dialog']) or not diag.identity(r,title):
        r['read_error']=stage+'_identity_mismatch'
        B.close(w,p,h);return ''
    if r.get('expected_shape'):
        shape=locate(h,3)
        r[stage+'_shape']=shape[1] if shape else None
        if not shape or shape[1]!=r['expected_shape']:
            r['read_error']=stage+'_shape_mismatch'
            B.close(w,p,h);return ''
    data=locate(h,r['row'])
    picker.shot(h,out/(stage+'.png'))
    value=data[1] if data else ''
    if not data:r['read_error']=stage+'_row_missing'
    elif not value:r['read_error']=stage+'_value_empty'
    elif r['kind']=='label' and title.partition(' - ')[0]!=value:
        r['read_error']=stage+'_label_title_mismatch'
        value=''
    if r.get('kind') in ('complex','relay','timing'):
        import nested
        value=nested.complex_value(h,data[0],out,r,stage) if data and value==r.get('parent_expected','Complex') else ''
    B.close(w,p,h)
    return value
def label_data(h,r,out,reason,explicit=''):
    r.update(original_field=r.get('field',''),original_value=r.get('before',''),original_reason=reason)
    picker.shot(h,out/'original.png')
    kv=locate(h,0)
    if not kv or not diag.LABEL.fullmatch(kv[1]) or kv[1]!=r['dialog'].partition(' - ')[0]:return
    old=kv[1];new=re.sub(r'\d+$','',old)+'87'
    if new==old:new=re.sub(r'\d+$','',old)+'88'
    if explicit:new=explicit
    if new==old or not diag.LABEL.fullmatch(new):return
    r.update(field='Label',row=0,kind='label',before=old,target=new)
    return kv
def capacitor_string(old):
    # Only replace the leading capacitance token. Keep ESR and ESL verbatim.
    if len(old)>160 or not re.fullmatch(r'C=22[Uu]\s+ESR=[.0-9]+[A-Za-z]*\s+ESL=[.0-9]+[A-Za-z]*(?:\s+IR=[.0-9]+[A-Za-z]*)?',old):return ''
    return old.replace('C=22','C=24',1)

def adjust_target(r,profile,custom):
    # TINA remembers some per-type defaults across icons and new sheets.
    if r['kind'] in ('numeric','text','enum','catalog') and profile['expected'] and profile['target'] and same(r['before'],profile['target']) and not same(profile['expected'],profile['target']):
        if not custom:r.update(reversed_target=True,target=profile['expected'])
        return profile['target']
    return profile['expected']
def edit(w,p,out,r,profile,custom):
    h=dialog(w,p)
    if not h:
        r.update(status='unsupported',error='Properties unavailable');return False
    title=ui.caption(h)
    if ui.caption(h,1)!='TSchPropertyEditor' or suffix(title)!=suffix(r['dialog']) or not diag.identity(r,title):
        r.update(status='unsupported',error='Different property dialog: '+title)
        B.close(w,p,h);return False
    r.update(dialog=title,field=profile['field'],row=int(profile['row']),kind=profile['kind'],target=custom or profile['target'])
    kv=locate(h,r['row'])
    r['before']=kv[1] if kv else ''
    if diag.shape_profile(profile):
        if not kv or kv[1]!=profile['expected'] or not r.get('expected_model'):
            r.update(status='unsupported',error='Model or shape mismatch',read_error='before_shape_mismatch')
            B.close(w,p,h);return False
        r['shape']=kv[1]
        extra=locate(h,5)
        picker.shot(h,out/'macro_row.png')
        r['macro_parameters']=extra[1] if extra else None
        profile=dict(profile,note=('SubCkt-Parameters not editable in property grid' if not extra else 'SubCkt-Parameters empty' if not extra[1] else 'SubCkt-Parameters needs explicit mapping'))
        if custom and not custom.startswith('Label='):
            target=diag.replace_first(r['macro_parameters'],custom)
            if not target:
                r.update(status='read_only',error='Unavailable, mismatched or unchanged macro first term',
                         read_error='macro_row_missing' if not extra else 'macro_empty' if not extra[1] else 'macro_term_mismatch')
                B.close(w,p,h);return False
            kv=extra
            profile=dict(profile,kind='text',field='SubCkt-Parameters',row='5',expected=kv[1],target=target)
            r.update(row=5,kind='text',field=profile['field'],before=kv[1],target=target)
        else:kv=locate(h,3)
    if custom.startswith('Label='):
        kv=label_data(h,r,out,'Explicit label request',custom[6:])
        if not kv:
            r.update(status='read_only',error='Missing, unchanged or mismatched label')
            B.close(w,p,h);return False
    if r['icon_id']=='06-24' and kv:
        new=capacitor_string(kv[1])
        if new:
            if custom:new=custom if custom.startswith('C=') else 'C='+custom+' '+kv[1].partition(' ')[2]
            profile=dict(profile,expected=kv[1],target=new,kind='text')
            r.update(target=new,kind='text')
    import nested
    child_ok=False
    if kv and r['icon_id'] in nested.IDS|nested.RELAY|{'09-09'} and kv[1]==profile['expected']:
        child_ok=bool(nested.complex_value(h,kv[0],out,r,'before',custom))
    elif kv and not custom and kv[1]==profile['expected'] and r['icon_id'] in nested.CAT and profile['kind']!='catalog':
        nested.probe(h,kv[0],out,r)
    expected=adjust_target(r,profile,custom)
    why=''
    if child_ok or r['kind']=='label':pass
    elif r['kind'] not in ('numeric','enum','text','catalog') or not r['target']:why=profile.get('note') or 'No supported direct field'
    elif not kv or not same(kv[1],expected):why='Reference value or row differs'
    elif same(kv[1],r['target']):why='Unchanged target'
    if why and not custom:
        kv=label_data(h,r,out,why)
    if not kv or (why and custom):
        r.update(status='read_only' if r['before'] else 'unsupported',error=why)
        picker.shot(h,out/'before.png');B.close(w,p,h);return False
    if not child_ok:picker.shot(h,out/'before.png')
    k,old=kv
    if child_ok:ok=True
    elif (r['icon_id'] in nested.MACRO or r.get('expected_model')) and r['kind']=='text':
        reason='Macro Parameter Editor value not confirmed'
        ok=nested.macro_value(h,k,out,r)
    elif r['kind'] in ('enum','catalog'):
        if r['kind']=='catalog':
            import param_catalog
            child=nested.open_child(h,k,out,r)
            ok,reason=False,'Catalog not recognized'
            if child:
                selector=param_catalog.select_pin if r['icon_id']=='13-29' else param_catalog.select
                ok,reason=selector(child,old,r['target'],out)
                nested.finish(h,child,ok)
                if ok and L.read_edit(k)!=r['target']:ok,reason=False,'Catalog did not update parent'
        else:
            from param_choice import choose
            ok,reason=choose(h,k,old,r['target'],out)
        if not ok and not custom:
            B.close(w,p,h)
            h=dialog(w,p)
            ui.require(h and ui.caption(h)==title,'Enum recovery mismatch')
            fallback=label_data(h,r,out,reason)
            if fallback:
                k,old=fallback
                picker.shot(h,out/'before.png')
                ok=enter(h,k,old,r['target'],0)
    else:
        reason='Value rejected by input control'
        ok=enter(h,k,old,r['target'],r['row'])
    if not ok:
        r.update(status='failed',error=reason)
        B.close(w,p,h);return False
    B.close(w,p,h,True)
    if not B.finish_edit(w,p,h,title,r):
        r.update(status='failed',error='Validation rejected');return False
    r['after']=read_at(w,p,out,r,'after')
    if not same(r['after'],r['target']) or same(r['before'],r['after']):
        r.update(status='failed',error='Readback differs before saving');return False
    return True
def persist(w,p,out,r):
    old=p.stat().st_mtime_ns
    issue(w,p,'File/Save')
    ui.wait(lambda:p.exists() and p.stat().st_mtime_ns!=old and p.stat().st_size>0,'No saved update',5)
    L.current(w,p)
    data=p.read_bytes()
    time.sleep(.14)
    ui.require(data and data==p.read_bytes(),'Unstable save')
    (out/'saved.TSC').write_bytes(data)
    r['sha256']=hashlib.sha256(data).hexdigest()
    # A unique filename and title force a second document, even on an MDI editor.
    other=out/('Recheck_'+out.name+'.TSC')
    with other.open('xb') as fp:fp.write(data)
    r['tsc']=other.name
    issue(w,p,'File/Open...')
    ui.filebox(other)
    ui.wait(lambda:project(w,other),'Copy did not open in TINA',8)
    time.sleep(.3)
    L.current(w,other)
    r['reopened']=read_at(w,other,out,r,'reopen')
    after=other.read_bytes()
    (out/'reopened.TSC').write_bytes(after)
    if data==after and same(r['reopened'],r['target']) and same(r['after'],r['reopened']) and not same(r['before'],r['reopened']) and not diag.verification_error(r):
        r['status']='label_only' if r['kind']=='label' else 'passed'
    else:r.update(status='failed',error='Disk round-trip mismatch')
    checkpoint(out,r)
    issue(w,other,'File/Close')
    ui.wait(lambda:project(w,p),'Scratch page not active after closing copy',4)
    L.current(w,p)
def checkpoint(out,r):
    r['diagnosis']=diag.diagnosis(r)
    tmp=out/'result.tmp'
    tmp.write_text(json.dumps(r,ensure_ascii=False,indent=2),'utf8')
    tmp.replace(out/'result.json')
def _run(w,items,root,a):
    seq=plan(a)
    custom=a.get('value','')
    if custom:ui.require(re.fullmatch(r'[a-zA-Z0-9_.+,%=#µμΩ -]{1,96}',custom),'Invalid input')
    if not a.get('execute'):
        reply=dict(count=len(seq),preview='New isolated schematic. Reopen saved copy for verification.')
        if len(seq)==1:
            profile=table('field_profiles.csv')[seq[0]['icon_id']]
            reply.update(profile=profile,model=seq[0]['model'],requested=custom or profile['target'],
                         diagnostics=seq[0]['diagnostics'])
        return reply
    root.mkdir(parents=True,exist_ok=True)
    p=L.create(w,root)
    completed=0
    for i in seq:
        if (root/'STOP').exists():break
        key=i['icon_id']
        profile=table('field_profiles.csv')[key]
        out=Path(tempfile.mkdtemp(prefix='Case_'+key+'_',dir=root))
        r={k:i[k] for k in ('icon_id','hint','category','model','dialog')}
        r['request_mode']=i.get('diagnostics',{}).get('mode','automatic')
        if diag.shape_profile(profile):
            r.update(expected_model=i['model'],expected_shape=profile['expected'])
        r.update(folder=out.name,status='running',lab=p.parent.name)
        (out/'start.json').write_text(json.dumps(r),'utf8')
        ui.log('Start',key,r['hint'],r['model'])
        try:
            L.current(w,p)
            if B.select(w,p):
                time.sleep(.8)
                ui.require(not B.select(w,p),'Test page not empty')
            B.attempt(w,p,items,i,out,r,None,dict(picker=bool(r['model']),value=r['model'],parameter_test=True))
            if r.get('place')!='selected object':
                r.update(status='unsupported',error='Placement: '+str(r.get('place')))
            elif edit(w,p,out,r,profile,custom):
                persist(w,p,out,r)
            checkpoint(out,r)
            L.current(w,p)
            selected=B.select(w,p)
            if not selected and r.get('place')=='selected object':
                time.sleep(.48)
                selected=B.select(w,p)
            if selected:B.clear_page(w,p)
            if B.select(w,p):
                time.sleep(.48)
                ui.require(not B.select(w,p),'Scratch page not empty after item')
            completed+=1
        except Exception as exc:
            if r['status']=='running':r.update(status='interrupted',error=str(exc))
            else:r['cleanup_error']=str(exc)
            ui.log(traceback.format_exc());raise
        finally:
            checkpoint(out,r)
            ui.log('Result',key,r['status'],r.get('field',''),r.get('before',''),r.get('after',''),r.get('reopened',''),r.get('error',''))
    return dict(completed=completed,workspace=str(root))



def run(w,items,root,a):
    # Keep the original V025/V026 timings outside a verified parameter request.
    previous=getattr(ui,'parameter_mode',False)
    try:
        ui.parameter_mode=bool(a.get('execute'))
        return _run(w,items,root,a)
    finally:ui.parameter_mode=previous
