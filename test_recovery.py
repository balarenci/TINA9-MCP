"""Offline tests for session gating, retests and auxiliary controls."""
import json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import nested,run_parameters as R,param_lab as P,server
class SessionTests(unittest.TestCase):
    def test_queue(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            session={'pid':724,'window':17,'title':'Probe_Lab_trial - Schematic Editor'}
            history={'00-18':{'folder':'F1','status':'label_only'},'00-06':{'folder':'F2','status':'passed'}}
            req=dict(session=[724,17],cases={'00-18':'F1','00-06':'F2'})
            (root/'retest.json').write_text(json.dumps(req),'utf8')
            with patch.object(R,'root',root),patch.object(R.server,'sessions',return_value=[session]),patch.object(R,'history',return_value=history),patch.object(R,'note'):
                self.assertEqual(R.append_retests(['00-04']),['00-04','00-18'])
                self.assertEqual(R.append_retests(['00-18']),['00-18'])
                session['pid']+=1
                self.assertEqual(R.append_retests([]),[])
                session['pid']-=1
                session['title']='Example - Schematic Editor'
                self.assertEqual(R.append_retests([]),[])
                session['title']='Probe_Lab_trial - Schematic Editor'
                history['00-18']['folder']='F3'
                self.assertEqual(R.append_retests([]),[])
    def test_pause(self):
        e=dict(pid=123,window=4,title='Probe_Lab_A - Schematic Editor',visible=True,enabled=True)
        with tempfile.TemporaryDirectory() as temp,patch.object(R,'root',Path(temp)),patch.object(R,'note'),patch.object(R.server,'sessions',return_value=[e]),patch.object(R.server.u,'GetAsyncKeyState',return_value=0) as key,patch.object(R.server.u,'GetCursorPos',return_value=1),patch.object(R.server.u,'GetForegroundWindow',return_value=4),patch.object(R.time,'sleep'):
            self.assertTrue(R.quiet_lab((123,4),.5,0))
            self.assertFalse(R.quiet_lab((123,3),.5,0))
            key.return_value=32768
            self.assertFalse(R.quiet_lab((123,4),.5,0))
            key.return_value=0
            e['title']='Example - Schematic Editor'
            self.assertFalse(R.quiet_lab((123,4),.5,0))
            (Path(temp)/'STOP').touch()
            self.assertFalse(R.quiet_lab((123,4),.5,0))
    def test_retained_default(self):
        profile=dict(kind='numeric',expected='1m',target='1.1m')
        r=dict(kind='numeric',before='1100u',target='1.1m')
        self.assertEqual(P.adjust_target(r,profile,''),'1.1m')
        self.assertEqual(r['target'],'1m')
        r.update(target='2m')
        self.assertEqual(P.adjust_target(r,profile,'2m'),'1.1m')
        self.assertEqual(r['target'],'2m')
        r.update(before='1.5m')
        self.assertEqual(P.adjust_target(r,profile,'2m'),'1m')
        self.assertFalse(P.same(r['before'],P.adjust_target(r,profile,'2m')))
        self.assertEqual(r['target'],'2m')
    def test_dots(self):
        w,h=110,15
        data=bytearray(b'\xff'*(w*h*4))
        with patch.object(nested.L,'rect',return_value=(0,0,w,h)),patch.object(nested.u,'ClientToScreen',return_value=True),patch.object(nested.L.gc,'raster',return_value=(w,h,data)):
            self.assertIsNone(nested.dots(32,(2,1,93,14)))
            for y in (7,8):
                for x in (98,99,101,102,104,105):
                    i=4*(y*w+x);data[i:i+3]=bytes(3)
            self.assertEqual(nested.dots(32,(2,1,93,14)),(102,7))
    def test_guarded_nested_readback(self):
        r=dict(icon_id='00-19',field='Z [Ohm]',row=3)
        with patch.object(nested,'open_child',return_value=1),patch.object(nested,'real_box',return_value=(9,'1')),patch.object(nested.picker,'shot'),patch.object(nested,'finish') as finish,patch.object(nested.L,'read_edit',return_value='1.1'),patch.object(nested.L,'guard'),patch.object(nested.parts,'send'):
            nested.complex_value(3,7,Path('x'),r,'before')
            self.assertEqual(r['before'],'1')
            self.assertEqual(r['target'],'1.1')
            finish.assert_called_once_with(3,1,True)
            self.assertEqual(nested.complex_value(3,7,Path('x'),r,'reopen'),'1')
            finish.assert_called_with(3,1)
    def test_tables(self):
        a=server.run('tina_param_profiles',{'limit':300})
        self.assertEqual(a['total'],234)
        self.assertEqual(sum(bool(i['model']) for i in a['items']),80)
        self.assertEqual({i['icon_id'] for i in a['items'] if i['profile']['expected']=='Complex'},nested.IDS)
if __name__=='__main__':unittest.main()
