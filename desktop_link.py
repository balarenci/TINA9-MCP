"""Local, typed jobs only. This interface never forwards an arbitrary MCP call."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time
from desktop_queue import Queue

ACTIONS=('inspect','category','tools','resistor','ac_a','ac_b','stop')
WINDOWS=('interpreter','netlist_editor','filter_design','flowchart_editor','design_tool')
ID=re.compile(r'[0-9a-f]{32}')

def directory():
    override=os.environ.get('TINA9_DESKTOP_DIR')
    p=Path(override) if override else Path(os.environ['LOCALAPPDATA'])/'TINA9-MCP'/'desktop'
    if (not p.is_absolute() or not re.fullmatch('[A-Za-z]:',p.drive) or '..' in p.parts
            or p.parent==p):
        raise ValueError('Choose a dedicated local desktop folder')
    return p

def validate(action,params):
    if type(action)!=str or action not in ACTIONS or type(params)!=dict:raise ValueError('Unknown action or parameters')
    if action=='category':
        if set(params)=={'index'} and type(params['index'])==int and 0<=params['index']<=13:return
    elif action=='resistor':
        if set(params)=={'ohms'} and type(params['ohms'])==int and 100<=params['ohms']<=100000:return
    elif action=='tools':
        if set(params)=={'key'} and params['key'] in WINDOWS:return
    elif not params:return
    raise ValueError('Unexpected fields or unsupported value for '+action)

def status(q):
    live=q.status()
    if not live:return dict(online=False,state='not_started')
    age=time.time()-live['heartbeat']
    return dict(live,online=-2<=age<9 and live['state'] not in ('stopping','stopped'),
                heartbeat_age_s=round(age,2))

def result(q,rid,wait=0):
    if (type(rid)!=str or not ID.fullmatch(rid) or type(wait)!=int or not 0<=wait<=300):
        raise ValueError('Invalid job ID or wait')
    until=time.monotonic()+wait
    while True:
        data=q.result(rid)
        if data is not None:return data
        if time.monotonic()>=until:return dict(id=rid,state='no_result_yet',verified=False)
        time.sleep(.25)

def submit(q,action,params,execute=False):
    validate(action,params)
    s=status(q)
    if not execute:
        return dict(preview=True,submitted=False,action=action,params=params,online=s['online'])
    if not s['online']:raise RuntimeError('Desktop controller offline or heartbeat stale. No submission.')
    if action not in s['actions']:raise RuntimeError('Action unavailable for this controller')
    rid=q.submit(s['session'],action,params)
    return dict(id=rid,session=s['session'],action=action,submitted=True,verified=False)

def schema(control):
    def spec(name,desc,fields,required=()):
        return dict(name='tina_desktop_'+name,description=desc,inputSchema=dict(type='object',
                    properties=fields,required=list(required),additionalProperties=False))
    tools=[spec('status','Read heartbeat, current job and recent progress on this PC.',{}),
           spec('result','Get a job result by id without resending the action.',
                {'id':dict(type='string',pattern='^[a-f0-9]{32}$'),
                 'wait':dict(type='integer',minimum=0,maximum=120)},['id'])]
    if control:
        tools.append(spec('submit','Preview by default. Set execute=true to queue exactly one fixed job. '
              'category needs index. tools needs key. resistor needs ohms. ac_a/ac_b use dedicated copies. '
              'stop exits the controller after the active job. Never resubmit a missing result.',
              dict(action=dict(type='string',enum=list(ACTIONS)),execute=dict(type='boolean'),
                   index=dict(type='integer',minimum=0,maximum=13),ohms=dict(type='integer',minimum=100,maximum=100000),
                   key=dict(type='string',enum=list(WINDOWS))),['action']))
    return tools

def dispatch(q,control,name,a):
    if type(a)!=dict:raise ValueError('Arguments must be an object')
    if name=='tina_desktop_status' and not a:return status(q)
    if name=='tina_desktop_result' and set(a) in ({'id'},{'id','wait'}):
        wait=a.get('wait',0)
        if type(wait)!=int or wait>120:raise ValueError('Invalid wait')
        return result(q,a['id'],wait)
    if control and name=='tina_desktop_submit' and 'action' in a and type(a.get('execute',False))==bool:
        return submit(q,a['action'],{k:v for k,v in a.items() if k not in ('execute','action')},a.get('execute',False))
    raise ValueError('Tool or arguments unavailable')

def _unique(pairs):
    data=dict(pairs)
    if len(data)!=len(pairs):raise ValueError('Duplicate JSON field')
    return data

def stdio(q,control,version):
    tools=schema(control)
    for raw in sys.stdin.buffer:
        try:
            msg=json.loads(raw,object_pairs_hook=_unique)
            if type(msg)!=dict or msg.get('jsonrpc')!='2.0':raise ValueError()
            if 'id' not in msg:continue
            if type(msg['id']) not in (str,int) or type(msg.get('params',{}))!=dict:raise ValueError()
            out=dict(jsonrpc='2.0',id=msg['id'])
            method=msg['method']
            p=msg.get('params',{})
            if method=='initialize':
                protocol=p.get('protocolVersion','')
                out['result']=dict(protocolVersion=protocol if protocol in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25') else '2025-06-18',
                    capabilities={'tools':{}},serverInfo=dict(name='tina9-desktop',version=version))
            elif method=='ping':out['result']={}
            elif method=='tools/list':out['result']=dict(tools=tools)
            elif method=='tools/call':
                try:
                    val=dispatch(q,control,p['name'],p.get('arguments',{}))
                    text=json.dumps(val,ensure_ascii=False)
                    fail=False
                except (ValueError,KeyError,TypeError,RuntimeError,OSError) as err:
                    text=str(err)[:250]; fail=True
                out['result']=dict(isError=fail,content=[dict(type='text',text=text)])
            else:out['error']=dict(code=-32601,message='Unknown method')
        except (ValueError,KeyError,TypeError,AttributeError,RecursionError):
            out=dict(jsonrpc='2.0',id=None,error=dict(code=-32600,message='Invalid request'))
        print(json.dumps(out),flush=True)

def cli(version):
    p=argparse.ArgumentParser(allow_abbrev=False)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--desktop',action='store_true',help='Visible, single-session controller')
    mode.add_argument('--desktop-client',action='store_true',help='stdio client for the local controller')
    mode.add_argument('--desktop-status',action='store_true')
    mode.add_argument('--result',metavar='ID')
    mode.add_argument('--request',choices=ACTIONS)
    p.add_argument('--allow-control',action='store_true')
    p.add_argument('--focus-test',action='store_true')
    p.add_argument('--index',type=int)
    p.add_argument('--ohms',type=int)
    p.add_argument('--key',choices=WINDOWS)
    p.add_argument('--wait',type=int,default=0)
    a=p.parse_args()
    opts={k:getattr(a,k) for k in ('index','ohms','key') if getattr(a,k) is not None}
    if opts and not a.request:p.error('Parameters require --request')
    if a.focus_test and not a.desktop:p.error('--focus-test requires --desktop')
    if not 0<=a.wait<=300 or a.wait and not (a.request or a.result):p.error('Invalid --wait')
    folder=directory()
    if a.desktop:
        if not a.allow_control:p.error('Explicit --allow-control required')
        import desktop_host
        return desktop_host.serve(folder,version,a.focus_test)
    q=Queue(folder)
    if a.desktop_client:return stdio(q,a.allow_control,version)
    if a.desktop_status:data=status(q)
    elif a.result:data=result(q,a.result,a.wait)
    else:
        data=submit(q,a.request,opts,a.allow_control)
        if a.wait and data.get('submitted'):
            print('Queued '+data['id'],file=sys.stderr,flush=True)
            data=result(q,data['id'],a.wait)
    print(json.dumps(data,ensure_ascii=True),flush=True)
    if data.get('state') in ('review','blocked','stale','error','expired','interrupted'):return 2
