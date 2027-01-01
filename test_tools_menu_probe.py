"""Mock-only checks for the second-stage menu evidence reader."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import parts
import tools_menu_probe as probe
import tools_submenu as menus


def item(path, ident, active=True, allowed=True):
    return (path, ident, '', active, allowed)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.guard = Mock(return_value=None)
        self.flags = {20: 3, 21: 3, 22: 3, 23: 0, 24: 8}
        self.rows = [
            item('Edit/Cut', 20, False), item('Edit/Copy', 21, False),
            item('Edit/Delete', 22, False), item('Edit/Undo', 23), item('Analysis/Show Warnings', 24),
            item('File/Open...', 25), item('File/Recent 1', 26, allowed=False),
            item('File/private project.lib', 27), item('Edit/Select All', 28),
        ]
        self.selection = 55 + (55 << 16)
        self.undo = 0
        self.foreground = 2
        self.style = 0
        self.classname = 'TNetlistEditor'
        self.memo = [3]
        self.title = 'Confidential netlist'
        self.sends = []
        def caption(h, cls=False):
            if cls:
                return self.classname if h == 2 else 'TMemo'
            self.assertEqual(h, 2, 'A control text query is not permitted')
            return self.title
        def send(k, msg):
            self.assertEqual(k, 3)
            self.assertIn(msg, (0xb0, 0xc6))
            self.sends.append(msg)
            return self.selection if msg == 0xb0 else self.undo
        def unexpected(*a, **kw):
            self.fail('Probe attempted a UI action')
        native = SimpleNamespace(
            GetMenu=lambda h: 7, GetMenuState=lambda m, ident, flag: self.flags[ident],
            IsChild=lambda h,k: k in self.memo, GetWindowLongW=lambda k,n: self.style,
            IsWindowEnabled=lambda h: True, IsIconic=lambda h: False,
            GetForegroundWindow=lambda: self.foreground,
        )
        for patcher in (
            patch.object(parts, 'send', send),
            patch.multiple(menus.ui, create=True, u=native, process=101, editor=1,
                           pid=lambda h: 101, visible=lambda h: True, top=lambda: [1, 2],
                           children=lambda h: list(self.memo), caption=caption, post=unexpected,
                           actions=lambda h: list(self.rows)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def read(self):
        return probe.inspect_menu('netlist_editor', 2, self.guard)

    def test_historical_route_coverage(self):
        counts = dict(diagram_window=25, equation_editor=7, interpreter=13,
                      netlist_editor=33, flowchart_editor=8, design_tool=9)
        self.assertEqual({k: len(set(v)) for k,v in probe._PATHS.items()}, counts)
        self.assertEqual(sum(counts.values()), 95)
        for key, paths in probe._PATHS.items():
            self.assertFalse(set(paths) & menus._ALLOWED[key])
            for path in paths:
                self.assertIn(path, menus._REASONS)
                row = probe.classify(key, path, False)
                self.assertTrue(row['reason_zh'] and row['dependency_zh'])
                self.assertIn('禁用', row['readiness_zh'])
                self.assertFalse(row['operation_verified'] or row['read_verified'])

    def test_selection_and_undo_are_only_status_queries(self):
        status = self.read()
        self.assertEqual(len(status), 5)
        self.assertEqual(self.sends, [0xb0, 0xc6] * 2)
        self.assertTrue(all(row['read_verified'] and not row['operation_verified'] for row in status.values()))
        self.assertTrue(status['Analysis/Show Warnings']['checked'])
        self.assertFalse(status['Edit/Delete']['selection_present'])
        self.assertTrue(status['Edit/Copy']['editor_matches_enabled'])
        self.assertFalse(status['Edit/Undo']['undo_available'])
        self.assertFalse(status['Edit/Undo']['editor_matches_enabled'])
        for text in ('Recent', 'private', 'Confidential', 'Select All', 'Open...', '55'):
            self.assertNotIn(text, json.dumps(status, ensure_ascii=False))

    def test_nonempty_selection_and_unavailable_offsets(self):
        self.selection = 2 + (6 << 16)
        self.assertTrue(self.read()['Edit/Copy']['selection_present'])
        for self.selection in (-1, 0xffffffff, 12 + (5 << 16)):
            self.assertNotIn('selection_present', self.read()['Edit/Copy'])

    def test_no_editor_status_on_other_tool(self):
        self.classname = 'TfrmDesignTool'
        result = probe.inspect_menu('design_tool', 2, self.guard)
        self.assertNotIn('selection_present', result['Edit/Copy'])
        self.assertNotIn('Analysis/Show Warnings', result)
        self.assertFalse(self.sends)

    def test_sensitive_or_ambiguous_controls(self):
        self.memo = [3, 4]
        self.assertNotIn('selection_present', self.read()['Edit/Copy'])
        self.style = 32
        with self.assertRaises(RuntimeError):
            self.read()
        self.assertFalse(self.sends)

    def test_nonunique_private_denied_and_unreadable(self):
        self.rows += [item('File/Recent 2', 20, allowed=False), item('Edit/Copy', 29)]
        self.flags[22] = -1
        self.flags[23] = 3
        self.rows[4] = item('Analysis/Show Warnings', 24, allowed=False)
        self.assertEqual(self.read(), {})
        self.assertIsNone(probe.classify('netlist_editor', 'File/secret'))
        self.assertIsNone(probe.classify('netlist_editor', 'File/Open...'))
        self.assertEqual(probe.inspect_menu('unknown', 2, self.guard), {})

    def test_stability_filter(self):
        def change():
            if self.guard.call_count == 2:
                self.flags[24] = 0
                self.undo = 1
        self.guard.side_effect = change
        status = self.read()
        self.assertNotIn('Analysis/Show Warnings', status)
        self.assertNotIn('undo_available', status['Edit/Undo'])

    def test_window_changed_or_guard_refused(self):
        self.guard.side_effect = [False]
        with self.assertRaises(RuntimeError):
            self.read()
        self.assertFalse(self.sends)
        def change():
            if self.guard.call_count == 3:
                self.title = 'Changed'
        self.guard.side_effect = change
        with self.assertRaises(RuntimeError):
            self.read()
        self.foreground = 1
        with self.assertRaises(RuntimeError):
            self.read()


if __name__ == '__main__':
    unittest.main()
