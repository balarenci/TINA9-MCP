"""Fake MCP only. No application, controls, files outside the temporary fixture, or sockets."""
from pathlib import Path
import hashlib
import tempfile
from unittest import TestCase, main
from unittest.mock import patch
import desktop_tools as api


def window(h, cls, title):
    return dict(window=h, pid=81, cls=cls, title=title, visible=True, enabled=True)


class Desktop(TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()
        self.source = self.root/'resistor.TSC'
        self.source.write_bytes(b'R1 fixture')
        sha = patch.object(api, 'R1_SHA', hashlib.sha256(self.source.read_bytes()).hexdigest())
        sha.start()
        self.addCleanup(sha.stop)
        self.reset()

    def reset(self, key='interpreter'):
        self.key = key
        self.out = self.root/('InsideRun_20270101_123456_case%04d' % len(list(self.root.iterdir())))
        self.out.mkdir()
        self.copy = self.out/('InsideR_'+self.out.name[-8:]+'.TSC')
        self.editor = window(10, 'TSchematicEditor', 'Noname - Schematic Editor')
        self.form = window(11, api._PLANS[key][0], key)
        self.top = [self.editor, window(9,'TApplication','TINA')]
        self.posts, self.actions = [], []
        self.fail = None
        self.stopped = False
        self.ended = False
        self.rows = {}
        for i, name in enumerate(api._PLANS[key][1], 410):
            if name == 'Check':
                r = dict(name=name, kind='button', control=77, feature='control:77')
            else:
                r = dict(name=name, kind='menu', path=name, id=i, feature='menu:'+str(i))
            self.rows[r['feature']] = dict(r, auto=True, enabled=True, actionable=True)

    def check(self):
        if self.stopped:
            raise InterruptedError('STOP')

    def exercise(self, key=None):
        return api.execute(key or self.key, self.source, self.out, self.call, self.check, lambda *a:None)

    def call(self, method, **kw):
        post = kw.get('execute', False)
        if post:
            self.posts.append(method)
        if method == 'tina_sessions':
            return [self.editor.copy()]
        if method == 'tina_windows':
            return [r.copy() for r in self.top]
        if method == 'tina_open':
            self.assertEqual(kw['path'], self.copy.name)
            if not post:
                return dict(preview=method, target=self.editor.copy())
            self.editor['title'] = self.copy.stem+' - Schematic Editor'
            if self.fail == 'wrong_sheet':
                self.editor['title'] = 'User - Schematic Editor'
            return self.editor.copy()
        if method == 'tina_tools_'+self.key:
            if not post:
                return dict(preview=method, posted=False, target=dict(id=100, name=method, kind='open',
                            foreground=True, available=True))
            self.top.append(self.form)
            self.editor['enabled'] = False
            return dict(verified=True, posted=True, window_matched=True, ticket='one', close_action='cancel',
                        surface=self.form.copy(), id=100)
        if method == 'tina_inside_map':
            rows = list(self.rows.values())
            if self.fail == 'duplicate':
                rows.append(rows[0])
            return dict(tool=self.key, count=len(rows), features=rows)
        if method == 'tina_inside_action':
            name = self.rows[kw['feature']]['name']
            self.assertTrue(kw['probe'])
            if not post:
                if self.fail == 'sha': self.copy.write_bytes(b'unexpected data')
                if self.fail == 'stop': self.stopped = True
                if self.fail == 'surface': self.top.append(window(87,'TMessageForm','Confirm'))
                if self.fail == 'rename': self.form['title'] = 'Save'
                return dict(preview=True, posted=False)
            self.actions.append(name)
            if self.fail == 'lost':
                raise RuntimeError('request timed out')
            if name == 'Edit/Select All':
                return dict(posted=True, effect='all_selected', verified=True, restored=self.fail!='dirty')
            child = window(12, api._CHILD[name], name)
            self.top.append(child)
            if name == 'Edit/Find...':
                self.top.append(window(13,'TRedirectorWindow',''))
            return dict(verified=True, posted=True, child=dict(child,control=11),
                        effect='filter_check_opened' if name=='Check' else 'dialog_opened')
        if method == 'tina_inside_child':
            self.assertEqual((kw['control'],kw['window'],kw['ticket']), (11,12,'one'))
            if not post:
                return dict(cls=self.top[3]['cls'], can_cancel=self.fail!='unknown',
                            validation=self.fail=='validation', posted=False)
            del self.top[3:]
            return dict(verified=True,posted=True,effect='cancelled_child')
        if method == 'tina_tools_close':
            extra = kw['ticket']=='two'
            if not post:
                return dict(posted=False, action=api._DECLINE if extra else 'cancel', confirm_required=extra)
            if extra:
                self.assertEqual(kw['confirm'],api._DECLINE)
                self.assertEqual(self.key,'design_tool')
            elif self.key=='design_tool' or self.fail=='wrong_followup':
                self.form['enabled']=False
                self.top.append(window(14,'TDesignToolConfDlg','Confirm'))
                return dict(posted=True,action='cancel',closed=False,followup=dict(
                    action='inspect' if self.fail=='unknown_followup' else api._DECLINE,
                    cls='TDesignToolConfDlg',ticket='two',window=14))
            self.editor['enabled']=True
            del self.top[2:]
            self.ended=True
            return dict(posted=True,closed=True,verified=True,editor_restored=True)
        raise AssertionError(method)

    def test_five_fixed_routes(self):
        find = ['Edit/Find...', 'Edit/Replace...']
        for key, names in {'interpreter':['Edit/Select All']+find,
                           'netlist_editor':['Edit/Select All']+find,
                           'design_tool':find, 'filter_design':['Check'],
                           'flowchart_editor':['Tools/Options']}.items():
            with self.subTest(key=key):
                self.reset(key)
                r=self.exercise()
                self.assertEqual(r['actions'],names)
                self.assertEqual(self.actions,names)
                self.assertTrue(self.ended and r['verified'] and r['editor_restored'])
                self.assertEqual(r['editor'],api._identity(self.editor))
                self.assertEqual(self.copy.read_bytes(),self.source.read_bytes())
                self.assertEqual(self.posts.count('tina_tools_close'),2 if key=='design_tool' else 1)

    def test_early_guards(self):
        with self.assertRaises(RuntimeError): self.exercise('protect_circuit')
        self.copy.write_bytes(b'existing')
        with self.assertRaises(RuntimeError): self.exercise()
        self.assertEqual(self.copy.read_bytes(),b'existing')
        self.reset()
        self.source.write_bytes(b'wrong')
        with self.assertRaises(RuntimeError): self.exercise()
        self.assertFalse(self.posts)

    def test_no_action_if_guard_changes(self):
        for reason in ('wrong_sheet','sha','surface','rename','duplicate','stop'):
            with self.subTest(reason=reason):
                self.reset()
                self.fail=reason
                with self.assertRaises((RuntimeError,InterruptedError)): self.exercise()
                self.assertFalse(self.actions)
                self.assertNotIn('tina_tools_close',self.posts)

    def test_no_retry_after_unknown_effect(self):
        for reason in ('lost','dirty','validation','unknown'):
            self.reset('interpreter' if reason in ('lost','dirty') else 'filter_design')
            self.fail=reason
            with self.assertRaises(RuntimeError): self.exercise()
            self.assertEqual(self.posts.count('tina_inside_action'),1)
            self.assertNotIn('tina_inside_child',self.posts)
            self.assertNotIn('tina_tools_close',self.posts)

    def test_no_secondary_answer_on_unrecognized_prompt(self):
        for key,reason in [('design_tool','unknown_followup'),('interpreter','wrong_followup')]:
            self.reset(key)
            self.fail=reason
            with self.assertRaises(RuntimeError): self.exercise()
            self.assertEqual(self.posts.count('tina_tools_close'),1)


if __name__=='__main__':
    main()
