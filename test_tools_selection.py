"""No TINA or desktop messages are used."""
import unittest
from unittest.mock import patch, Mock
import tools_selection as sel

class TestSelect(unittest.TestCase):
    def setUp(self):
        self.text=''
        self.history=[]
        self.caret=0
        self.undo=self.modified=0
        self.fg=2
        self.override=None
        self.authorized=True
        self.stamp=(1,'TI_Class','Interpreter-<noname.ipr>',41)
        def fake(obj, name, **kwargs):
            m=patch.object(obj,name,**kwargs)
            self.addCleanup(m.stop)
            return m.start()
        fake(sel.tools_special,'_test_copy',side_effect=lambda _:self.authorized)
        fake(sel.menus,'_identity',side_effect=lambda *_:self.stamp)
        fake(sel.menus.inspect,'_safe_children',return_value={4:'TMemo'})
        self.invoke=fake(sel.menus,'invoke',side_effect=self.fire)
        u=fake(sel.ui,'u')
        u.GetForegroundWindow.side_effect=lambda:self.fg
        u.GetWindowLongW.return_value=0
        fake(sel.ui,'process',create=True,new=1)
        fake(sel.ui,'editor',create=True,new=10)
        fake(sel.ui,'pid',return_value=sel.ui.process)
        fake(sel.ui,'caption',return_value='TMemo')
        for name in ('visible','enabled'):fake(sel.ui,name,return_value=True)
        fake(sel.parts,'send',side_effect=self.send)

    def send(self,k,msg,a,b):
        self.assertEqual(k,4)
        if msg==12:
            self.text=b.value
            self.history.append(self.text)
            self.caret=(len(self.text)*65537 if self.override=='end' else
                        len(self.text)<<16 if self.override=='selected' else 0)
            return 1
        if msg==13:b.value=self.text
        if msg==194:
            self.text=self.text[:self.caret&65535]+b.value+self.text[self.caret>>16:]
            return 1
        if msg==176 and self.text and self.override=='packed':
            return 3
        if msg==176 and a and self.override=='pointers':
            a._obj.value=self.caret&65535
            b._obj.value=self.caret>>16
            return 3
        if msg==177:self.caret=a+(b<<16)
        return {14:len(self.text),13:len(self.text),184:self.modified,198:self.undo,
                176:self.caret,177:0}[msg]

    def fire(self,*_):
        if self.override=='focus':self.fg=99
        if self.override=='input':self.text='abc'
        if self.override=='exception':raise RuntimeError('Menu disappeared')
        if self.override!='none':self.caret=len(self.text)<<16
        return dict(verified=True,effect='all_selected',posted=True)

    def probe(self):
        return sel.probe('interpreter',2,Mock())

    def test_empty_roundtrip_with_real_selection_required(self):
        self.assertTrue(self.probe()['verified'])
        self.assertEqual(self.history,['   ',''])
        self.assertEqual(self.invoke.call_count,1)
        self.override='none'
        self.assertFalse(self.probe()['verified'])
        self.assertEqual(self.text,'')

    def test_no_touch_on_modified_undo_user_content_or_wrong_fixture(self):
        for key, value in [('text','user'),('undo',1),('modified',1),('authorized',False),
                            ('stamp',(1,'TI_Class','Other',42))]:
            original=getattr(self,key)
            setattr(self,key,value)
            with self.assertRaises(RuntimeError):self.probe()
            setattr(self,key,original)
        self.assertFalse(self.history)
        self.assertFalse(self.invoke.called)

    def test_independent_outputs_and_cross_bitness_length(self):
        for mode in ('packed','pointers'):
            self.override=mode
            result=self.probe()
            self.assertTrue(result['verified'])
            self.assertEqual(self.text,'')
            if mode=='packed':self.assertEqual(result['test_lengths'],[4,1])
            else:self.assertEqual(result['final_range'],(0,3))
        self.assertEqual(self.invoke.call_count,2)

    def test_end_caret_and_auto_selection(self):
        for mode in ('end','selected'):
            self.override=mode
            result=self.probe()
            self.assertEqual(result['initial_range'],(3,3))
            self.assertEqual(result['final_range'],(0,3))
            self.assertTrue(result['verified'])
            self.assertEqual(self.text,'')

    def test_never_replace_external_edits(self):
        self.override='input'
        with self.assertRaises(RuntimeError):self.probe()
        self.assertEqual(self.text,'abc')

    def test_never_write_after_focus_loss(self):
        self.override='focus'
        with self.assertRaises(RuntimeError):self.probe()
        self.assertEqual(self.history,['   '])

    def test_pristine_restore_on_dispatch_exception(self):
        self.override='exception'
        with self.assertRaisesRegex(RuntimeError,'disappeared'):self.probe()
        self.assertEqual(self.history,['   ',''])
        self.assertEqual(self.invoke.call_count,1)

    def test_blank_flowchart_picture_export_is_manual_only(self):
        self.assertNotIn('File/Save Flowchart Picture As...',sel.menus.auto_paths('flowchart_editor'))
        self.assertIn('File/Save Flowchart As...',sel.menus.auto_paths('flowchart_editor'))

if __name__=='__main__':unittest.main()
