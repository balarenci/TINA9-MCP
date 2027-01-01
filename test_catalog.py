"""No TINA instance or live Windows interaction is used by these tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import param_catalog as catalog
import param_choice
import winui


class CatalogTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.out = Path(directory.name)

        def mock(module, attr, *args):
            item = patch.object(module, attr, *args)
            self.addCleanup(item.stop)
            return item.start()

        self.L, self.u, self.ui, self.parts, self.picker = (
            mock(catalog, name) for name in ('L', 'u', 'ui', 'parts', 'picker'))
        for attr in ('ui', 'u', 'parts'):
            mock(param_choice, attr, getattr(catalog, attr))
        self.point = mock(catalog, '_point')
        self.point.return_value = 55, 140
        self.ui.clean.side_effect = winui.clean
        self.ui.require.side_effect = winui.require
        self.ui.process = self.ui.pid.return_value = 15
        self.ui.visible.return_value = True
        self.u.IsChild.return_value = self.u.IsWindowEnabled.return_value = True
        self.u.GetWindowLongW.return_value = 0
        self.u.GetWindow.return_value = 901
        self.controls = {
            1: ('TCatalogEditorDlg', 'Catalog Editor'), 2: ('TListBox', ''),
            3: ('TComboBox', ''), 4: ('TBitBtn', 'OK'), 5: ('TBitBtn', 'Cancel'),
            6: ('TBitBtn', '&Help'), 7: ('TAttributeGrid', '')}
        self.ui.children.side_effect = lambda d: [k for k in self.controls if k != 1]
        self.ui.caption.side_effect = lambda k, cls=False: self.controls[k][0 if cls else 1]
        self.L.rect.return_value = 10, 70, 127, 194
        self.L.click.side_effect = self.click
        self.picker.shot.side_effect = lambda d, p: p.touch()
        self.parts.send.side_effect = self.send
        self.options = ['1.25A', '1.6A', '10A', '160mA']
        self.index = self.model = 0

    def click(self, d, z, x, y):
        self.assertEqual((d, z, x, y), (1, 2, 55, 140))
        self.index = 1

    def send(self, k, msg, i=0, buf=None):
        if k == 3:
            self.assertIn(msg, (0x147, 0x157))
            return self.model if msg == 0x147 else 0
        self.assertEqual(k, 2)
        if msg == 0x18B:
            return len(self.options)
        if msg == 0x188:
            return self.index
        self.assertIn(msg, (0x189, 0x18A))
        if msg == 0x189:
            buf.value = self.options[i]
        return len(self.options[i])

    def run_one(self, target='1.6A'):
        result = catalog.select(1, '1.25A', target, self.out)
        self.assertEqual(len(result), 2)
        self.ui.post.assert_not_called()
        self.ui.button.assert_not_called()
        self.L.esc.assert_not_called()
        self.evidence = json.loads((self.out / 'catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(self.evidence['stage'], 'selected' if result[0] else 'failed')
        self.assertTrue(result[1])
        return result[0]

    def test_select_with_evidence(self):
        self.assertTrue(self.run_one())
        self.point.assert_called_once_with(2, 1)
        self.L.click.assert_called_once_with(1, 2, 55, 140)
        self.assertEqual(self.evidence['options'], self.options)
        self.assertEqual(self.evidence['before'], '1.25A')
        self.assertEqual(self.evidence['readback'], '1.6A')
        self.assertEqual(self.evidence['index_after'], 1)
        self.assertTrue((self.out / 'catalog.png').exists())
        self.assertTrue((self.out / 'catalog_selected.png').exists())

    def test_exact_distinct_unique_required(self):
        for target in ('1.25A', '', '1.6', '1.6a', ' 1.6A', '1.6A '):
            self.assertFalse(self.run_one(target))
        self.options.append('1.6A')
        self.assertFalse(self.run_one())
        self.assertEqual(self.evidence['options'], self.options)
        self.options[-1] = '1.25A'
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_selected_name_must_match(self):
        for self.index in (-1, 2, 200):
            self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_inactive_or_missing_controls(self):
        for disabled in (1, 2, 3, 4, 5):
            self.u.IsWindowEnabled.side_effect = lambda k: k != disabled
            self.assertFalse(self.run_one())
        self.u.IsWindowEnabled.side_effect = None
        self.controls[8] = ('TListBox', '')
        self.assertFalse(self.run_one())
        del self.controls[8], self.controls[4]
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_wrong_window_or_process(self):
        self.ui.pid.side_effect = lambda k: 55 if k == 2 else 15
        self.assertFalse(self.run_one())
        self.ui.pid.side_effect = None
        self.controls[1] = ('TMacroPicker', 'Catalog Editor')
        self.assertFalse(self.run_one())
        self.L.guard.side_effect = RuntimeError('Not foreground')
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_unsupported_list_styles(self):
        for style in (0x8, 0x10, 0x800, 0x2000, 0x4000):
            self.u.GetWindowLongW.return_value = style
            self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_state_change_during_scroll(self):
        def scroll(z, index):
            self.options[2] = 'different catalog'
            return 55, 140
        self.point.side_effect = scroll
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_no_selection_change(self):
        self.L.click.side_effect = None
        self.assertFalse(self.run_one())
        self.assertEqual(self.evidence['readback'], '1.25A')

    def test_model_changed_after_click(self):
        def change(*args):
            self.click(*args)
            self.model = 1
        self.L.click.side_effect = change
        self.assertFalse(self.run_one())

    def test_read_error(self):
        self.parts.send.side_effect = OSError('timeout')
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()


if __name__ == '__main__':
    unittest.main()
