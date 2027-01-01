"""Desktop lifecycle and failure boundaries. No actual desktop calls."""
import tempfile
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import Mock, patch
import desktop_host as h

SHEET = dict(pid=7,window=8,title='InsideR_aj16vdbb - Schematic Editor',cls='TSchematicEditor',visible=True)
DATA = dict(foreground=True,editor_ready=True,categories=dict(count=14,index=0),toolbar=dict(total=27))

class HostCases(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.host = h.Host(self.root,'test',False)
        self.addCleanup(self.host.stream.close)
        self.host.publish()
        for key in ('ui','Peer'):
            p = patch.object(h,key)
            setattr(self,key,p.start())
            self.addCleanup(p.stop)
        self.ui.pid.return_value = 7
        self.ui.caption.side_effect = lambda w, cls=False: SHEET['cls' if cls else 'title']
        self.ui.enum.return_value = [8]
        self.ui.u.GetForegroundWindow.return_value = 8
        self.ui.u.IsIconic.return_value = False
        self.Peer.return_value.call.side_effect = self.reply
        self.sheet = SHEET.copy()
        self.sent = []
        self.fault = None

    def reply(self,name,**args):
        if name=='tina_sessions':return [self.sheet]
        if name=='tina_compatibility':
            if self.fault=='permission':return dict(categories=dict(unavailable=True,winerror=5))
            return dict(DATA,categories=dict(count=14,index=self.sent[-1] if self.sent else 0))
        if name=='tina_tools_list':return dict(total=26)
        if name=='tina_select_category':
            if not args.get('execute'):return dict(preview=args['index'],current=DATA['categories'])
            self.sent.append(args['index'])
            if self.fault=='disconnect':raise ConnectionError('Lost after send')
            return dict(index=args['index'])
        raise AssertionError(name)

    def request(self,name='inspect',**params):
        q = self.host.files
        rid = q.submit(self.host.sid,name,params)
        self.host.handle(q.claim(self.host.sid))
        return q.result(rid)

    def test_multi_request(self):
        self.assertTrue(self.request()['verified'])
        self.assertTrue(self.request('category',index=1)['verified'])
        self.assertEqual(self.request()['evidence']['categories']['index'],1)
        self.assertEqual(self.sent,[1])
        self.assertTrue(h.link.status(self.host.files)['online'])
        self.assertTrue(self.request('stop')['verified'])
        self.assertFalse(h.link.status(self.host.files)['online'])

    def test_closed_preflight_worker(self):
        peer = self.Peer.return_value
        self.Peer.side_effect = [ConnectionError('pipe'),peer]
        with patch.object(h.time,'sleep'):
            result = self.request('category',index=3)
        self.assertTrue(result['verified'])
        self.assertEqual(result['attempts'],2)
        self.assertEqual(self.sent,[3])

    def test_lost_ack_does_not_repeat(self):
        self.fault = 'disconnect'
        result = self.request('category',index=2)
        self.assertEqual(result['state'],'review')
        self.assertTrue(result['sent'])
        self.assertEqual(result['attempts'],1)
        self.assertEqual(self.request()['evidence']['categories']['index'],2)
        self.assertEqual(self.sent,[2])

    def test_access_denied_is_recoverable(self):
        self.fault = 'permission'
        r = self.request('category',index=2)
        self.assertEqual(r['state'],'blocked')
        self.assertIn('error 5',r['reason'])
        self.assertFalse(r['sent'])
        self.fault = None
        self.assertTrue(self.request()['verified'])

    def test_auto_resume_when_foreground_returns(self):
        self.ui.u.GetForegroundWindow.side_effect = [9,9,8,8,8]
        with patch.object(h.time,'sleep'):
            r = self.request('category',index=1)
        self.assertTrue(r['verified'])
        self.assertEqual(r['waits'],2)
        self.assertEqual(self.sent,[1])

    def test_focus_lost_after_confirmed_tab(self):
        def send(name,**args):
            r=self.reply(name,**args)
            if name=='tina_compatibility' and self.sent:
                r['foreground']=False
            return r
        self.Peer.return_value.call.side_effect=send
        r=self.request('category',index=3)
        self.assertTrue(r['verified'])
        self.assertFalse(r['evidence']['foreground'])
        self.assertEqual(self.sent,[3])

    def test_changed_document_after_confirmed_tab(self):
        def send(name,**args):
            r=self.reply(name,**args)
            if name=='tina_compatibility' and self.sent:
                self.sheet['title']='Other - Schematic Editor'
            return r
        self.Peer.return_value.call.side_effect=send
        r=self.request('category',index=3)
        self.assertEqual(r['state'],'review')
        self.assertEqual(self.sent,[3])

    def test_unknown_and_dirty_sheets_blocked(self):
        for title in ('ExampleProject - Schematic Editor','Noname* - Schematic Editor','InsideR_12345678* - Schematic Editor'):
            self.sheet['title']=title
            r = self.request('category',index=2)
            self.assertEqual(r['state'],'blocked')
        self.assertFalse(self.sent)

    def test_cancelled_probe_must_belong_to_controller(self):
        folder=self.root/'InsideRun_20270101_000000_abcd1234'
        folder.mkdir()
        f=folder/'ProbeR_12345678.TSC'
        title=f.stem+' - Schematic Editor'
        f.write_bytes(b'fixture')
        with patch.dict(h.jobs.HASHES,resistor=h.hashlib.sha256(b'fixture').hexdigest()):
            self.assertFalse(h.test_sheet(self.root,title))
            log=folder/'run_abcdefgh'/'run.log'
            log.parent.mkdir()
            log.write_text('Command &File/&Open... 6\nFile '+str(f)+'\nConfirm Open Schematic OK\n',encoding='utf8')
            self.assertTrue(h.test_sheet(self.root,title))
            self.assertFalse(h.test_sheet(self.root,title.replace(' - ','* - ')))
            f.write_bytes(b'changed')
            self.assertFalse(h.test_sheet(self.root,title))
            f.write_bytes(b'fixture')
            (folder/'copy_abcdefgh').mkdir()
            self.assertFalse(h.test_sheet(self.root,title))

    def test_stop_file(self):
        (self.root/'STOP').touch()
        with self.assertRaises(InterruptedError):self.host.check()
        self.assertTrue(self.host.halt.is_set())

    def test_changed_pid(self):
        self.ui.pid.return_value=88
        self.assertEqual(self.request('category',index=2)['state'],'blocked')
        self.assertFalse(self.sent)

    def test_no_unpinned_sweeps(self):
        p=self.root/'inputs'
        p.mkdir()
        for action in ('ac_a','ac_b'):
            (p/(action+'.TSC')).write_bytes(b'private site profile not installed')
            with patch.dict(h.jobs.HASHES,{action:None}):
                self.assertNotIn(action,h.available(self.root))
                with self.assertRaises(ValueError): h.jobs.validate(action,{})
        self.Peer.assert_not_called()

    def test_invalid_fixture_unavailable(self):
        p=self.root/'inputs'
        p.mkdir()
        (p/'resistor.TSC').write_bytes(b'not a trusted fixture')
        self.assertNotIn('tools',h.available(self.root))
        self.assertEqual(self.request('resistor',ohms=500)['state'],'blocked')
        self.Peer.assert_not_called()

if __name__=='__main__':main()
