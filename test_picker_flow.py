"""Offline picker regression tests. No TINA session or recorded files are required."""
from contextlib import ExitStack
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import batch
import picker


class PickerFlow(unittest.TestCase):
    # Minimal control fixtures from Lab_8if9159z, with no saved HWNDs.
    EDITOR, DIALOG, LIST, CANCEL, OK, HELP = range(10, 16)

    def simulate(self, macro=False, exact='', wrong_row=False):
        editor, h, box = self.EDITOR, self.DIALOG, self.LIST
        labels = {box: ('TListBox', ''), self.CANCEL: ('TBitBtn', 'Cancel')}
        if macro:
            labels.update({self.OK: ('TBitBtn', 'OK'), self.HELP: ('TBitBtn', '&Help')})
            options = ['BNC', 'CENT36', 'CENT50'] + ['test%d' % i for i in range(63)]
            icon, kind, title, initial = '01-21', 'TMacroPicker', 'Connectors', 0
        else:
            options = ['Nonlinear inductor with core catalog', 'Nonlinear inductor with catalog']
            icon, kind, title, initial = '00-10', 'TPartPicker', 'Nonlinear Inductors', -1
        record = {'icon_id': icon}
        state = dict(active=h, current=initial, top=0)
        events = []

        def caption(k, cls=False):
            name, label = (kind, title) if k == h else labels[k]
            return name if cls else label

        def guard(k):
            self.assertEqual(state['active'], k, 'access to a closed picker')

        def send(k, msg, index=0, data=0):
            guard(h)
            self.assertEqual(k, box)
            if msg == 0x18B: return len(options)
            if msg == 0x188: return state['current']
            if msg == 0x18A: return len(options[index])
            if msg == 0x189:
                events.append(('read', index))
                data.value = options[index]
                return len(data.value)
            if msg == 0x197:
                state['top'] = index
                return 0
            if msg == 0x198:
                rc = data._obj
                rc.left, rc.right = 0, 260
                rc.top = 13 * (index - state['top'])
                rc.bottom = rc.top + 13
                return 0
            self.fail('Unhandled list message %x' % msg)

        def click(dialog, k, x, y):
            guard(dialog)
            self.assertEqual(k, box)
            n = state['top'] + y // 13
            events.append(('click', n))
            state['current'] = initial if wrong_row else n
            if not macro:
                state['active'] = editor

        def post(k, msg, *args):
            guard(h)
            self.assertTrue(macro)
            self.assertEqual((k, msg), (self.OK, 245))
            events.append(('ok', state['current']))
            state['active'] = editor

        def close(w, p, handle, ok=False):
            guard(handle)
            self.assertFalse(ok)
            events.append(('cancel', None))
            state['active'] = editor

        user = Mock()
        user.IsWindowEnabled.return_value = True
        user.GetForegroundWindow.side_effect = lambda: state['active']
        user.IsWindowVisible.side_effect = lambda k: k != h or state['active'] == h
        with ExitStack() as stack:
            def replace(module, **overrides):
                stack.enter_context(patch.multiple(module, **overrides))
            replace(picker, u=user, inventory=lambda *a: list(labels), shot=lambda k, path: guard(k))
            replace(picker.ui, u=user, log=Mock(), caption=caption, children=lambda k: list(labels), post=post,
                    visible=lambda k: k == state['active'])
            replace(picker.L, u=user, guard=guard, current=lambda w, p: guard(w), click=click)
            replace(picker.parts, send=send)
            replace(batch, u=user, close=close)
            replace(picker.time, sleep=Mock())
            result = picker.choose(editor, Path('Probe_Lab_dummy.TSC'), h, Path('.'), record, exact)
        self.assertEqual(state['active'], editor)
        return result, record, events

    def test_single_click_reads_name_before_picker_disappears(self):
        ok, row, events = self.simulate()
        self.assertTrue(ok)
        self.assertEqual(row['selection'], 'click accepted')
        self.assertEqual(row['model'], 'Nonlinear inductor with core catalog')
        self.assertLess(events.index(('read', 0)), events.index(('click', 0)))
        self.assertEqual(events[-1], ('click', 0))

    def test_macro_requires_explicit_ok(self):
        ok, row, events = self.simulate(macro=True, exact='CENT36')
        self.assertTrue(ok)
        self.assertEqual(row['selection'], 'row confirmed')
        self.assertEqual(row['model'], 'CENT36')
        self.assertEqual((row['index'], row['count']), (1, 66))
        self.assertLess(events.index(('click', 1)), events.index(('ok', 1)))
        self.assertEqual(events[-1], ('ok', 1))

    def test_exact_name_missing_never_falls_back(self):
        for macro in (False, True):
            with self.subTest(macro=macro):
                ok, _, events = self.simulate(macro=macro, exact='CENT')
                self.assertFalse(ok)
                self.assertEqual([e for e in events if e[0] != 'read'], [('cancel', None)])

    def test_macro_rejects_wrong_row(self):
        ok, _, events = self.simulate(macro=True, exact='CENT36', wrong_row=True)
        self.assertFalse(ok)
        self.assertNotIn('ok', [k for k, _ in events])
        self.assertEqual(events[-1], ('cancel', None))


if __name__ == '__main__':
    unittest.main()
