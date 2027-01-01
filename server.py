"""Local Windows stdio MCP server for an existing TINA editor."""
import json,sys,tempfile,os,time,re,traceback
from pathlib import Path
import winui as ui
u=ui.u
WRITE='--allow-control' in sys.argv
ROOT=Path(os.environ.get('TINA9_WORKSPACE') or Path.home()/'TINA9_MCP').expanduser().resolve()
VERSION='0.2.12-alpha.3'
import tools_catalog, tools_ops, tools_inspect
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
register('tina_compatibility','Inspect menu routes, toolbar availability and category layout. No commands are sent.','pid')
register('tina_analysis_list','List live analysis menu paths, setup evidence and availability.','pid','query offset limit')
register('tina_dialog_values','Read values on a known visible TINA dialog. Pass control for paged choices.','pid window title','control offset limit')
register('tina_property_read','Read the mapped active field of an open component dialog without clicking.','pid window title icon ref')
register('tina_tools_list','List the 26 Tools routes, live availability, checked states and blockers.','pid','query offset limit')
register('tina_tools_inspect','Inspect visible TINA tool window structure. Sensitive windows and text are excluded.','pid window title')
if WRITE:
    register('tina_inside_map','List internal features for one of 19 Tools windows opened by this server. Requires its current close ticket. Never returns protected inputs.','pid window title ticket')
    register('tina_inside_action','Preview a mapped feature. Pass execute=true to run. For fields supply before and value as strings, or probe=true for an automatic reversible test. Menus may open a child dialog.','pid window title ticket feature','before value probe execute')
    register('tina_inside_child','Inspect a child opened by tina_inside_action. With feature, preview or execute a reversible field probe. Without feature, execute cancels a recognized dialog. Never applies edits.','pid window title ticket control','feature execute')
    for _name,_route in tools_catalog.ROUTES.items():
        _kind=_route['kind']
        _opts,_help={
            'toggle':('expected index','Execution requires expected (old state) and index (desired state), each 0 or 1.'),
            'open':('','Inspect the resulting view before further actions.')
        }.get(_kind,('confirm','Can affect '+_kind+'. Execution requires explicit approval and confirm equal to the exact menu path.'))
        register(_name,_route['path']+' '+_route['description']+' Preview unless execute=true. '+_help,'pid window title','execute '+_opts)
    register('tina_tools_renew','Check or renew a bounded ticket for an unchanged supported Tools window. Use its pid, window, title and original ticket. Does not close or click.', 'pid window title ticket','execute')
    register('tina_tools_close','Cancel or close a new Tools window by ticket. A second ticket requires the exact confirm string. discard_component_bar_changes selects Yes on the rack discard question. decline_blank_design_save selects No only for a verified empty R1 Design Tool test. Never saves.','pid window title ticket','execute confirm')
    register('tina_analysis_open','Open a supported analysis setup dialog. No confirmation, simulation or closing.','pid window title path','execute')
    register('tina_dialog_select','Select by index and exact value. expected and label are old index and text.','pid window title control expected label index value','execute')
    register('tina_dialog_check','Set a binary checkbox by exact label. expected is current state, index is desired state.','pid window title control label expected index','execute')
    register('tina_property_open','Open Properties for the selected component, verify ref and type. probe also activates and reads the mapped field. Optional before compares the value.','pid window title icon ref','probe before execute')
    register('tina_property_focus','Activate the mapped row. Previous pending input may be validated.','pid window title icon ref','execute')
    register('tina_property_stage','Stage a scalar into the mapped field after matching its current text. Does not press OK.','pid window title icon ref field control before value','execute')
    register('tina_property_apply','Press OK for all pending edits in this dialog if the active value equals before. Does not save or verify persistence.','pid window title icon ref field control before','execute')
    register('tina_save_copy','Save As to a new TSC in the workspace. The active document becomes the copy.','pid window title','execute')
    register('tina_export_diagram','Export a foreground TDFWindow by unique text menu. Requires numeric data and leaves the window open.','pid window title','execute')
    register('tina_param_verify','Place by icon in a disposable drawing, edit a field and reopen a unique copy. query lists icon IDs. model selects an exact supported macro model.','pid title','query value model execute')
    register('tina_pick','Choose a model and place it in a new test drawing. query lists icon IDs. Optional value is an exact model in one list.','pid title','query value probe execute')
    register('tina_batch','Run component tests on a new disposable page. query is a space-separated list of icon IDs. Default all.','pid title','execute query')
    register('tina_lab','New disposable schematic, drawing and property tests. Requires foreground access.','pid title','execute')
    register('tina_toolbar','Exact toolbar label. Default preview. execute=true runs it. With probe=true and execute=true only check routing, hover or read combo.','pid title label','execute probe')
    register('tina_select_category','Select zero-based component tab after checking current index.','pid title index expected','execute')
    register('tina_hover','Move pointer over a foreground toolbar without clicking. Pixel offset and sample limit (1-32).','pid window title control','offset limit execute')
    register('tina_invoke','Preview a unique menu path. execute=true posts the command; inspect the result separately.','pid window title path','execute')
    register('tina_click','Preview or click a button by exact current title, handle and label. Checkboxes toggle.','pid window title control label','execute')
    register('tina_set_number','Set a numeric dialog field without pressing OK. Optional before checks the current text. Verify units first.','pid window title control value','before execute')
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
    if name=='tina_tools_list':return page(tools_catalog.catalog(w),a)
    if name=='tina_tools_inspect':
        ui.require(ui.caption(w)==a['title'],'Check tool title')
        return tools_inspect.inspect(w,controls)
    if name=='tina_compatibility':
        import compatibility
        return compatibility.inspect(w,list(controls(w,False)))
    if name=='tina_analysis_list':
        import analysis_ops
        return page(analysis_ops.catalog(w),a)
    if name=='tina_dialog_values':
        import dialog_ops
        return dialog_ops.run(name,a)
    if name=='tina_property_read':
        import property_ops
        return property_ops.run(name,w,a)
    if name=='tina_surfaces':return list(surfaces.surfaces(w,list(controls(w,a.get('hidden')))))
    if name=='tina_toolbar_list':
        items=list(controls(w,False))
        return [toolbar.resolve(w,items,label) for label in toolbar.routes]
    if name=='tina_category':return parts.snapshot(list(controls(w,False)))
    if name=='tina_menu':
        return page([dict(path=p,id=i,shortcut=k,enabled=bool(on and ui.visible(w) and u.IsWindowEnabled(w)),supported=ok) for p,i,k,on,ok in ui.actions(w)],a)
    if name=='tina_controls':return page(controls(w,a.get('hidden')),a)
    if WRITE and name in tools_catalog.ROUTES and not a.get('execute'):
        # Preview reports why a minimized editor or an outstanding form blocks a command.
        return tools_ops.run(name,w,a)
    ui.require(WRITE and ui.visible(w) and u.IsWindowEnabled(w) and ui.caption(w)==a['title'],'Check active window and title')
    if a.get('execute'):
        ui.require(u.GetForegroundWindow()==w and not u.IsIconic(w),'Target must be the foreground TINA window')
    if name in tools_catalog.ROUTES:return tools_ops.run(name,w,a)
    if name=='tina_tools_renew':
        entry=tools_ops._TICKETS.get(a['ticket'])
        ui.require(entry and entry[1]==ui.editor and entry[3]==w and entry[4][2]==a['title'],
                   'Ticket belongs to a different tool window or is no longer active')
        return tools_ops.renew(ui.editor,a['ticket'],execute=a.get('execute',False))
    if name=='tina_tools_close':return tools_ops.close(w,a)
    if name.startswith('tina_inside_'):
        import tools_inside
        return tools_inside.dispatch(name,w,a)
    if a.get('execute') and w==ui.editor:
        path=(a['path'] if name=='tina_invoke' else
              toolbar.routes.get(a['label'],'') if name=='tina_toolbar' and not a.get('probe') else '')
        if path.startswith('Tools/'):
            key=next((key for key,r in tools_catalog.ROUTES.items() if r['path']==path),None)
            ui.require(key and tools_catalog.ROUTES[key]['kind']=='open','Use the dedicated guarded Tools command: '+str(key))
            return tools_ops.run(key,w,dict(a,window=w))
    if name=='tina_analysis_open':
        import analysis_ops
        return analysis_ops.open_dialog(w,a,controls)
    if name in ('tina_dialog_select','tina_dialog_check'):
        import dialog_ops
        return dialog_ops.run(name,a)
    if name.startswith('tina_property_'):
        import property_ops
        return property_ops.run(name,w,a)
    if name in ('tina_save_copy','tina_export_diagram'):
        import workspace_ops
        action=workspace_ops.save_copy if name=='tina_save_copy' else workspace_ops.export_diagram
        return action(w,a,ROOT)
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
        if name=='tina_set_number' and 'before' in a:
            import lab
            ui.require(lab.read_edit(k)==a['before'],'Numeric input changed before preview')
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
        import lab
        lab.guard(w)
        ui.require(ui.caption(w)==a['title'] and k in ui.children(w) and ui.enabled(k,w)
                   and ('before' not in a or lab.read_edit(k)==a['before']),'Stale numeric field')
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
    import tools_inside, tools_submenu, tools_fields, tools_special
    ui.require(len(tools_inside.CLASSES)==19,'Unexpected inner tools count')
    import param_lab, param_choice, param_catalog, param_report, nested, batch, picker, placement
    import property_ops, dialog_ops, analysis_ops, workspace_ops, compatibility, param_diagnostics
    rows=param_lab.plan({})
    keys={r['icon_id'] for r in rows}
    profiles=param_lab.table('field_profiles.csv')
    ui.require(keys==set(profiles) and len(keys)==234, 'Reference profiles do not match icons')
    ui.require({r['icon_id'] for r in rows if r['model']}==set(picker.catalog()), 'Picker models do not match')
    ui.require(len(run('tina_category_profile',{}))==14 and len(toolbar.routes)==27,'Reference table counts differ')
    ui.require(len(tools)==(71 if WRITE else 18) and len(tools_catalog.ROUTES)==26,'Unexpected tool count')
    return dict(version=VERSION, mode='control' if WRITE else 'read-only', tools=len(tools), icons=len(keys), categories=14, pickers=80, toolbar=27, tools_menu=26)

def main():
    if set(sys.argv[1:]) & {'--desktop','--desktop-client','--desktop-status','--request','--result'}:
        import desktop_link
        raise SystemExit(desktop_link.cli(VERSION))
    import argparse
    parser=argparse.ArgumentParser(description='Local stdio MCP server for an existing TINA 9 editor.',allow_abbrev=False)
    parser.add_argument('--version',action='version',version=VERSION)
    parser.add_argument('--self-test',action='store_true',help='Check bundled profiles and imports without touching TINA.')
    parser.add_argument('--allow-control',action='store_true',help='Enable preview and execution of control tools for a trusted client.')
    parser.add_argument('--inspect',action='store_true',help='Print a read-only TINA inventory, omitting document names.')
    args=parser.parse_args()
    if args.inspect:
        if args.allow_control or args.self_test:
            parser.error('--inspect must be used alone')
        editors=sessions()
        if not editors:
            parser.error('No TINA 9 schematic editor found')
        result=[run('tina_compatibility',dict(pid=s['pid'])) for s in editors]
        print(json.dumps(result,indent=2))
        return
    if args.self_test:
        print(json.dumps(self_test()))
        return
    for line in sys.stdin.buffer:
        try:reply=respond(json.loads(line))
        except Exception:reply=dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
        if reply is not None:print(json.dumps(reply),flush=True)


if __name__=="__main__":main()
