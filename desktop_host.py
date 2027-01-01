"""User-started TINA9 controller. One desktop owner, one operation in flight."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import desktop_jobs as jobs
import desktop_tools
import desktop_link as link
from desktop_queue import Queue
import winui as ui

_TEST = re.compile(r'(?:Noname ?[0-9]*|InsideR_[a-z0-9_]{8}|(?:ReadR|SweepA|SweepB)_[0-9a-f]{8})(?:\.TSC)? - Schematic Editor', re.I)


def require(test, reason):
    if not test:
        raise RuntimeError(reason)


def identity(row):
    return {k:row[k] for k in ('pid','window','title')}


def test_sheet(root, title):
    if _TEST.fullmatch(title):
        return True
    # A closed R1 dialog may leave the original disposable ProbeR copy.
    # Never trust its title alone or accept an unsaved '*' indicator.
    m = re.fullmatch(r'(ProbeR_[0-9a-f]{8})(?:\.TSC)? - Schematic Editor',title)
    if not m:
        return False
    try:
        files = list(root.glob('InsideRun_????????_??????_????????/'+m[1]+'.TSC'))
        if len(files)!=1:
            return False
        f = files[0]
        d = f.parent
        if (not re.fullmatch(r'InsideRun_\d{8}_\d{6}_[a-z0-9_]{8}',d.name) or
                not jobs._plain(d) or d.resolve(strict=True)!=d or list(d.glob('copy_*'))):
            return False
        jobs._read(f,jobs.HASHES['resistor'])
        logs = list(d.glob('run_????????/run.log'))
        if len(logs)!=1 or not jobs._plain(logs[0].parent):
            return False
        lines = jobs._read(logs[0]).decode('utf8').splitlines()
        return (len(lines)==3 and lines[0].startswith('Command &File/&Open...')
                and lines[1]=='File '+str(f) and lines[2].startswith('Confirm Open Schematic '))
    except (RuntimeError,ValueError,OSError):
        return False


def available(root):
    actions = ['inspect','category','stop']
    folder = root/'inputs'
    for name, digest in jobs.HASHES.items():
        if not digest:
            continue
        try:
            require(jobs._plain(folder), 'Invalid fixture directory')
            jobs._read(folder/(name+'.TSC'), digest)
        except (RuntimeError, OSError, ValueError):
            continue
        actions.append(name)
        if name == 'resistor':
            actions.append('tools')
    return actions


class Peer:
    """Private stdio child. No user-provided program, environment or tool routes."""
    def __init__(self, folder, version, binary):
        args = [sys.executable]
        if getattr(sys, 'frozen', False):
            require(hashlib.sha256(Path(sys.executable).read_bytes()).digest() == binary, 'Controller changed')
        else:
            args += ['-B','-X','utf8',str(Path(__file__).with_name('server.py'))]
        self.n = 0
        self.lines = queue.Queue()
        self.proc = subprocess.Popen(args+['--allow-control'], env=dict(os.environ,TINA9_WORKSPACE=str(folder)),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=self._receive, daemon=True).start()
        try:
            hello = self.rpc('initialize', dict(protocolVersion='2025-06-18',capabilities={},
                       clientInfo=dict(name='tina9-desktop',version=version)))
            require(hello['serverInfo'] == {'name':'tina9-local','version':version}, 'Worker identity changed')
            self.send(dict(jsonrpc='2.0',method='notifications/initialized'))
            require(len(self.rpc('tools/list',{})['tools']) == 71, 'Unexpected worker catalog')
        except BaseException:
            self.close()
            raise

    def _receive(self):
        try:
            for line in self.proc.stdout:
                self.lines.put(line)
        finally:
            self.lines.put(None)

    def send(self, doc):
        self.proc.stdin.write((json.dumps(doc)+'\n').encode('ascii'))
        self.proc.stdin.flush()

    def rpc(self, method, params, timeout=30):
        self.n += 1
        self.send(dict(jsonrpc='2.0',id=self.n,method=method,params=params))
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError('Worker response timeout') from None
        if not line:
            raise ConnectionError('Worker disconnected')
        doc = json.loads(line)
        require(doc.get('jsonrpc') == '2.0' and doc.get('id') == self.n and 'result' in doc, 'Unexpected worker reply')
        return doc['result']

    def call(self, name, **kw):
        r = self.rpc('tools/call',dict(name=name,arguments=kw), 180 if name=='tina_ac' else 50)
        text = r['content'][0]['text']
        if r['isError']:
            raise RuntimeError(name+' '+text[:320])
        return json.loads(text)

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            # Only this controller's private worker. Never terminate the TINA process.
            self.proc.terminate()
            self.proc.wait(timeout=10)
        self.proc.stdout.close()


class Task:
    def __init__(self, host, req, folder):
        self.host, self.req, self.folder = host, req, folder
        self.action = req['action']
        self.params = req['params']
        self.initial = None
        self.posted = False
        self.attempts = 0
        self.waits = 0
        self.last_error = None

    def call(self, name, **args):
        self.host.check()
        if self.initial:
            e = self.initial
            require(args.get('pid', e['pid']) == e['pid'] and ui.pid(e['window']) == e['pid']
                    and ui.caption(e['window'],1) == 'TSchematicEditor','Editor changed')
            if not self.posted:
                require(ui.caption(e['window']) == e['title'], 'Sheet changed during preflight')
        if args.get('execute'):
            if not self.posted:
                require(self.initial and name in ('tina_select_category','tina_open')
                        and args['title'] == self.initial['title'] and self.ready()
                        and test_sheet(self.host.root,self.initial['title']), 'Focus or target changed')
            # Seal before sending. Loss of the acknowledgment must never cause a replay.
            self.posted = True
        try:
            result = self.peer.call(name,**args)
        except Exception as exc:
            self.last_error = str(exc)[:360]
            self.host.log('RPC error',name,self.last_error)
            raise
        if name == 'tina_sessions' and self.initial and not self.posted:
            require(len(result)==1 and identity(result[0])==self.initial, 'Unexpected TINA session')
        return result

    def ready(self, focus=False):
        e = self.initial
        w = e['window']
        if (ui.pid(w)!=e['pid'] or ui.caption(w)!=e['title'] or not ui.u.IsWindowVisible(w)
                or not ui.u.IsWindowEnabled(w) or ui.u.IsIconic(w)):
            return False
        if any(h!=w and ui.pid(h)==e['pid'] and ui.u.IsWindowVisible(h) and ui.caption(h,1) not in jobs._IGNORE
               for h in ui.enum()):
            return False
        if focus and ui.u.GetForegroundWindow()!=w:
            ui.u.SetForegroundWindow(w)
        return ui.u.GetForegroundWindow()==w

    def connect(self):
        deadline = time.monotonic()+90
        while True:
            rows = self.call('tina_sessions')
            if rows or self.action=='inspect':
                break
            require(time.monotonic()<deadline,'No TINA editor')
            if not self.waits:
                self.host.update(state='waiting_editor')
                self.host.log('WAIT editor')
            self.waits += 1
            time.sleep(.7)
        require(len(rows)==1 and rows[0]['cls']=='TSchematicEditor', 'Expected exactly one TINA9 editor')
        e = identity(rows[0])
        require(not self.initial or self.initial==e,'Editor changed on reconnect')
        self.initial = e
        if self.action!='inspect':
            require(test_sheet(self.host.root,e['title']), 'Use an unmodified blank or dedicated test sheet')
            focus = self.host.focus
            last = None
            quiet = 0
            while True:
                ready = self.ready(focus)
                if ready and self.action!='category':
                    from ctypes import wintypes
                    point = wintypes.POINT()
                    pos = (point.x, point.y) if ui.u.GetCursorPos(ctypes.byref(point)) else None
                    quiet = quiet + 1 if pos and pos==last else 0
                    last = pos
                    if quiet >= 5:
                        break
                elif ready:
                    break
                else:
                    last = None
                    quiet = 0
                focus = False
                self.host.check()
                require(ui.pid(e['window'])==e['pid'] and ui.caption(e['window'])==e['title'],'Test sheet changed')
                require(time.monotonic()<deadline,'Foreground or modal wait expired')
                if self.waits%20==0:
                    self.host.update(state='waiting_foreground')
                    self.host.log('WAIT foreground, dialogs or cursor idle')
                self.waits += 1
                time.sleep(.45)
        if self.waits:
            self.host.log('RESUME after wait',self.waits)
        self.host.update(state='preflight')
        data = self.call('tina_compatibility',pid=e['pid'])
        c = data['categories']
        if c.get('unavailable'):
            self.host.log('Control read failed',c.get('reason'),c.get('winerror'))
            if c.get('winerror')==5:
                raise PermissionError('Windows error 5 (access_denied). Check desktop session and integrity level')
            raise ConnectionError('Control unavailable')
        require(c['count']==14 and 0<=c['index']<14,'Unexpected category layout')
        self.host.log('READY pid',e['pid'],'category',c['index'],'of',c['count'])
        return data

    def perform(self, data):
        e = self.initial
        pid = e['pid']
        if self.action=='inspect':
            routes = self.call('tina_tools_list',pid=pid)
            return dict(verified=routes['total']==26, evidence=dict(pid=pid, window=e['window'],
                foreground=data['foreground'], editor_ready=data['editor_ready'], categories=data['categories'],
                tools=routes['total'],toolbar=data['toolbar']['total'],test_sheet=bool(test_sheet(self.host.root,e['title']))))
        self.host.update(state='running')
        if self.action=='category':
            i = self.params['index']
            before = data['categories']['index']
            kw = dict(pid=pid,title=e['title'],index=i,expected=before)
            plan = self.call('tina_select_category',**kw)
            require(plan['preview']==i and plan['current']['index']==before,'Category preview mismatch')
            self.host.log('CATEGORY', before, '->', i)
            ack = self.call('tina_select_category',execute=True,**kw)
            final = self.call('tina_compatibility',pid=pid)
            after = final['categories']['index']
            # A tab change can be read back even if focus left just after the key was sent.
            # Do not focus the window or send another key during this verification.
            same = self.call('tina_sessions')
            require(len(same)==1 and identity(same[0])==e and final['editor_ready']
                    and final['categories']['count']==14 and ack['index']==after==i,
                    'Category read-back mismatch')
            if not final['foreground']:
                self.host.log('CATEGORY verified after focus change', after)
            return dict(verified=True, evidence=dict(before=before,after=after,foreground=final['foreground']))
        ui.editor, ui.process, ui.folder = e['window'], pid, self.folder
        inputs = self.host.root/'inputs'
        handlers = (self.folder,self.call,self.host.check,self.host.log)
        if self.action=='tools':
            r = desktop_tools.execute(self.params['key'],inputs/'resistor.TSC',*handlers)
        else:
            r = jobs.execute(self.action,self.params,inputs/(self.action+'.TSC'),*handlers)
        if r['verified']:
            end = r['editor']
            require(end['pid']==pid and end['window']==e['window'] and ui.caption(e['window'])==end['title'],
                    'Final editor mismatch')
        elif self.last_error:
            r['worker_error'] = self.last_error
        return r

    def run(self):
        link.validate(self.action,self.params)
        require(self.action in available(self.host.root),'Missing or changed test file')
        for attempt in (1,2,3):
            self.attempts = attempt
            self.host.check()
            self.peer = None
            try:
                self.peer = Peer(self.folder,self.host.version,self.host.binary)
                data = self.connect()
                return self.perform(data)
            except OSError as exc:
                if self.posted or isinstance(exc,(InterruptedError,PermissionError)) or attempt==3 or any(self.folder.iterdir()):
                    raise
                self.host.log('RECONNECT preflight',attempt,type(exc).__name__)
                time.sleep(.5*attempt)
            finally:
                if self.peer:
                    self.peer.close()


class Host:
    def __init__(self, root, version, focus):
        self.root, self.version, self.focus = root, version, focus
        self.files = Queue(root)
        self.sid = uuid.uuid4().hex
        self.binary = hashlib.sha256(Path(sys.executable).read_bytes()).digest() if getattr(sys,'frozen',False) else None
        self.halt = threading.Event()
        self.lock = threading.RLock()
        name = 'monitor_'+self.sid+'.log'
        self.stream = (root/name).open('x',encoding='utf8')
        self.info = dict(session=self.sid,controller_pid=os.getpid(),version=version,log=name,
                         state='idle',job=None,actions=available(root),events=[],last_result=None)

    def log(self,*args):
        text = ' '.join(map(str,args)).replace('\n',' ').replace('\r',' ')[:500]
        line = time.strftime('%Y-%m-%dT%H:%M:%S')+' '+text
        with self.lock:
            self.info['events'] = self.info['events'][-4:]+[line]
            print(line,file=self.stream,flush=True)
            print(line.encode('ascii','backslashreplace').decode('ascii'),flush=True)

    def update(self,**kw):
        with self.lock:
            self.info.update(kw)

    def publish(self):
        with self.lock:
            self.files.publish(dict(self.info,heartbeat=time.time()))

    def beat(self):
        failures = 0
        while not self.halt.wait(1):
            try:
                self.publish()
                failures = 0
            except Exception as exc:
                failures += 1
                if failures>=3:
                    self.halt.set()
                self.log('Heartbeat failure',exc)

    def check(self):
        if self.halt.is_set() or (self.root/'STOP').exists():
            self.halt.set()
            raise InterruptedError('STOP requested')
        self.files._guard()
        active = self.files.status()
        require(active and active['session']==self.sid, 'Controller session changed')

    def handle(self, req):
        rid, action = req['id'], req['action']
        self.update(state='preflight',job=dict(id=rid,action=action))
        self.log('CLAIM',rid,action,req['params'])
        self.publish()
        task = None
        folder = None
        try:
            self.check()
            require(req['session']==self.sid,'Request belongs to another session')
            link.validate(action,req['params'])
            if action=='stop':
                result = dict(verified=True,state='stopping')
                self.halt.set()
            else:
                folder = Path(tempfile.mkdtemp(prefix=time.strftime('InsideRun_%Y%m%d_%H%M%S_'),dir=self.root))
                task = Task(self,req,folder)
                result = task.run()
                result['state'] = 'verified' if result.get('verified') is True else 'review'
        except Exception as exc:
            state = 'interrupted' if isinstance(exc,InterruptedError) else 'review' if task and task.posted else 'blocked'
            result = dict(verified=False,state=state,reason=type(exc).__name__+' '+str(exc)[:400])
        result.update(id=rid,action=action,session=self.sid,output=folder.name if folder else None,
                      attempts=task.attempts if task else 0,waits=task.waits if task else 0,
                      sent=bool(task and task.posted))
        self.log('DONE',rid,action,result['state'],result.get('reason',''),result.get('worker_error',''))
        self.files.complete(rid,json.loads(json.dumps(result,allow_nan=False)))
        self.update(job=None,state='idle' if not self.halt.is_set() else 'stopping',
                    last_result=dict(id=rid,action=action,state=result['state']),actions=available(self.root))
        self.publish()

    def run(self):
        beat = threading.Thread(target=self.beat,daemon=True)
        try:
            self.log('TINA9 desktop',self.version,'session',self.sid)
            self.log('Only local test actions:',', '.join(self.info['actions']))
            self.log('Keep this console open. Ctrl+C or STOP file to exit. No administrator rights needed.')
            self.publish()
            beat.start()
            while not self.halt.is_set():
                try:
                    self.check()
                    req = self.files.claim(self.sid)
                except InterruptedError:
                    break
                if req:
                    self.handle(req)
                else:
                    self.halt.wait(.3)
        except KeyboardInterrupt:
            self.log('Operator interrupt. Never replay an unconfirmed action.')
        finally:
            self.halt.set()
            if beat.ident is not None:
                beat.join(5)
            self.log('STOPPED',self.sid)
            self.update(state='stopped')
            try:
                self.publish()
            finally:
                self.stream.close()


def serve(folder,version,focus=False):
    # A named handle is scoped to the interactive logon session, never to a service.
    k = ctypes.WinDLL('kernel32',use_last_error=True)
    create = k.CreateMutexW
    create.argtypes = (ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p)
    create.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    ctypes.set_last_error(0)
    m = create(None,False,r'Local\TINA9-MCP-v0212-Desktop-Controller')
    error = ctypes.get_last_error()
    if not m:
        raise ctypes.WinError(error)
    try:
        require(error!=183,'Controller already running in this desktop session')
        folder.mkdir(parents=True,exist_ok=True)
        require(not (folder/'STOP').exists(),'STOP file present. Remove only to deliberately start a new session.')
        Host(folder,version,focus).run()
    finally:
        k.CloseHandle(m)
