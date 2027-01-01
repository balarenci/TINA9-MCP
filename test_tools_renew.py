"""Offline regression tests for exact-form renewal. No TINA9 process required."""
import unittest
from unittest.mock import patch

import parts
import test_tools_ops as fixtures
import tools_fields
import tools_inside
import tools_ops as ops


class Renew(unittest.TestCase):
    def setUp(self):
        f = self.f = fixtures.Commands()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.state = {0xD2: 0, 14: 0, 0xB8: 0}
        self.live = set()
        self.edited = '2'
        f.u.IsWindow = lambda h: h in self.live
        f.u.GetParent = lambda h: f.h
        f.u.IsChild = lambda p, k: p == f.h and k in f.kids[f.h]
        f.u.GetDlgCtrlID = lambda k: k
        self.old_visible = ops.ui.visible
        self.patch(ops.ui, 'visible', lambda h: self.old_visible(h) or h in f.kids[f.h])
        self.patch(ops, '_RENEWALS', {})
        self.patch(tools_inside, 'time', f.clock)
        self.patch(tools_inside, '_CHILD', {})
        self.patch(parts, 'send', self.read)

    def patch(self, module, name, value):
        ctx = patch.object(module, name, value)
        ctx.start()
        self.addCleanup(ctx.stop)

    def read(self, k, code, *args):
        self.assertEqual(k, 43)
        if code == 13:
            self.assertEqual(self.f.classes[k], 'TEdit', 'Attempt to read memo contents')
            args[1].value = self.edited
            return len(self.edited)
        self.assertIn(code, self.state, 'Expected a read-only scalar query')
        return self.state[code]

    def open(self, key='interpreter', title=None):
        f = self.f
        f.reset()
        cls, default = ops._RENEWABLE['tina_tools_' + key]
        f.classes[f.h], f.names[f.h] = cls, title or default
        if key in ('netlist_editor', 'interpreter'):
            f.kids[f.h] = [43]
            f.classes[43] = 'TMemo'
        else:
            f.kids[f.h] = [41, 43]
        return f.run_tool(key)

    def test_ttl_remains_and_renew_is_not_a_close(self):
        for key in ('interpreter', 'netlist_editor', 'logic_design', 'filter_design'):
            with self.subTest(key=key):
                r = self.open(key)
                self.assertTrue(r['renewable'])
                token = r['ticket']
                self.f.now += 46
                with self.assertRaises(RuntimeError):
                    self.f.close(r)
                old = ops._TICKETS[token]
                preview = ops.renew(self.f.w, token)
                self.assertFalse(preview['renewed'] or preview['posted'] or preview['expires_in'])
                self.assertEqual(ops._TICKETS[token], old)
                result = ops.renew(self.f.w, token, True)
                self.assertEqual((result['renewed'], result['posted'], result['expires_in'],
                                  result['renewals_left'], result['ticket']), (True, False, 45, 1, token))
                self.assertEqual(ops._TICKETS[token][1:], old[1:])
                self.assertEqual(len(self.f.posts), 1)
                self.assertTrue(self.f.close(r)['verified'])
                with self.assertRaises(RuntimeError):
                    ops.renew(self.f.w, token, True)

    def test_issue_time_and_count_survive_form_refresh(self):
        f = self.f
        token = self.open()['ticket']
        for _ in range(2):
            f.now += 46
            ops.renew(f.w, token, True)
            tools_inside.refresh(f.h, token, lambda: None)
        with self.assertRaises(RuntimeError):
            ops.renew(f.w, token, True)
        token = self.open()['ticket']
        f.now += 30
        tools_inside.refresh(f.h, token, lambda: None)
        f.now += 150
        with self.assertRaises(RuntimeError):
            ops.renew(f.w, token, True)
        self.assertEqual(len(f.posts), 1)

    def test_identity_focus_sensitivity_and_unknown_widgets(self):
        f = self.f
        for change in ('editor', 'title', 'class', 'owner', 'pid', 'focus', 'disabled', 'popup',
                       'field', 'sensitive', 'layout', 'forged', 'ticket_changed'):
            with self.subTest(change=change):
                token = self.open()['ticket']
                entry = ops._TICKETS[token]
                if change == 'title':
                    f.names[f.h] = 'Save as'
                elif change == 'class':
                    f.classes[f.h] = 'TMessageForm'
                elif change == 'editor':
                    f.names[f.w] = 'different'
                elif change == 'owner':
                    f.owner = 999
                elif change == 'focus':
                    f.fg = f.w
                elif change == 'disabled':
                    f.disabled.add(f.h)
                elif change == 'popup':
                    f.classes[91] = 'TMessageForm'
                    f.tops.append(91)
                elif change == 'field':
                    f.disabled.add(43)
                elif change == 'sensitive':
                    f.u.GetWindowLongW = lambda k, i: 0x20
                elif change == 'layout':
                    f.kids[f.h].append(42)
                elif change == 'forged':
                    token = 'different'
                elif change == 'ticket_changed':
                    ops._TICKETS[token] = (*entry[:-1], 'tina_tools_protect_circuit')
                with patch.object(ops.ui, 'process', 999 if change == 'pid' else f.pid):
                    with self.assertRaises(RuntimeError):
                        ops.renew(f.w, token, True)
                f.u.GetWindowLongW = lambda k, i: 0
                self.assertEqual(len(f.posts), 1)

    def test_changed_edit_or_dirty_memo(self):
        for code in self.state:
            token = self.open()['ticket']
            self.state[code] = 1
            with self.assertRaises(RuntimeError):
                ops.renew(self.f.w, token, True)
            self.assertFalse(self.open()['renewable'])
            self.state[code] = 0
        token = self.open('logic_design')['ticket']
        self.edited = '3'
        with self.assertRaises(RuntimeError):
            ops.renew(self.f.w, token, True)
        self.assertEqual(len(self.f.posts), 1)

    def test_extra_checks_at_commit_and_close(self):
        f = self.f
        r = self.open()
        token = r['ticket']
        old = ops._TICKETS[token]
        steps = {0: 0}
        def change(k, code):
            if code == 14:
                steps[0] += 1
                return int(steps[0] > 1)
            return self.read(k, code)
        with patch.object(parts, 'send', change), self.assertRaises(RuntimeError):
            ops.renew(f.w, token, True)
        self.assertEqual(ops._TICKETS[token], old)
        ops.renew(f.w, token, True)
        f.fg = f.w
        with self.assertRaises(RuntimeError):
            f.close(r)
        self.assertEqual(len(f.posts), 1)

    def test_child_must_have_been_destroyed(self):
        f = self.f
        token = self.open()['ticket']
        tools_inside._CHILD[token] = (f.h, 88, (), None)
        self.live.add(88)
        with self.assertRaises(RuntimeError):
            ops.renew(f.w, token, True)
        self.live.clear()
        ops.renew(f.w, token)
        self.assertIn(token, tools_inside._CHILD)
        ops.renew(f.w, token, True)
        self.assertNotIn(token, tools_inside._CHILD)
        self.assertEqual(len(f.posts), 1)

    def test_excluded_contexts_and_unreadable_fields(self):
        f = self.f
        for args in (dict(title='Interpreter - Save'), dict(title='Interpreter - password'),
                     dict(title='Interpreter-<report.ipr>')):
            r = self.open(**args)
            self.assertFalse(r['renewable'])
            with self.assertRaises(RuntimeError):
                ops.renew(f.w, r['ticket'], True)
        f.reset()
        f.classes[f.h], f.names[f.h] = 'TProtectCircDlg', 'Protect Circuit'
        r = f.run_tool('protect_circuit', confirm='Tools/Protect Circuit...')
        self.assertFalse(r['renewable'])
        with self.assertRaises(RuntimeError):
            ops.renew(f.w, r['ticket'], True)
        with patch.object(tools_fields, 'describe', side_effect=OSError('denied')):
            r = self.open('filter_design')
        self.assertFalse(r['renewable'])
        self.assertTrue(f.close(r)['verified'])


if __name__ == '__main__':
    unittest.main()
