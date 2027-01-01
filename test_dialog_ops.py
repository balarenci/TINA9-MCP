"""Mock TINA and exercise three native controls in our own hidden test window."""
import ctypes
import os
import unittest
from unittest.mock import patch

import dialog_ops as api


class DialogOps(unittest.TestCase):
    def setUp(self):
        self.base = dict(pid=9, window=2, title='AC settings')
        self.options = ['A', 'B', 'C']
        self.index = {3:0, 4:1}
        self.check = 0
        self.sent = []
        self.focus = 2
        self.classes = {1:'TSchematicEditor',2:'TACTransferDlg',3:'TComboBox',4:'TListBox',
                        5:'TCheckBox',6:'TFloatEdit',7:'TEdit',8:'Button',9:'TGroupButton'}
        self.style = {3:3,4:0,5:3,6:0,7:0x20,8:1,9:9}
        self.locked = set()
        self.strings = {5:'&Phase',6:' 1.3E-5 ',9:'Linear'}
        self.revert = False
        self.detach = False
        self.parent = {k:2 for k in self.style}
        def install(target, **kwargs):
            p=patch.multiple(target, create=True, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        def guard(h):
            if self.focus != h:
                raise RuntimeError('Lost foreground')
        def caption(h, cls=False):
            return self.classes[h] if cls else self.base['title']
        def is_child(h,k):
            return h==2 and k in self.style
        win=type('MockUI',(),{})()
        win.IsChild=is_child
        win.GetParent=lambda k:self.parent[k]
        win.GetWindowLongW=lambda k,_:self.style[k]
        win.GetDlgCtrlID=lambda k:100+k
        win.IsWindowEnabled=lambda k:k not in self.locked
        win.IsIconic=lambda k:False
        install(api,u=win)
        install(api.ui,process=9,editor=1,pid=lambda k:9,caption=caption,visible=lambda k:True,
                top=lambda:[1,2],children=lambda h:list(self.style),enabled=lambda k,h:k not in self.locked)
        install(api.lab,guard=guard)
        install(api.parts,send=self.send)
        install(api.time,sleep=lambda _:None)

    def send(self,k,msg,x=0,y=0):
        if msg == 13:
            self.assertNotEqual(k,7)
            y.value = self.strings[k]
            return len(y.value)
        if msg == 0xF0:
            return self.check
        if msg == 0xF5:
            self.assertEqual(k,5)
            self.sent.append((k,msg))
            self.check ^= 1
            return 0
        if msg == 0x111:
            self.assertEqual(k,2)
            self.assertEqual(x,0x10000+100+y)
            self.sent.append((k,msg,y))
            if self.revert:
                self.index[y]=0
            return 0
        codes = api.COMBO if k == 3 else api.LIST
        if msg == 0x157:
            return 0
        if msg == codes[0]:
            return len(self.options)
        if msg == codes[1]:
            return self.index[k]
        if msg == codes[2]:
            return len(self.options[x])
        if msg == codes[3]:
            y.value = self.options[x]
            return len(y.value)
        if msg == codes[4]:
            self.sent.append((k,msg,x))
            self.index[k] = x
            if self.detach:
                self.parent[k]=100
            return x
        self.fail(f'Unexpected message {msg}')

    def call(self,name='values',**kw):
        return api.run('tina_dialog_'+name,{**self.base,**kw})

    def choose(self,**kw):
        return self.call('select',**{**dict(control=3,expected=0,label='A',index=2,value='C'),**kw})

    def toggle(self,**kw):
        return self.call('check',**{**dict(control=5,label='Phase',expected=0,index=1),**kw})

    def test_snapshot_and_page(self):
        rows=self.call()
        self.assertEqual(rows['total'],5)
        self.assertEqual(rows['skipped'],2)
        self.assertEqual(rows['items'][2]['label'],'Phase')
        self.assertEqual(rows['items'][3]['value'],'1.3E-5')
        self.assertEqual(rows['items'][4]['kind'],'read_only')
        page=self.call(control=3,offset=1,limit=1)['item']
        self.assertEqual(page['items'],[dict(index=1,value='B')])
        for bad in (dict(control=7),dict(control=19),dict(limit=301),dict(offset=-1),dict(limit=0)):
            with self.assertRaises(RuntimeError):
                self.call(**bad)
        self.assertFalse(self.sent)

    def test_preview_and_exact_selection(self):
        self.assertTrue(self.choose()['preview'])
        self.assertTrue(self.toggle()['preview'])
        self.assertFalse(self.sent)
        self.assertEqual(self.choose(execute=True)['after']['label'],'C')
        result=self.choose(control=4,expected=1,label='B',execute=True)
        self.assertTrue(result['verified'])
        self.assertFalse(result['confirmed'])
        self.assertEqual(self.sent,[(3,0x14E,2),(2,0x111,3),(4,0x186,2),(2,0x111,4)])

    def test_checkbox_no_double_toggle(self):
        data=self.toggle(execute=True)
        self.assertEqual(data['after']['state'],1)
        self.assertFalse(self.toggle(expected=1,execute=True)['changed'])
        with self.assertRaises(RuntimeError):
            self.toggle(execute=True)
        self.assertEqual(self.sent,[(5,0xF5)])

    def test_no_initial_selection(self):
        self.index[3]=-1
        self.assertEqual(self.call(control=3)['item']['label'],'')
        self.assertTrue(self.choose(expected=-1,label='',execute=True)['verified'])

    def test_reject_wrong_identity_and_stale_selection(self):
        for bad in (dict(title='elsewhere'),dict(pid=7),dict(label='a'),dict(value='c'),
                    dict(expected=1),dict(index=-1),dict(index=3),dict(control=6)):
            with self.assertRaises(RuntimeError):
                self.choose(execute=True,**bad)
        for bad in (dict(control=8),dict(control=9),dict(label='other'),dict(index=2)):
            with self.assertRaises(RuntimeError):
                self.toggle(execute=True,**bad)
        self.locked.add(3)
        with self.assertRaises(RuntimeError):
            self.choose(execute=True)
        self.assertFalse(self.sent)

    def test_reject_unsafe_context_or_style(self):
        for cls in ('#32770','TSchematicEditor','TPartPicker','TMessageForm','TDFWindow'):
            self.classes[2]=cls
            with self.assertRaises(RuntimeError):
                self.choose(execute=True)
        self.classes[2]='TACTransferDlg'
        self.style[4]=0x800
        self.style[3]=0x13
        for k in (3,4):
            with self.assertRaises(RuntimeError):
                self.call(control=k)
        self.focus=1
        with self.assertRaises(RuntimeError):
            self.toggle(execute=True)
        self.assertFalse(self.sent)

    def test_reverify_parent_before_notification(self):
        self.detach=True
        with self.assertRaises(RuntimeError):
            self.choose(execute=True)
        self.assertEqual(self.sent,[(3,0x14E,2)])

    def test_failed_readback_is_not_success(self):
        self.revert=True
        with self.assertRaisesRegex(RuntimeError,'readback'):
            self.choose(execute=True)


class NativeControls(unittest.TestCase):
    def test_native_selection(self):
        """Use only this process's hidden window, without TINA, focus or input devices."""
        u=api.u
        def create(cls,label,style,parent=0,cid=0):
            h=u.CreateWindowExW(0,ctypes.c_wchar_p(cls),ctypes.c_wchar_p(label),style,
                                0,0,300,100,parent,cid,0,0)
            if not h:
                raise ctypes.WinError(ctypes.get_last_error())
            return h

        h=create('Static','Fixture',0)
        self.addCleanup(u.DestroyWindow,h)
        self.assertFalse(u.IsWindowVisible(h))
        combo=create('ComboBox','',0x40000003,h,100)
        single=create('ListBox','',0x40000001,h,101)
        check=create('Button','&Phase',0x40000003,h,102)
        for control,append in [(combo,0x143),(single,0x180)]:
            for i,v in enumerate(['one','two','three']):
                self.assertEqual(api.parts.send(control,append,0,ctypes.c_wchar_p(v)),i)
        with patch.multiple(api.ui,create=True,process=os.getpid(),visible=lambda k:u.IsChild(h,k),
                            children=lambda k:api.ui.enum(k)), \
                patch.object(api,'_dialog',return_value='TACTransferDlg'):
            args=dict(pid=os.getpid(),title='Fixture',window=h)
            self.assertEqual(api.run('tina_dialog_values',args)['total'],3)
            for control in (combo,single):
                r=api.run('tina_dialog_select',dict(args,control=control,label='',expected=-1,
                                                    value='three',index=2,execute=True))
                self.assertEqual(r['after']['index'],2)
                self.assertEqual(r['after']['label'],'three')
            r=api.run('tina_dialog_check',dict(args,control=check,label='Phase',expected=0,
                                               index=1,execute=True))
            self.assertEqual(r['after']['state'],1)
        self.assertFalse(u.IsWindowVisible(h))


if __name__=='__main__':
    unittest.main()
