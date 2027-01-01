"""Local stdio runner. Each group has a new, owned scratch document."""
from pathlib import Path
import time,sys,os,json,collections,subprocess,msvcrt,traceback
import param_lab as P,server,run_batch as rb,client
base=Path(__file__).resolve().parent
root=base/'ParamRuns'
def note(*args):
    line=time.strftime('%Y-%m-%d %H:%M:%S')+' '+' '.join(map(str,args))
    print(line,flush=True)
    with (root/'monitor.log').open('a',encoding='utf8') as f:print(line,file=f)
def history():
    latest={}
    for p in sorted(root.glob('Case_*/result.json'),key=lambda p:p.stat().st_mtime_ns):
        r=json.loads(p.read_text('utf8'))
        latest[r['icon_id']]=r
    return latest
def append_retests(ids):
    # Optional requests are bound to one session and one exact previous failure.
    path=root/'retest.json'
    if not path.is_file() or path.is_symlink():return ids
    req=json.loads(path.read_text('utf-8-sig'))
    e,=server.sessions()
    if req.get('session')!=[e['pid'],e['window']] or not e['title'].startswith('Probe_Lab_'):return ids
    current=history()
    extra=[i for i,d in req['cases'].items() if i not in ids and i in current and current[i]['folder']==d and current[i]['status'] not in ('passed','running')]
    if extra:note('Supplemental retests',extra[:16])
    # Explicit early diagnostics for previously untested IDs in this full run.
    pilots=[]
    if req.get('full_run') and not (root/'STOP').exists():
        plan=P.table('params.csv')
        only=req.get('priority',[])
        if set(req['full_run'])==set(plan):
            pilots=[i for i in dict.fromkeys(only) if i in plan and i not in ids and i not in current][:6]
            if pilots:note('Testing planned profiles early',pilots)
    return pilots+list(ids)+extra[:16]
def worker(ids):
    ids=append_retests(ids)
    os.environ['TINA9_WORKSPACE']=str(root)
    rb.root=root;rb.tool='tina_param_verify'
    client.start(True)
    try:
        kw=rb.ready(ids,timeout=150)
        print(client.call(rb.tool,execute=True,**kw),flush=True)
    finally:client.stop()
def play(ids):
    note('Batch',len(ids),'first',ids[0])
    with (root/'console.log').open('a',encoding='utf8') as f:
        job=subprocess.Popen([sys.executable,'-u',str(base/'run_parameters.py'),'--worker',*ids],cwd=base,stdout=f,stderr=subprocess.STDOUT,env=dict(os.environ,PYTHONIOENCODING='utf-8'))
        last=None
        while job.poll() is None:
            paths=list(root.glob('Case_*/result.json'))
            if paths:
                path=max(paths,key=lambda p:p.stat().st_mtime_ns)
                if path!=last:
                    r=json.loads(path.read_text('utf8'))
                    note(r['icon_id'],r['status'],r.get('field',''),r.get('before',''),'=>',r.get('reopened',''),r.get('error',''))
                    last=path
            time.sleep(1)
    return job.returncode
def refresh():
    if (base/'param_report.py').exists():
        with (root/'report.log').open('a',encoding='utf8') as f:
            subprocess.run([sys.executable,'-X','utf8',str(base/'param_report.py')],cwd=base,stdout=f,stderr=subprocess.STDOUT)
def quiet_lab(ident,timeout=240,idle=16):
    note('Pointer moved. Waiting for an idle lab window. Use STOP or Esc to abort.')
    u=server.u
    start=time.monotonic()
    pos=None
    quiet=start
    while time.monotonic()-start<timeout and not (root/'STOP').exists():
        now=server.sessions()
        if len(now)!=1 or (now[0]['pid'],now[0]['window'])!=ident or not now[0]['title'].startswith('Probe_Lab_'):return False
        if u.GetAsyncKeyState(27)&32768:return False
        point=P.L.wt.POINT()
        if not u.GetCursorPos(P.L.c.byref(point)):return False
        current=(point.x,point.y)
        if current!=pos or not now[0]['enabled'] or not now[0]['visible'] or u.GetForegroundWindow()!=ident[1] or any(u.GetAsyncKeyState(k)&32768 for k in (1,2,4,16,17,18)):
            quiet=time.monotonic()
        elif time.monotonic()-quiet>=idle:return True
        pos=current
        time.sleep(.4)
    return False
def supervise():
    lock=(root/'monitor.lock').open('a+b')
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    e,=server.sessions()
    ident=e['pid'],e['window']
    allids=list(P.table('params.csv'))
    if '--ids' in sys.argv:
        ids=sys.argv[sys.argv.index('--ids')+1:]
        assert ids and set(ids)<=set(allids)
        allids=ids
    else:
        first=['00-06','00-08','00-14','00-10','00-00','00-04']
        allids=first+[i for i in allids if i not in first]
    tries=collections.Counter()
    failures=0
    note('Switch to TINA9 now. Foreground only. Create ParamRuns/STOP to pause after an item.',ident)
    while not (root/'STOP').exists():
        prev=history()
        queue=[i for i in allids if tries[i]<2 and (i not in prev or prev[i]['status']=='interrupted' or (not tries[i] and '--ids' in sys.argv))]
        if not queue:break
        now=server.sessions()
        if len(now)!=1 or (now[0]['pid'],now[0]['window'])!=ident:
            note('Session changed, stop.');break
        if tries and not now[0]['title'].startswith(('Probe_Lab_','Recheck_Case_','Noname')):
            note('Stop on external document');break
        group=queue[:(3 if not tries else 12)]
        code=play(group)
        new=history()
        changed=[i for i in group if prev.get(i)!=new.get(i)]
        note('Progress',len(new),dict(collections.Counter(r['status'] for r in new.values())))
        for i in changed:tries[i]+=1
        if len(new)<8 or len(new)//24>len(prev)//24:refresh()
        if (root/'STOP').exists():break
        if code:
            last=new[changed[-1]] if changed else {}
            problem=last.get('cleanup_error') or last.get('error','No result')
            if problem=='Pointer moved' and quiet_lab(ident):
                note('Resuming on a fresh lab page')
                if changed:tries[changed[-1]]=max(0,tries[changed[-1]]-1)
                continue
            if problem in ('User interruption','Pointer moved','Not the lab project'):
                note('Safety stop',problem);break
            failures=failures+1 if len(changed)<=1 else 1
            note('Recoverable interruption',problem)
            if 'WinError 5' in problem or 'Access is denied' in problem:
                note('Windows denied control. Stopping.');break
            if failures>4:note('Safety stop after repeated errors');break
            time.sleep(12 if failures==1 else 35)
        else:failures=0
    refresh()
    note('Queue ended. See summary and individual results.')
if __name__=='__main__':
    root.mkdir(exist_ok=True)
    if sys.argv[1:2]==['--worker']:worker(sys.argv[2:])
    elif '--report' in sys.argv:refresh()
    else:supervise()
