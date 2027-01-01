"""Exercise Analysis setup dispatch with simulated TINA controls only."""
from unittest import TestCase, main
from unittest.mock import patch
from types import SimpleNamespace

import analysis_ops as op


class AnalysisTests(TestCase):
    def setUp(self):
        self.p = 100
        self.w = 11
        self.h = 12
        self.foreground = self.w
        self.visible = [self.w]
        self.cls = {self.w:'TSchematicEditor',self.h:'TACTransferDlg'}
        self.names = {self.w:'copy - Schematic Editor',self.h:'Settings'}
        self.rows = [(path, j+700, '', True, True)
                     for j,path in enumerate([*op.SETUP,*sorted(op.NOTICES)])]
        self.rows.extend([('Analysis/ERC...', 800, '', True, True),
                          ('File/Save', 801, '', True, True)])
        self.args = dict(pid=self.p,window=self.w,title=self.names[self.w],
                         path='Analysis/AC Analysis/AC Transfer Characteristic...')
        self.posts = []
        self.cancel = dict(control=99,cls='TBitBtn',label='Cancel',enabled=True,visible=True)
        self.items = [self.cancel]
        self.action = self.open
        self.windows = SimpleNamespace(
            GetForegroundWindow=lambda: self.foreground,
            IsWindowEnabled=lambda h: h==self.foreground,
            IsIconic=lambda h: False)
        ctx = patch.multiple(op.ui,create=True,process=self.p,editor=self.w,u=self.windows,
                             pid=lambda h:self.p if h in self.cls else -1,
                             caption=lambda h,cls=False:(self.cls if cls else self.names)[h],
                             actions=lambda w:list(self.rows), visible=lambda h:h in self.visible,
                             top=lambda:list(self.visible), children=lambda h:[99],
                             post=self.post,wait=self.wait)
        ctx.start()
        self.addCleanup(ctx.stop)

    def open(self):
        self.foreground=self.h
        self.visible=[self.w,self.h]

    def post(self,w,msg,ident):
        self.posts.append((w,msg,ident))
        self.action()

    def wait(self,f,message,seconds):
        result=f()
        if not result:
            raise TimeoutError(message)
        return result

    def controls(self,h,hidden):
        self.assertEqual(h,self.h)
        self.assertFalse(hidden)
        yield from self.items

    def run_op(self,**args):
        return op.open_dialog(self.w,dict(self.args,**args),self.controls)

    def test_catalog_and_preview(self):
        rows = op.catalog(self.w)
        self.assertEqual(len(rows),19)
        self.assertEqual(sum(r['can_open'] for r in rows),12)
        self.assertEqual(sum(r['evidence']=='notice_only' for r in rows),6)
        self.assertEqual(rows[-1]['evidence'],'unverified')
        self.assertFalse(self.run_op()['posted'])
        self.assertEqual(self.posts,[])

    def test_all_allowlisted_dialogs(self):
        self.assertEqual(len(op.SETUP),12)
        for i,(path,(cls,buttons)) in enumerate(op.SETUP.items()):
            with self.subTest(path=path):
                self.visible=[self.w]
                self.foreground=self.w
                self.cls[self.h]=cls
                self.items=[dict(control=k,cls=btn.split(' ',1)[0],label=btn.split(' ',1)[1],
                                 visible=True,enabled=True) for k,btn in enumerate(buttons,1)]
                r=self.run_op(path=path,execute=True)
                self.assertEqual(r['dialog']['cls'],cls)
                self.assertEqual(r['dialog']['controls'],self.items)
                self.assertEqual(r['dialog']['missing_reference_buttons'],[])
                self.assertFalse(r['confirmed'])
                self.assertEqual(self.posts,[(self.w,273,i+700)])
                self.posts.clear()

    def test_strict_identity_and_evidence(self):
        for change in [dict(pid=404),dict(window=22),dict(title='other'),dict(path='File/Save'),
                       dict(path='Analysis/ERC...'),dict(path=self.args['path'].lower()),
                       *[dict(path=p) for p in op.NOTICES]]:
            with self.assertRaises(RuntimeError):
                self.run_op(execute=True,**change)
        self.assertEqual(self.posts,[])

    def test_ambiguous_or_unavailable_route(self):
        current=self.rows[0]
        for entry in [('Edit/Other',current[1],'',True,True),
                      (current[0],901,'',True,True)]:
            self.rows.append(entry)
            with self.assertRaises(RuntimeError):
                self.run_op(execute=True)
            self.rows.pop()
        for enabled,supported in [(False,True),(True,False)]:
            self.rows[0]=(*current[:3],enabled,supported)
            with self.assertRaises(RuntimeError):
                self.run_op(execute=True)
        self.assertEqual(self.posts,[])

    def test_focus_or_previous_modal(self):
        self.windows.IsWindowEnabled=lambda h:True
        self.foreground=900
        self.assertFalse(self.run_op()['target']['can_open'])
        with self.assertRaises(RuntimeError):
            self.run_op(execute=True)
        self.foreground=self.w
        self.visible.append(self.h)
        with self.assertRaises(RuntimeError):
            self.run_op(execute=True)
        self.assertEqual(self.posts,[])

    def test_unexpected_modals_are_left_open(self):
        for cls in ['#32770','TMessageForm','TTranAnalDlg']:
            self.foreground=self.w
            self.visible=[self.w]
            self.cls[self.h]=cls
            with self.assertRaises(RuntimeError):
                self.run_op(execute=True)
            self.assertEqual(self.posts,[(self.w,273,700)])
            self.posts.clear()

    def test_missing_cancel_and_timeout(self):
        self.items=[]
        with self.assertRaises(TimeoutError):
            self.run_op(execute=True)
        self.assertEqual(self.posts,[(self.w,273,700)])
        self.foreground=self.w
        self.visible=[self.w]
        self.action=lambda:None
        with self.assertRaises(TimeoutError):
            self.run_op(execute=True)
        self.assertEqual(len(self.posts),2)

    def test_foreign_or_changed_dialog(self):
        self.action=lambda:setattr(self,'foreground',777)
        with self.assertRaises(RuntimeError):
            self.run_op(execute=True)
        self.foreground=self.w
        self.action=self.open
        def changed(h,hidden):
            self.names[h]='Different'
            yield self.cancel
        with self.assertRaises(RuntimeError):
            op.open_dialog(self.w,dict(self.args,execute=True),changed)
        self.assertEqual(len(self.posts),2)


if __name__ == '__main__':
    main()
