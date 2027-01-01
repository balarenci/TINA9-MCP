"""Inspect known complex-valued attributes on the disposable lab sheet."""
import json,time,parts,hashlib
import winui as ui,lab as L,picker
import param_diagnostics as diag
u=ui.u
IDS={'00-19'}|{'11-%02d'%i for i in range(3,13)}|{'13-%02d'%i for i in range(16,24)}
MACRO={'06-09','06-24','13-27'}
RELAY={'01-%02d'%n for n in range(14,20)}
CAT={'00-18','04-21','10-03','09-09','13-04','13-29'}|RELAY
def dots(a,box):
    x,y,r,b=box
    l,t,right,bt=L.rect(a)
    origin=L.wt.POINT()
    if not u.ClientToScreen(a,L.c.byref(origin)):return
    width,height,pixels=L.gc.raster(a)
    def dark(px,py):
        x,y=px-origin.x,py-origin.y
        if not (0<=x<width and 0<=y<height):return False
        off=4*(x+y*width)
        return max(pixels[off:off+3])<64
    for cx in range(right-11,right-4):
        for cy in range((y+b)//2-2,(y+b)//2+6):
            if all(dark(cx+i,cy+j)==(i in (-4,-3,-1,0,2,3)) for i in range(-5,5) for j in range(2)):
                return cx,cy
def buttons(d,label):
    return [k for k in ui.children(d) if ui.caption(k,1).lower() in ('tbutton','button','tbitbtn','tapbitbtn') and u.IsWindowEnabled(k) and ui.caption(k).replace('&','').strip().lower()==label]
def open_child(h,k,out,r,stage='before'):
    L.guard(h)
    macro = r['icon_id'] in MACRO
    if r.get('expected_model'):
        if not (r.get('request_mode')=='macro_first_term' and r.get('expected_shape')
                and r.get('shape')==r['expected_shape'] and diag.identity(r,ui.caption(h))
                and r.get('field')=='SubCkt-Parameters' and r.get('kind')=='text'):
            return
        macro=True
    if not ((macro or r['icon_id'] in (IDS|CAT)) and r['row']==(5 if macro else 3) and ui.caption(h,1)=='TSchPropertyEditor' and ui.caption(h)==r['dialog'] and L.read_edit(k)==('Complex' if r['icon_id'] in IDS else r.get('parent_expected',r['before']))):return
    a=u.GetParent(k)
    if not (ui.caption(a,1)=='TAttributeEditor' and u.IsChild(h,a)):return
    point=dots(a,L.rect(k))
    info=dict(edit=L.rect(k),editor=L.rect(a),point=point)
    dest=out/('nested' if stage=='before' else 'nested_'+stage)
    dest.mkdir(exist_ok=True)
    def log():(dest/'dialog.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
    log()
    if not point:return
    old=set(ui.top())
    L.click(h,a,*point)
    time.sleep(.15)
    d=u.GetForegroundWindow()
    if d==h and u.IsWindowEnabled(h):return
    ui.require(d not in old and ui.pid(d)==ui.process and ui.visible(d) and u.IsWindow(h) and not u.IsWindowEnabled(h),'New editor not verified')
    L.guard(d)
    info.update(cls=ui.caption(d,1),title=ui.caption(d),owner=u.GetWindow(d,4),parent=h,application=u.GetWindow(h,4))
    log()
    ks=picker.inventory(d,dest)
    info.update(values=[(ui.caption(z,1),L.read_edit(z)) for z in ks if ui.caption(z,1).lower().endswith('edit')])
    log()
    ui.require(u.GetWindow(d,4) in (h,u.GetWindow(h,4),ui.editor,u.GetAncestor(h,3)),'Unexpected nested editor owner')
    return d
def finish(h,d,save=False):
    buttons_found=buttons(d,'ok' if save else 'cancel')
    ui.require(len(buttons_found)==1,'Expected one nested button')
    L.guard(d)
    ui.post(buttons_found[0],245)
    ui.wait(lambda:u.GetForegroundWindow()==h and u.IsWindowEnabled(h),'Nested window did not return to properties',4)
    L.guard(h)
def probe(h,k,out,r):
    d=open_child(h,k,out,r)
    if d:
        if ui.caption(d,1)=='TCatalogEditorDlg':
            import param_catalog
            param_catalog.select(d,r['before'],'',out)
        finish(h,d)
def real_box(d,out,stage):
    if ui.caption(d,1)!='TCplxForm' or ui.caption(d)!='Parameter Editor':return
    controls=ui.children(d)
    grid=[z for z in controls if ui.caption(z,1)=='TAttributeGrid']
    radio=[z for z in controls if ui.caption(z)=='Real and imaginary part' and ui.caption(z,1)=='TGroupButton']
    if len(grid)!=1 or len(radio)!=1 or parts.send(radio[0],0xf0)!=1:return
    g=grid[0]
    l,t,x,b=L.rect(g)
    if x-l!=282 or b-t!=182:return
    # Confirm the visible Real part and Imaginary part captions before editing.
    w,ht,rgb=L.gc.raster(g)
    if w<137 or ht<45:return
    labels=bytes(rgb[(y*w+x)*4+c] for y in range(19,45) for x in range(8,137) for c in (2,1,0))
    fingerprint=hashlib.sha256(labels).hexdigest()
    (out/(stage+'_rows.txt')).write_text(fingerprint,'ascii')
    if fingerprint!='3f4e4a53cc5be3d67145d6a2a6e0b6aa7dd5a79f0072b42097498db9aa2fd304':return
    L.click(d,g,l+178,t+24)
    boxes=[z for z in ui.children(d) if ui.caption(z,1)=='TpiMaskEdit' and u.IsChild(g,z) and u.IsWindowEnabled(z)]
    if len(boxes)!=1:return
    z=boxes[0]
    a,top,c,bot=L.rect(z)
    (out/(stage+'_box.txt')).write_text(str((a-l,top-t,c-l,bot-t)),'ascii')
    if not (14<=top-t<=20 and l+130<a<c<=x and top<bot<=t+34):return
    return z,L.read_edit(z)
def complex_value(h,k,out,r,stage,custom=''):
    d=open_child(h,k,out,r,stage)
    if not d:return ''
    ram=r['icon_id']=='09-09'
    relay=r['icon_id'] in RELAY
    kv=relay_box(d,out,stage,ram) if relay or ram else real_box(d,out,stage)
    picker.shot(d,out/(stage+'.png'))
    if not kv:
        finish(h,d);return ''
    z,v=kv
    if stage!='before':
        finish(h,d);return v
    if v not in (('650n','660n') if ram else ('100','110') if relay else ('0','1','0.5','1.1')):
        finish(h,d);return ''
    target=custom or {'0':'0.5','0.5':'0','1':'1.1','1.1':'1','100':'110','110':'100','650n':'660n','660n':'650n'}[v]
    if target==v:finish(h,d);return ''
    L.guard(d)
    parts.send(z,0xb1,0,-1)
    for ch in target:
        L.guard(d);parts.send(z,0x102,ord(ch),1)
    if L.read_edit(z)!=target:
        finish(h,d);return ''
    picker.shot(d,out/'edited.png')
    finish(h,d,True)
    if ram:
        r.update(kind='timing',field='tRC [s]',target=target,before=v,parent_expected=L.read_edit(k))
    elif relay:
        r.update(kind='relay',field='Rcoil [Ohm]',target=target,before=v,parent_expected=L.read_edit(k))
    else:r.update(kind='complex',field=r['field']+' / Real part',target=target,before=v)
    return v


def relay_box(d,out,stage,ram=False):
    if ui.caption(d,1)!='TCatalogEditorDlg' or ui.caption(d)!='Catalog Editor':return
    grid=[z for z in ui.children(d) if ui.caption(z,1)=='TAttributeGrid']
    if len(grid)!=1:return
    g=grid[0]
    l,t,x,b=L.rect(g)
    if x-l!=281 or b-t!=167:return
    w,ht,rgb=L.gc.raster(d)
    if (w,ht)!=(429,250):return
    offset=-60 if ram else 0
    label=bytes(rgb[(y*w+x)*4+c] for y in range(100+offset,111+offset) for x in range(142,313) for c in (2,1,0))
    expected='e3b89d302d7c356b1686495912c5b452d3635da089ff5814dd3fb65dcbd6fab5' if ram else '59a79a369f7eddedf79fa886954dee283674f604fa1640b69847e3206ed70ddb'
    if hashlib.sha256(label).hexdigest()!=expected:return
    L.click(d,g,l+209,t+82+offset)
    boxes=[z for z in ui.children(d) if ui.caption(z,1)=='TpiMaskEdit' and u.IsChild(g,z) and u.IsWindowEnabled(z)]
    if len(boxes)!=1:return
    z=boxes[0];a,top,c,bot=L.rect(z)
    (out/(stage+'_box.txt')).write_text(str((a-l,top-t,c-l,bot-t,L.read_edit(z))),'ascii')
    if not (73<=top-t-offset<=78 and l+175<a<c<=x and top<bot<=t+92+offset):return
    return z,L.read_edit(z)

def macro_value(h,k,out,r):
    # The parent text is generated by TINA. Only alter the first verified value.
    before,target=r['before'],r['target']
    if not target or diag.replace_first(before,target.partition(' ')[0])!=target:return False
    name,sep,rest=before.partition('=')
    new_name,eq,requested=target.partition('=')
    if not (name==new_name and sep and eq and name in ('C','R','TOL')):return False
    if rest.partition(' ')[1:]!=requested.partition(' ')[1:]:return False
    old=rest.partition(' ')[0];new=requested.partition(' ')[0]
    if not new or not old or old==new:return False
    d=open_child(h,k,out,r)
    if not d:return False
    ok=False
    try:
        if ui.caption(d,1)!='TfrmSpiceMacroParamEditor' or ui.caption(d)!='Macro Parameter Editor':return False
        grids=[a for a in ui.children(d) if ui.caption(a,1)=='TStringGrid']
        if len(grids)!=1:return False
        g=grids[0]
        l,t,x,b=L.rect(g)
        if not (x-l==359 and b-t==87):return False
        L.click(d,g,l+206,t+9)
        def editors():
            return [a for a in ui.children(d) if u.IsChild(g,a) and ui.caption(a,1) in ('TInplaceEdit','TInplaceEditList','TEdit','TpiMaskEdit') and u.IsWindowEnabled(a)]
        if not editors():
            L.guard(d)
            parts.send(g,0x100,113,1)
            parts.send(g,0x101,113,1)
            time.sleep(.15)
        picker.shot(d,out/'macro_edit.png')
        data=[(ui.caption(a,1),L.rect(a),L.read_edit(a)) for a in ui.children(d) if u.IsChild(g,a)]
        (out/'macro.json').write_text(json.dumps(data,indent=2),'utf8')
        boxes=editors()
        if len(boxes)!=1:return False
        z=boxes[0]
        a,top,right,bot=L.rect(z)
        if not (l+145<=a<right<=x and t<=top<=t+6 and top<bot<=t+23 and L.read_edit(z)==old):return False
        L.guard(d)
        parts.send(z,0xb1,0,-1)
        for symbol in new:
            L.guard(d);parts.send(z,0x102,ord(symbol),1)
        picker.shot(d,out/'macro_changed.png')
        ok=L.read_edit(z)==new
    finally:finish(h,d,ok)
    return ok and L.read_edit(k)==target
