"""Tool inspection tests. All HWNDs and user32 observations are simulated."""
import json
import unittest
from unittest.mock import patch

import tools_inspect as inspect_tools


class InspectTool(unittest.TestCase):
    def setUp(self):
        self.cls = 'TComponentFinder'
        self.title = 'Find Component'
        self.owner = {1:100, 2:100, 11:100, 12:100, 13:100, 14:100}
        self.visible = {1, 2, 11, 12, 13, 14}
        self.children = {11:'TEdit', 12:'TBitBtn', 13:'TStaticText', 14:'TButton'}
        self.labels = {11:'secret-input', 12:'Cancel', 13:'secret-record', 14:'Find'}
        self.style = {}
        self.disabled = set()
        self.calls = 0
        self.entries = [
            ('File/Open...', 1, 'Ctrl+O', True, True),
            ('File/Recent 1', 2, '', True, False),
            ('File/Open Recent/D:\\Projects\\circuit.TSC', 3, '', True, True),
            ('File/History/secret', 4, '', True, True),
            ('Window/secret', 5, '', True, True),
            ('Edit/Copy', 6, 'D:\\secret', False, True),
            ('File/board.cir', 7, '', True, True),
            ('File/2 manual name', 8, '', True, True),
            ('Tools/Protect Circuit...', 9, '', True, True),
        ]
        self.windows = [1,2]
        class Native:
            def IsChild(_,w,k):
                return w==2 and k in self.children
            def IsWindowEnabled(_,k):
                return k not in self.disabled
            def GetWindowLongW(_,k,n):
                self.assertEqual(n,-16)
                return self.style.get(k,0)
            @staticmethod
            def GetForegroundWindow():
                return 2
        def caption(k,cls=False):
            if k==2:
                return self.cls if cls else self.title
            self.assertTrue(cls,'Inspector attempted to read child text')
            return self.children[k]
        p=patch.multiple(inspect_tools.ui, create=True, process=100, editor=1,
                         pid=self.owner.get, visible=lambda w:w in self.visible,
                         u=Native(), top=lambda:self.windows, caption=caption,
                         children=lambda w:list(self.children), actions=lambda w:self.entries)
        p.start()
        self.addCleanup(p.stop)

    def controls(self,w,hidden):
        self.calls+=1
        self.assertEqual((w,hidden),(2,False))
        return [dict(control=k, cls=cls, visible=True, label=self.labels[k],
                     enabled=k not in self.disabled, rect=[0,0,20,50], value='secret-input')
                for k,cls in self.children.items()]

    def inspect(self):
        return inspect_tools.inspect(2,self.controls)

    def test_metadata_and_cancel(self):
        report=self.inspect()
        self.assertEqual(set(report),{'window','title','cls','pid','foreground','enabled',
                                      'controls','menus','cancel_control'})
        self.assertEqual((report['title'],report['window'],report['pid']),
                         ('Find Component',2,100))
        self.assertEqual(report['cancel_control'],12)
        self.assertTrue(report['foreground'])
        self.assertTrue(report['enabled'])
        self.assertEqual(report['controls'][-1]['label'],'Find')
        self.assertEqual(report['menus'][0]['path'],'File/Open...')
        self.assertEqual(report['menus'][0]['shortcut'],'Ctrl+O')
        self.assertFalse(report['menus'][5]['enabled'])

    def test_redaction(self):
        self.title='Netlist Editor - private-input.CIR'
        self.cls='TNetlistEditor'
        self.labels[14]='private-input.CIR'
        report=self.inspect()
        self.assertEqual(report['title'],'[hidden]')
        self.assertEqual(report['menus'][5]['shortcut'],'')
        for i in (1,2,3,4,6,7,8):
            self.assertEqual(report['menus'][i]['path'],'[hidden]')
            self.assertFalse(report['menus'][i]['supported'])
        raw=json.dumps(report)
        for item in ('private-input','Projects','secret','board.cir','manual name','circuit.TSC'):
            self.assertNotIn(item,raw)

    def test_reject_foreign_hidden_or_not_top(self):
        for window in (1,11,88):
            with self.assertRaises(RuntimeError):
                inspect_tools.inspect(window,self.controls)
        self.owner[2]=99
        with self.assertRaises(RuntimeError):
            self.inspect()
        self.owner[2]=100
        self.visible.remove(2)
        with self.assertRaises(RuntimeError):
            self.inspect()
        self.assertEqual(self.calls,0)

    def test_excluded_windows_never_reach_callback(self):
        for self.cls,self.title in [('#32770','Open'), ('TMessageForm','TINA'),
                                    ('TFileDialog','Save As'), ('TPasswordDlg','Input'),
                                    ('TToolDlg','Protect Circuit'), ('TToolDlg','Authorization')]:
            with self.assertRaises(RuntimeError):
                self.inspect()
        self.assertEqual(self.calls,0)

    def test_password_or_foreign_child_stops_before_callback(self):
        self.style[11]=0x20
        with self.assertRaises(RuntimeError):
            self.inspect()
        self.style.clear()
        self.owner[11]=500
        with self.assertRaises(RuntimeError):
            self.inspect()
        self.assertEqual(self.calls,0)

    def test_cancel_must_be_unique_enabled_visible_and_explicit(self):
        self.labels[13]='Cancel'
        self.labels[11]='Cancel'
        self.labels[14]='Cancel All'
        self.assertEqual(self.inspect()['cancel_control'],12)
        self.labels[14]='Cancel'
        self.assertIsNone(self.inspect()['cancel_control'])
        self.children[14]='Button'
        self.style[14]=3  # BS_AUTOCHECKBOX
        self.assertEqual(self.inspect()['cancel_control'],12)
        self.disabled.add(12)
        self.assertIsNone(self.inspect()['cancel_control'])
        self.disabled={2}
        self.assertIsNone(self.inspect()['cancel_control'])

    def test_snapshot_invalidated(self):
        def replaced(w,hidden):
            result=self.controls(w,hidden)
            self.title='Netlist Editor'
            return result
        with self.assertRaisesRegex(RuntimeError,'changed'):
            inspect_tools.inspect(2,replaced)

    def test_unexpected_control_rejected(self):
        def stale(w,hidden):
            result=self.controls(w,hidden)
            result[0]['cls']='TBitBtn'
            return result
        with self.assertRaises(RuntimeError):
            inspect_tools.inspect(2,stale)


if __name__=='__main__':
    unittest.main()
