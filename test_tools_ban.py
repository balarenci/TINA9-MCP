"""Offline checks of the narrow Backannotate file-type probe."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import tools_ban as op


class BanTest(unittest.TestCase):
    def setUp(self):
        self.cls = {11: 'TSchematicEditor', 12: 'TApplication', 22: '#32770',
                    30: 'ComboBox', 31: 'ComboBox', 32: 'ComboBoxEx32', 33: 'ComboBox',
                    34: 'Edit', 35: 'SysListView32', 41: 'TApBitBtn', 42: 'TApBitBtn'}
        self.ids = {30: 1136, 31: 1137, 32: 1148, 33: 0, 34: 1148, 41: 53, 42: 75}
        self.parents = {33: 32, 34: 33}
        self.labels = {41: '打开(&O)', 42: '取消(&C)'}
        self.style = {30: 3}
        self.foreground = 22
        self.owners = {22: 11, 11: 12}
        self.foreign = set()
        self.disabled = {11}
        self.filter = 'Private label (*.BaN)'
        self.index = 2
        self.count = 3
        self.drop = 0
        self.calls = []
        self.after = lambda: None
        u = SimpleNamespace(
            GetForegroundWindow=lambda: self.foreground,
            IsWindowEnabled=lambda h: h not in self.disabled,
            IsIconic=lambda h: False,
            GetWindow=lambda h, code: self.owners.get(h, 0) if code == 4 else None,
            GetParent=lambda k: self.parents.get(k, 22),
            IsChild=lambda h, k: h == 22 and k in self.cls and k >= 30,
            GetDlgCtrlID=lambda k: self.ids.get(k, 0),
            GetWindowLongW=lambda k, index: self.style.get(k, 0))
        for mock in (patch.multiple(op.ui, create=True, u=u, editor=11, process=100,
                                    caption=self.caption, visible=lambda k: k in self.cls,
                                    pid=lambda k: 101 if k in self.foreign else 100,
                                    children=lambda h: [k for k in self.cls if k >= 30]),
                     patch.object(op.dialog, 'u', u),
                     patch.object(op.dialog.parts, 'send', self.send)):
            mock.start()
            self.addCleanup(mock.stop)

    def caption(self, k, cls=False):
        if cls:
            return self.cls[k]
        self.assertIn(k, self.labels, 'May read only button captions')
        return self.labels[k]

    def send(self, k, msg, index=None, buf=None):
        self.assertEqual(k, 30, 'Only the type control can be queried')
        self.assertIn(msg, (0x157, 0x146, 0x147, 0x149, 0x148))
        self.calls.append(msg)
        if msg == 0x157:
            return self.drop
        if msg == 0x146:
            return self.count
        if msg == 0x147:
            return self.index
        self.assertEqual(index, self.index, 'No enumeration of other options')
        label = self.filter
        if msg == 0x148:
            buf.value = label
            self.after()
        return len(label)

    def inspect(self):
        result = op.inspect_ban(22, 11)
        self.assertNotIn('Private', str(result))
        return result

    def test_localized_nonstandard_buttons_current_choice_only(self):
        self.assertEqual(self.inspect(), dict(matched=True, reason='ban_filter',
                                              filter='*.BAN', control_id=1136, index=2))
        self.assertEqual(self.calls.count(0x148), 2)

    def test_native_split_button_and_common_owner(self):
        self.owners[22] = 12
        self.cls[41] = self.cls[42] = 'Button'
        self.style[41] = 12
        self.labels.update({41: '&Open', 42: 'Cancel'})
        self.filter = ' *.ban '
        self.assertTrue(self.inspect()['matched'])

    def test_type_wrapper_but_no_filename_wrapper(self):
        self.cls[36] = 'ComboBoxEx32'
        self.parents[30] = 36
        self.ids.update({36: 1136, 30: 1})
        self.assertTrue(self.inspect()['matched'])
        self.calls.clear()
        self.ids.update({36: 1148, 30: 1136})
        self.assertEqual(self.inspect()['reason'], 'file_type_not_unique')
        self.assertFalse(self.calls)

    def test_other_suffix_only(self):
        for ext in ('x', 'txt', 'banx', 'aBcDeF'):
            with self.subTest(ext=ext):
                self.filter = 'Private label (*.' + ext + ')'
                self.assertEqual(self.inspect(), dict(matched=False, reason='other_filter',
                                                      filter='*.' + ext.upper(), control_id=1136, index=2))

    def test_ambiguous_and_non_ascii_labels_redacted(self):
        for text in ('*.*', 'All Files (*.*)', 'Private (*.BAN;*.TXT)', 'foo*.BAN',
                     '*.ban7', '*.abcdefg', '*.bañ', '*.bＡn', 'Private.BAN', '*.ban (*.txt)',
                     'Private (*.BAN) text', 'C:\\Private\\ (*.ban)', 'Private/ (*.BAN)',
                     '*.ban|*.TXT', '*.ban\n*.txt', 'Private (*.b?n)', 'BAN'):
            with self.subTest(text=text):
                self.filter = text
                self.assertEqual(self.inspect(), {'matched': False, 'reason': 'unrecognized_filter'})

    def test_wrong_modal_context_does_not_read_selection(self):
        for target, key, value in ((self.owners, 22, 999), (self.cls, 22, 'TDialog'),
                                   (self.cls, 11, 'Other'), (self.owners, 22, 0)):
            with patch.dict(target, {key: value}):
                self.assertEqual(self.inspect()['reason'], 'unexpected_modal')
        self.foreign.add(22)
        self.assertFalse(self.inspect()['matched'])
        self.foreign.clear()
        self.disabled.clear()
        self.assertFalse(self.inspect()['matched'])
        self.disabled.add(11)
        self.foreground = 99
        self.assertFalse(self.inspect()['matched'])
        self.assertFalse(self.calls)

    def test_wrong_buttons_or_ambiguous_filter(self):
        for target, key, value in ((self.labels, 41, 'Save'), (self.labels, 42, 'OK'),
                                   (self.ids, 31, 1136), (self.ids, 30, 1148)):
            with patch.dict(target, {key: value}):
                self.assertFalse(self.inspect()['matched'])
        self.disabled.add(42)
        self.assertFalse(self.inspect()['matched'])
        self.disabled.remove(42)
        self.cls[43] = 'TButton'
        self.labels[43] = 'Cancel'
        self.assertFalse(self.inspect()['matched'])
        self.assertFalse(self.calls)

    def test_editable_non_string_and_foreign_controls(self):
        for style in (1, 2, 0x13):
            self.style[30] = style
            self.assertFalse(self.inspect()['matched'])
        self.style[30] = 3
        self.foreign.add(30)
        self.assertFalse(self.inspect()['matched'])
        self.assertFalse(self.calls)

    def test_open_combo_and_no_selection(self):
        self.drop = 1
        self.assertFalse(self.inspect()['matched'])
        self.drop = 0
        self.index = -1
        self.assertEqual(self.inspect()['reason'], 'no_file_type_selected')
        self.assertNotIn(0x148, self.calls)

    def test_dialog_or_choice_changes(self):
        for attr, value in [('foreground', 99), ('filter', '*.txt'), ('index', 1), ('count', 4)]:
            with self.subTest(attr=attr), patch.object(self, attr, getattr(self, attr)):
                self.after = lambda: setattr(self, attr, value)
                self.assertFalse(self.inspect()['matched'])

    def test_read_error_redacted(self):
        with patch.object(op.dialog.parts, 'send', side_effect=OSError('Private label')):
            self.assertEqual(self.inspect(), dict(matched=False, reason='control_read_failed'))


if __name__ == '__main__':
    unittest.main()
