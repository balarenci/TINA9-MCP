"""Local Windows stdio MCP server for an existing TINA editor."""
import json,sys,tempfile,os,time,re,traceback
from pathlib import Path
import winui as ui
u=ui.u
WRITE='--allow-control' in sys.argv
ROOT=Path(os.environ.get('TINA9_WORKSPACE') or Path.home()/'TINA9_MCP').expanduser().resolve()
VERSION='0.2.7-alpha.1'
import parts,toolbar,csv
import surfaces
tools=[]
def register(name,desc,required='',optional=''):
    fields={}
    for key in (required+' '+optional).split():
        typ='integer' if key in ('window','pid','control','offset','limit','index','expected') else 'boolean' if key in ('execute','hidden','probe') else 'string'
        fields[key]={'type':typ}
    tools.append(dict(name=name,description=desc,inputSchema=dict(type='object',properties=fields,required=required.split(),additionalProperties=False)))
register('tina_sessions','List schematic editors including hidden ones. No application is started.')
register('tina_windows','List window handles, classes and titles.','pid','hidden')
register('tina_menu','Search live menu paths, shortcuts and availability. Pages of 50 by default.','pid window','query offset limit')
register('tina_controls','Inspect child handles, labels, geometry and enabled state. Edit values are omitted.','pid window','hidden query offset limit')
register('tina_surfaces','Locate toolbar panels, tabs and component grid. Geometry is not individual button identification.','pid window','hidden')
register('tina_dialogs','Enumerate instantiated windows with controls, including hidden ones if requested.','pid','hidden')
register('tina_category_profile','Reference only: 14 observed English TINA9 categories and visible icon counts. Not live state.')
register('tina_category','Read live selected tab and count. components is global, not per tab.','pid')
register('tina_toolbar_list','List 27 toolbar labels and live availability.','pid')
register('tina_icon_map','Search scanned toolbar icon names, slots and matching global list entries.','', 'query offset limit')
register('tina_param_profiles','Search the 234 reference model and property profiles. Reference only, not live values.','', 'query offset limit')
register('tina_param_results','Read last saved test results and verify saved/reopened TSC hashes from TINA9_WORKSPACE. No UI changes.','', 'query offset limit')
if WRITE:
    register('tina_param_verify','Place by icon in a disposable drawing, edit the reference field and reopen a unique on-disk copy. query is a space-separated list of icon IDs. Optional value for a single configured field.','pid title','query value execute')
    register('tina_pick','Choose a model and place it in a new test drawing. query lists icon IDs. Optional value is an exact model in one list.','pid title','query value probe execute')
    register('tina_batch','Run component tests on a new disposable page. query is a space-separated list of icon IDs. Default all.','pid title','execute query')
    register('tina_lab','New disposable schematic, drawing and property tests. Requires foreground access.','pid title','execute')
    register('tina_toolbar','Exact toolbar label. Default preview. execute=true runs it. With probe=true and execute=true only check routing, hover or read combo.','pid title label','execute probe')
    register('tina_select_category','Select zero-based component tab after checking current index.','pid title index expected','execute')
    register('tina_hover','Move pointer over a foreground toolbar without clicking. Pixel offset and sample limit (1-32).','pid window title control','offset limit execute')
    register('tina_invoke','Preview a unique menu path. execute=true posts the command; inspect the result separately.','pid window title path','execute')
    register('tina_click','Preview or click a button by exact current title, handle and label. Checkboxes toggle.','pid window title control label','execute')
    register('tina_set_number','Set a numeric dialog field, without pressing OK. Decimal or scientific notation. Verify units first.','pid window title control value','execute')
    register('tina_open','Open an existing relative .TSC under TINA9_WORKSPACE. Use copies.','pid title path','execute')
    register('tina_ac','Run AC transfer with saved settings and export a new text file. Close previous diagrams first.','pid title','execute')
    register('tina_export','Export one visible AC chart as a new text file.','pid window title','execute')
def info(w):
    return dict(pid=ui.pid(w),window=w,title=ui.caption(w),cls=ui.caption(w,1),visible=bool(u.IsWindowVisible(w)),enabled=bool(u.IsWindowEnabled(w)))
def sessions():
    windows=ui.enum()
    ids={ui.pid(w) for w in windows if ui.caption(w,1)=='TApplication' and ui.caption(w)=='TINA'}
    return [info(w) for w in windows if ui.caption(w,1)=='TSchematicEditor' and ui.pid(w) in ids]
def page(rows,a):
    q=a.get('query','').casefold()
    rows=[r for r in rows if q in ' '.join(map(str,r.values())).casefold()]
    i=a.get('offset',0);n=a.get('limit',50)
    ui.require(i>=0 and 1<=n<=300,'Invalid page')
    return dict(total=len(rows),items=rows[i:i+n])
def controls(w,hidden):
    for k in ui.enum(w):
        if not hidden and not ui.visible(k):continue
        cls=ui.caption(k,1)
        rect=(ui.c.c_long*4)()
        u.GetWindowRect(k,ui.c.byref(rect))
        label=ui.clean(ui.caption(k)) if cls.lower() in ui.push or cls in ('TTabSheet','TGroupBox','TRadioGroup','TStaticText') else ''
        yield dict(control=k,cls=cls,label=label,rect=list(rect),visible=bool(ui.visible(k)),enabled=ui.enabled(k,w))
def matches_document(title,path):
    suffix=' - Schematic Editor'
    return title.endswith(suffix) and title[:-len(suffix)].strip(' *').casefold() in (path.stem.casefold(),path.name.casefold())

def run(name,a):
    spec=next((t['inputSchema'] for t in tools if t['name']==name),None)
    ui.require(spec and isinstance(a,dict) and set(spec['required'])<=a.keys()<=spec['properties'].keys(),'Unknown tool or wrong fields')
    for key,val in a.items():
        ui.require(type(val)=={'string':str,'integer':int,'boolean':bool}[spec['properties'][key]['type']],'Invalid '+key)
    if name=='tina_param_profiles':
        import param_lab as lab_params
        profiles=lab_params.table('field_profiles.csv')
        return page([dict(icon_id=i,category=row['category'],hint=row['hint'],model=row['model'],profile=profiles[i]) for i,row in lab_params.table('params.csv').items()],a)
    if name=='tina_param_results':
        import param_report
        data,warnings=param_report.collect(Path(__file__).resolve().parent,ROOT)
        return dict(**page(data,a),summary=param_report.summary(data,warnings))
    if name=='tina_icon_map':
        with Path(__file__).with_name('TINA9_Icon_Map.csv').open(encoding='utf-8-sig') as fp:return page(list(csv.DictReader(fp)),a)
    if name=='tina_category_profile':
        with Path(__file__).with_name('categories.csv').open(encoding='utf-8-sig') as fp:return list(csv.DictReader(fp))
    if name=='tina_sessions':return sessions()
    found=[r for r in sessions() if r['pid']==a['pid']]
    ui.require(len(found)==1,'Need one matching editor')
    ui.editor=found[0]['window'];ui.process=a['pid']
    windows=[w for w in ui.enum() if ui.pid(w)==ui.process]
    if name=='tina_windows':return [info(w) for w in windows if a.get('hidden') or ui.visible(w)]
    if name=='tina_dialogs':
        return [dict(info(h),controls=list(controls(h,a.get('hidden')))) for h in windows if ui.enum(h) and (ui.visible(h) or a.get('hidden'))]
    w=a.get('window',ui.editor)
    ui.require(w in windows,'Window missing')
    if name=='tina_surfaces':return list(surfaces.surfaces(w,list(controls(w,a.get('hidden')))))
    if name=='tina_toolbar_list':
        items=list(controls(w,False))
        return [toolbar.resolve(w,items,label) for label in toolbar.routes]
    if name=='tina_category':return parts.snapshot(list(controls(w,False)))
    if name=='tina_menu':
        return page([dict(path=p,id=i,shortcut=k,enabled=bool(on and ui.visible(w) and u.IsWindowEnabled(w)),supported=ok) for p,i,k,on,ok in ui.actions(w)],a)
    if name=='tina_controls':return page(controls(w,a.get('hidden')),a)
    ui.require(WRITE and ui.visible(w) and u.IsWindowEnabled(w) and ui.caption(w)==a['title'],'Check active window and title')
    if a.get('execute'):
        ui.require(u.GetForegroundWindow()==w and not u.IsIconic(w),'Target must be the foreground TINA window')
    if name=='tina_param_verify':
        import param_lab
        return param_lab.run(w,list(controls(w,False)),ROOT,a)
    if name=='tina_pick':
        import picker,batch
        ids=a.get('query','').split() or list(picker.catalog())
        ui.require(set(ids)<=set(picker.catalog()) and (not a.get('value') or len(ids)==1),'Expected list icons; exact name requires one icon')
        return batch.run(w,list(controls(w,False)),ROOT,dict(a,query=' '.join(ids),picker=True))
    if name=='tina_batch':
        import batch
        return batch.run(w,list(controls(w,False)),ROOT,a)
    if name=='tina_lab':
        if not a.get('execute'):return dict(preview='Test only in new Probe_Lab_ project',workspace=str(ROOT))
        import lab
        try:return lab.trial(w,list(controls(w,False)),ROOT)
        except Exception:
            if hasattr(ui,'folder') and ui.folder.name.startswith('Lab_'):
                ui.log(traceback.format_exc())
                ui.log('Current',info(w),[(ui.caption(k,1),ui.caption(k)) for k in ui.top() if k!=w])
            raise
    if name=='tina_toolbar':return toolbar.act(w,list(controls(w,False)),a['label'],a.get('execute'),a.get('probe'))
    if name=='tina_select_category':return parts.select(list(controls(w,False)),a['index'],a['expected'],a.get('execute'))
    k=a.get('control')
    if name=='tina_invoke':
        items=list(ui.actions(w))
        matches=[r for r in items if r[0]==a['path']]
        ui.require(len(matches)==1 and all(matches[0][3:]) and sum(r[1]==matches[0][1] for r in items)==1,'Unavailable or ambiguous menu')
    if name=='tina_hover':
        item=next((i for i in surfaces.surfaces(w,list(controls(w,False))) if i['control']==k and i['enabled']),None)
        ui.require(item,'No matching surface')
        if not a.get('execute'):return dict(preview=name,target=item)
        return surfaces.hover(w,item,a.get('offset',4),a.get('limit',8))
    if k is not None:
        ui.require(k in ui.children(w) and ui.enabled(k,w),'Control unavailable')
        if name=='tina_click':
            ui.require(ui.caption(k,1).lower() in ui.push and a['label'] and ui.clean(ui.caption(k))==a['label'],'Wrong button')
        else:
            ui.require(ui.caption(w,1) not in ('TSchematicEditor','TDFWindow','#32770') and ui.caption(k,1) in ('TFloatEdit','TIntEdit','TEdit') and re.fullmatch(r'[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?',a['value']) and len(a['value'])<=32,'Unsupported numeric field')
    if name=='tina_open':
        path=(ROOT/a['path']).resolve()
        ui.require(not Path(a['path']).is_absolute() and path.is_relative_to(ROOT.resolve()) and path.is_file() and path.suffix.lower()=='.tsc','Expected workspace .TSC')
    if name=='tina_open' and a.get('execute'):
        ui.require(not matches_document(ui.caption(w),path),'A document of that name is already open. Check the active document first.')
    if name=='tina_ac':ui.require(not any(ui.chart(x) or ui.caption(x,1)=='TACTransferDlg' for x in ui.top()),'Close existing AC dialog and charts first')
    if name=='tina_export':ui.require(ui.chart(w),'Expected visible AC chart')
    if not a.get('execute'):return dict(preview=name,target=info(w),arguments=a)
    if name in ('tina_open','tina_ac','tina_export'):
        ROOT.mkdir(parents=True,exist_ok=True)
        ui.folder=Path(tempfile.mkdtemp(prefix='run_',dir=ROOT))
    if name=='tina_invoke':ui.post(w,273,matches[0][1])
    elif name=='tina_click':ui.post(k,245)
    elif name=='tina_set_number':
        c=ui.c;buf=c.create_unicode_buffer(256);result=c.c_size_t()
        for msg,n,p in [(12,0,c.c_wchar_p(a['value'])),(13,256,buf)]:
            if not u.SendMessageTimeoutW(k,msg,n,p,2,2000,c.byref(result)):raise c.WinError(c.get_last_error())
        ui.require(buf.value==a['value'],'Readback mismatch, inspect dialog')
        return dict(readback=buf.value,confirmed=False)
    elif name=='tina_open':
        ui.command(w,r'^File/Open\.{3}$')
        ui.filebox(path)
        ui.wait(lambda:matches_document(ui.caption(w),path) and u.IsWindowEnabled(w),'Check editor title')
        return info(w)
    else:
        data=ui.sweep('current') if name=='tina_ac' else ui.export_chart(w,'current')
        return dict(file=str(ui.folder/'current.txt'),bytes=len(data),log=str(ui.folder/'run.log'))
    return dict(posted=True,verified=False)
def respond(r):
    mid=r.get('id');method=r.get('method');p=r.get('params',{})
    if 'id' not in r:return
    out=dict(jsonrpc='2.0',id=mid)
    if method=='initialize':
        v=p.get('protocolVersion')
        out['result']=dict(protocolVersion=v if v in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25') else '2025-06-18',capabilities={'tools':{}},serverInfo=dict(name='tina9-local',version=VERSION))
    elif method=='ping':out['result']={}
    elif method=='tools/list':out['result']={'tools':tools}
    elif method=='tools/call':
        try:
            result=run(p['name'],p.get('arguments',{}))
            text=json.dumps(result,ensure_ascii=False);err=False
        except Exception as exc:
            text=str(exc);err=True
        out['result']=dict(content=[dict(type='text',text=text)],isError=err)
    else:out['error']=dict(code=-32601,message='Method not found')
    return out
def self_test():
    # Exercise bundled data and imports without enumerating or operating windows.
    import param_lab, param_choice, param_catalog, param_report, nested, batch, picker, placement
    rows=param_lab.plan({})
    keys={r['icon_id'] for r in rows}
    profiles=param_lab.table('field_profiles.csv')
    ui.require(keys==set(profiles) and len(keys)==234, 'Reference profiles do not match icons')
    ui.require({r['icon_id'] for r in rows if r['model']}==set(picker.catalog()), 'Picker models do not match')
    ui.require(len(run('tina_category_profile',{}))==14 and len(toolbar.routes)==27,'Reference table counts differ')
    ui.require(len(tools)==(25 if WRITE else 12),'Unexpected tool count')
    return dict(version=VERSION, mode='control' if WRITE else 'read-only', tools=len(tools), icons=len(keys), categories=14, pickers=80, toolbar=27)

def main():
    import argparse
    parser=argparse.ArgumentParser(description='Local stdio MCP server for an existing TINA 9 editor.',allow_abbrev=False)
    parser.add_argument('--version',action='version',version=VERSION)
    parser.add_argument('--self-test',action='store_true',help='Check bundled profiles and imports without touching TINA.')
    parser.add_argument('--allow-control',action='store_true',help='Enable preview and execution of control tools for a trusted client.')
    args=parser.parse_args()
    if args.self_test:
        print(json.dumps(self_test()))
        return
    for line in sys.stdin.buffer:
        try:reply=respond(json.loads(line))
        except Exception:reply=dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
        if reply is not None:print(json.dumps(reply),flush=True)


if __name__=="__main__":main()
