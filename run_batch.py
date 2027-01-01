import os,time,json,csv,argparse
from pathlib import Path
import batch,client
mode=os.getenv('TINA9_PICK_MODE')
tool='tina_pick' if mode else 'tina_batch'
root=Path(__file__).resolve().parent/('Review' if mode=='review' else 'Batch')
def report():
    last={}
    for p in sorted(root.glob('Lab_*/results.jsonl'),key=lambda p:p.stat().st_mtime_ns):
        for line in p.read_text('utf8').splitlines():
            if line.strip():
                r=json.loads(line);last[r['icon_id']]=r
    cols='icon_id category hint status place left right mirror mirror_back read write delete before requested after dialog row_y hint_verified error lab'.split()
    with (root/'status.tmp').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,cols,extrasaction='ignore');w.writeheader()
        for i in batch.icons():w.writerow(last.get(i['icon_id'],dict(i,status='pending')))
    (root/'status.tmp').replace(root/'status.csv')
    return last
def ready(ids,timeout=120,preview_only=False):
    print('Switch to TINA9 now. Restore the schematic and close dialogs. Waiting up to',timeout,'seconds.',flush=True)
    deadline=time.monotonic()+timeout
    locked=None
    stable=0
    previous=None
    def note(msg):
        nonlocal previous
        if msg!=previous:
            print(msg,flush=True)
            with (root/'startup.log').open('a',encoding='utf8') as f:print(time.strftime('%Y-%m-%d %H:%M:%S'),msg,file=f)
            previous=msg
    while time.monotonic()<deadline:
        if (root/'STOP').exists():raise SystemExit('Stopped')
        sessions=client.call('tina_sessions')
        if len(sessions)>1:raise SystemExit('Multiple editors. Keep one TINA9 session.')
        if not sessions:
            stable=0;note('Waiting for TINA9 schematic');time.sleep(.5);continue
        e=sessions[0]
        identity=(e['pid'],e['window'])
        if locked is None:locked=identity
        if identity!=locked:raise SystemExit('TINA9 session changed. Restart launcher.')
        w=e['window']
        if not e['visible'] or batch.u.IsIconic(w):reason='Restore the hidden or minimized schematic'
        elif not e['enabled']:
            dialogs=client.call('tina_windows',pid=e['pid'])
            reason='Close modal dialog '+str([(d['cls'],d['title']) for d in dialogs if d['window']!=w and d['cls']!='TApplication'])
        elif not preview_only and batch.u.GetForegroundWindow()!=w:reason='Waiting for foreground schematic'
        else:reason=''
        if reason:
            stable=0;note(reason);time.sleep(.5);continue
        if not stable or title!=e['title']:
            title=e['title'];stable=1
            note('Checking '+str(identity)+' '+title)
        else:stable+=1
        if stable>=3:
            kw=dict(pid=e['pid'],title=title,query=' '.join(ids))
            if mode=='inspect':kw['probe']=True
            try:result=client.call(tool,**kw)
            except ValueError as exc:
                if str(exc)!='Check active window and title':raise
                note('Window changed during preview. Retrying.');stable=0;time.sleep(.5);continue
            if result['count']!=len(ids):raise RuntimeError('Count mismatch')
            if preview_only or batch.u.GetForegroundWindow()==w:
                note('Preview OK '+str(result));return kw
            stable=0
        time.sleep(.4)
    raise SystemExit('Window timeout. See Batch/startup.log')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--report',action='store_true')
    parser.add_argument('--ids',nargs='+')
    parser.add_argument('--retry',action='store_true')
    parser.add_argument('--preview-only',action='store_true')
    a=parser.parse_args()
    root.mkdir(exist_ok=True)
    last=report()
    ids=[i['icon_id'] for i in batch.icons() if (not a.ids or i['icon_id'] in a.ids) and (a.ids or i['icon_id'] not in last or a.retry and last[i['icon_id']]['status']=='interrupted')]
    print(root,'selected',len(ids),flush=True)
    if a.report or not ids:raise SystemExit
    if (root/'STOP').exists():raise SystemExit('Remove Batch/STOP to resume')
    os.environ['TINA9_WORKSPACE']=str(root)
    client.start(True)
    try:
        kw=ready(ids,preview_only=a.preview_only)
        if not a.preview_only:
            print(client.call(tool,execute=True,**kw))
    finally:
        client.stop();report()

