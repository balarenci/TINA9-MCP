"""No desktop, process, user files, clipboard, screenshots or edit-text reads."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import tools_submenu as sub


def item(path, ident=81, active=True, allowed=True):
    return path, ident, '', active, allowed


class MenuTest(unittest.TestCase):
    def setUp(self):
        self.cls = {1: 'TSchematicEditor', 2: 'TI_Class', 3: 'TMemo', 4: '#32770', 5: 'Edit'}
        self.names = {2: 'Interpreter', 4: 'Find'}
        self.kids = {2: [3], 4: [5]}
        self.tops = [1, 2]
        self.window = 2
        self.owner = 2
        self.pid = 77
        self.disabled = set()
        self.menu = [item('Edit/Select All'), item('Edit/Find...', 82)]
        self.flags = {}
        self.style = 0
        self.posts = []
        self.selection = 0
        self.length = 20
        self.modified = 0
        self.ids = {5: 1152, 6: 1, 7: 2, 8: 1136}
        self.parents = {k: 4 for k in self.ids}
        self.parents[3] = 2
        self.change = lambda: None
        self.guard = Mock(return_value=None)
        def caption(h, cls=False):
            if cls:
                return self.cls[h]
            self.assertIn(h, (2, 4, 6, 7), 'Tried to read text outside a title or fixed button')
            return self.names[h]
        def post(h, msg, ident):
            self.posts.append((h, msg, ident))
            self.change()
        def send(h, msg):
            self.assertEqual(h, 3)
            self.assertIn(msg, (14, 176, 184))
            if msg == 184:
                return self.modified
            return self.length if msg == 14 else self.selection
        native = SimpleNamespace(
            GetMenu=lambda h: 31, GetMenuState=lambda menu, i, n: self.flags.get(i, 0),
            IsChild=lambda h, k: k in self.kids[h], IsWindowEnabled=lambda h: h not in self.disabled,
            GetForegroundWindow=lambda: self.window, GetWindow=lambda h, n: self.owner,
            GetWindowLongW=lambda h, n: self.style, IsIconic=lambda h: False,
            GetDlgCtrlID=lambda h: self.ids.get(h, -1), GetParent=lambda h: self.parents.get(h, 0))
        overrides = patch.multiple(sub.ui, create=True, process=77, editor=1, u=native,
                                   top=lambda: list(self.tops), pid=lambda h: self.pid,
                                   children=lambda h: self.kids[h], visible=lambda h: True,
                                   caption=caption, actions=lambda h: list(self.menu), post=post)
        for p in (overrides, patch.object(sub.parts, 'send', send),
                  patch.object(sub, 'time', SimpleNamespace(sleep=lambda interval: None))):
            p.start()
            self.addCleanup(p.stop)

    def invoke(self, path='Edit/Select All', key='interpreter'):
        return sub.invoke(key, 2, path, self.guard)

    def check_blocked(self, path='Edit/Select All', key='interpreter'):
        with self.assertRaises(RuntimeError):
            self.invoke(path, key)
        self.assertFalse(self.posts)

    def open_find(self):
        self.window = 4
        self.tops.append(4)
        self.kids[4] = [5, 6, 7]
        self.cls.update({6: 'Button', 7: 'Button'})
        self.names.update({6: 'Find Next', 7: 'Cancel'})

    def chooser(self, save=False):
        self.disabled.add(2)
        self.open_find()
        self.kids[4] = [5, 6, 7, 8]
        self.cls.update({6: 'Button', 7: 'Button', 8: 'ComboBox'})
        self.names.update({4: 'Save As' if save else 'Open', 6: '&Save' if save else '&Open', 7: 'Cancel'})

    def test_each_automatic_route_lists_and_posts_exactly_once(self):
        self.assertFalse(sub.auto_paths('unknown'))
        self.assertEqual(len(sub._CLASSES), 6)
        self.kids[2] = []
        for key, cls in sub._CLASSES.items():
            self.cls[2] = cls
            self.kids[2] = [3] if key in ('interpreter','netlist_editor') else []
            paths = sub.auto_paths(key)
            self.assertTrue(paths)
            self.menu = [item(path, 110 + i) for i, path in enumerate(paths)]
            for i, row in enumerate(sub.list_actions(key, 2)):
                self.assertEqual(row, dict(path=paths[i], id=110 + i, enabled=True,
                                           actionable=True, reason=''))
                self.posts.clear()
                result = self.invoke(paths[i], key)
                self.assertEqual(self.posts, [(2, 273, 110 + i)])
                self.assertTrue(result['posted'])
                self.assertFalse(result['verified'])

    def test_no_clipboard_files_scripts_settings_or_arbitrary_leafs(self):
        blocked = ['File/Open Flowchart', 'File/Save', 'File/Print...', 'File/Export/Bitmap ...',
                   'Run/Run', 'Run/Run F9', 'Edit/Copy', 'Edit/Paste', 'Edit/Undo',
                   'Edit/Delete', 'Analysis/Compile', 'Analysis/Transient...', 'Settings/Drawing Preferences',
                   'Edit/Search Again', 'Edit/Find', 'edit/find...', 'Tools/Options', 'Settings']
        self.menu = [item(path, 100 + i) for i, path in enumerate(blocked)]
        for path, row in zip(blocked, sub.list_actions('interpreter', 2)):
            self.assertTrue(row['reason'])
            self.assertFalse(row['actionable'])
            self.check_blocked(path)

    def test_hidden_recent_private_and_dynamic_paths(self):
        self.menu = [item('File/Recent 1', 80, allowed=False), item('File/untitled customer'),
                     item('File/user.lib', 85), item('Authorization/secret', 88),
                     item('Edit/Find...', 92, allowed=False)]
        rows = sub.list_actions('interpreter', 2)
        self.assertTrue(all(r['path'] == '[hidden]' and r['id'] is None for r in rows))
        self.assertNotIn('user.lib', json.dumps(rows))
        self.check_blocked('Edit/Find...')

    def test_invalid_stale_and_nonunique_commands(self):
        for self.menu in ([item('Edit/Select All', 0)], [item('Edit/Select All', 65536)],
                          [item('Edit/Select All', active=False)],
                          [item('Edit/Select All'), item('Edit/Select All', 82)],
                          [item('Edit/Select All'), item('File/Recent 1', allowed=False)]):
            self.check_blocked()
        self.menu = [item('Edit/Select All')]
        for self.flags[81] in (1, 2, 8, -1, 0xffffffff):
            self.check_blocked()

    def test_revalidate_after_guard(self):
        self.guard.side_effect = [None, False]
        self.check_blocked()
        self.guard.side_effect = [None, None]
        def changed():
            if self.guard.call_count == 4:
                self.menu[0] = item('Edit/Select All', 222)
        self.guard.side_effect = changed
        self.check_blocked()
        self.assertEqual(self.guard.call_count, 4)

    def test_wrong_tool_sensitive_controls_or_foreground(self):
        self.check_blocked(key='netlist_editor')
        self.style = 0x20
        self.check_blocked()
        self.style = 0
        self.window = 99
        self.check_blocked()
        self.window = 2
        self.pid = 55
        self.check_blocked()

    def test_selection_transition_without_content(self):
        self.change = lambda: setattr(self, 'selection', self.length << 16)
        result = self.invoke()
        self.assertTrue(result['verified'])
        self.assertEqual(result['effect'], 'all_selected')
        self.assertEqual(self.invoke()['effect'], 'already_selected')
        self.length = 0
        self.assertFalse(self.invoke()['verified'])

    def test_owned_dialog_is_observed_not_submitted(self):
        self.change = self.open_find
        result = self.invoke('Edit/Find...')
        self.assertTrue(result['verified'])
        self.assertEqual(result['opened'], [4])
        self.assertEqual(self.posts, [(2, 273, 82)])

    def test_find_and_replace_cannot_substitute_each_other(self):
        self.open_find()
        self.assertEqual(sub.find_cancel(2, 4, 'Edit/Find...'), 7)
        self.assertIsNone(sub.file_cancel(2, 4))
        self.names[4] = 'Replace'
        self.assertIsNone(sub.find_cancel(2, 4))
        self.kids[4].append(8)
        self.cls[8] = 'Edit'
        self.ids[8] = 1153
        self.assertEqual(sub.find_cancel(2, 4), 7)
        self.assertIsNone(sub.find_cancel(2, 4, 'Edit/Find...'))
        self.ids[7] = 9
        self.assertIsNone(sub.find_cancel(2, 4))
        self.assertFalse(self.posts)

    def test_reject_mismatched_title_and_picker(self):
        self.chooser()
        self.names[4] = 'Save As'
        self.assertIsNone(sub.file_cancel(2, 4))
        self.names[4] = 'Open'
        self.assertIsNone(sub.file_cancel(2, 4, 'File/Import...'))
        self.assertEqual(sub.file_cancel(2, 4, 'File/Open...'), 7)

    def test_unrelated_window_is_not_success(self):
        self.change = self.open_find
        self.owner = 99
        result = self.invoke('Edit/Find...')
        self.assertFalse(result['verified'])
        self.assertEqual(result['effect'], 'unclassified_window')
        self.assertEqual(len(self.posts), 1)

    def test_unexpected_prompt_never_confirmed(self):
        self.names[4] = 'Save secret?'
        self.change = self.open_find
        result = self.invoke('Edit/Find...')
        self.assertFalse(result['verified'])
        self.assertNotIn('secret', json.dumps(result))
        self.assertEqual(self.posts, [(2, 273, 82)])

    def test_observation_problem_does_not_hide_prior_post(self):
        self.change = lambda: setattr(self, 'style', 0x20)
        result = self.invoke()
        self.assertTrue(result['posted'])
        self.assertFalse(result['verified'])
        self.assertEqual(result['effect'], 'observation_interrupted')
        self.assertEqual(self.posts, [(2, 273, 81)])

    def test_open_picker_exposes_only_exact_cancel_no_click(self):
        self.menu = [item('File/Open...')]
        self.change = self.chooser
        result = self.invoke('File/Open...')
        self.assertTrue(result['verified'])
        self.assertEqual(sub.file_cancel(2, 4), 7)
        self.assertIsNone(sub.file_cancel(2, 4, 'File/Save As...'))
        self.assertEqual(self.posts, [(2, 273, 81)])
        self.assertNotIn('Cancel', json.dumps(result))

    def test_export_requires_save_chooser(self):
        self.menu = [item('File/Export/As Text...')]
        self.cls[2] = 'TDFWindow'
        self.change = lambda: self.chooser(save=True)
        result = self.invoke('File/Export/As Text...', 'diagram_window')
        self.assertTrue(result['verified'])
        self.assertEqual(sub.file_cancel(2, 4, 'File/Export/As Text...'), 7)
        self.assertIsNone(sub.file_cancel(2, 4, 'File/Import...'))
        self.assertEqual(self.posts, [(2, 273, 81)])

    def test_netlist_custom_primary_in_embedded_form(self):
        self.cls[2] = 'TNetlistEditor'
        self.chooser()
        self.kids[4].append(9)
        self.cls.update({6:'TApBitBtn', 9:'TForm'})
        self.names.update({4:'Open File', 6:'打开(&O)', 7:'取消'})
        self.parents.update({6:9,9:4})
        sub.ui.u.GetWindowLongW=lambda h,n:11 if h==6 else 0
        self.assertEqual(sub.file_cancel(2,4,'File/Open...'),7)
        self.names.update({2:'<noname.cir> - Netlist Editor  ',4:'Save noname.cir As',6:'保存(&S)'})
        self.assertEqual(sub.file_cancel(2,4,'File/Save As...'),7)
        self.names[4]='Save private.cir As'
        self.assertIsNone(sub.file_cancel(2,4,'File/Save As...'))
        self.names.update({4:'Open File',6:'打开(&O)'})
        self.parents[9]=1
        self.assertIsNone(sub.file_cancel(2,4,'File/Open...'))
        self.assertFalse(self.posts)

    def test_redirected_find_and_replace_validate_owner_chain(self):
        self.open_find()
        self.tops.extend([9,11])
        self.cls.update({9:'TRedirectorWindow',10:'TBorderWindow',11:'TApplication'})
        self.kids[9]=[]
        self.names.update({4:'查找',7:'取消'})
        owners={4:9,9:2,10:11,1:11,2:11}
        sub.ui.u.GetWindow=lambda h,n:owners.get(h,0)
        sub.ui.visible=lambda h:h!=10
        original=sub.ui.caption
        sub.ui.caption=lambda h,cls=False:'' if h==9 and not cls else original(h,cls)
        self.assertEqual(sub.find_cancel(2,4,'Edit/Find...'),7)
        self.assertNotIn(9,sub._tops())
        self.names[4]='替换'
        self.kids[4].append(12)
        self.ids[12]=1153
        self.parents[12]=4
        self.cls.update({12:'Edit',2:'TNetlistEditor'})
        owners[9]=10
        self.assertEqual(sub.find_cancel(2,4,'Edit/Replace...'),7)
        self.cls[10]='TScreen_form1'
        self.assertEqual(sub.find_cancel(2,4,'Edit/Replace...'),7)
        self.cls[10]='TAddCurveDlg'
        self.kids[10]=[]
        self.assertEqual(sub.find_cancel(2,4,'Edit/Replace...'),7)
        self.kids[10]=[6]
        self.assertIsNone(sub.find_cancel(2,4))
        self.kids[10]=[]
        owners[10]=2
        self.assertIsNone(sub.find_cancel(2,4))
        owners[10]=11
        self.cls[10]='TUnrecognized'
        self.assertIsNone(sub.find_cancel(2,4))
        self.cls[10]='TScreen_form1'
        owners[10]=1
        self.assertIsNone(sub.find_cancel(2,4))
        owners[10]=11
        self.kids[9]=[6]
        self.assertIsNone(sub.find_cancel(2,4))
        self.assertFalse(self.posts)

    def test_picker_cancel_denies_wrong_ids_or_role(self):
        self.chooser()
        for k in self.ids:
            saved = self.ids[k]
            self.ids[k] = 999
            self.assertIsNone(sub.file_cancel(2, 4))
            self.ids[k] = saved
        self.owner = 200
        self.cls[200] = 'TUnrelatedWindow'
        self.assertIsNone(sub.file_cancel(2, 4))
        self.owner = 2
        self.disabled.add(7)
        self.assertIsNone(sub.file_cancel(2, 4))
        self.disabled.remove(7)
        self.names[7] = 'Close'
        self.assertIsNone(sub.file_cancel(2, 4))
        self.assertFalse(self.posts)

    def test_combobox_filename_and_filter_wrappers(self):
        self.chooser()
        self.kids[4] += [9, 10]
        self.cls.update({9: 'ComboBox', 10: 'ComboBoxEx32'})
        self.parents.update({5: 9, 9: 4, 8: 10, 10: 4})
        self.ids.update({5: 1001, 9: 1148, 8: 1, 10: 1136})
        self.assertEqual(sub.file_cancel(2, 4), 7)
        self.ids[9] = 100
        self.assertIsNone(sub.file_cancel(2, 4))

    def test_do_not_disturb_modified_document(self):
        self.menu = [item('File/Open...')]
        self.modified = 1
        self.check_blocked('File/Open...')
        self.modified = 0
        self.names[2] += ' *'
        self.check_blocked('File/Open...')

    def test_save_as_must_not_fall_back_to_open_or_confirmation(self):
        self.menu = [item('File/Save As...')]
        self.change = self.chooser
        self.assertFalse(self.invoke('File/Save As...')['verified'])
        self.assertEqual(self.posts, [(2, 273, 81)])

    def test_analysis_only_recognizes_exact_parameter_form(self):
        self.cls[2] = 'TNetlistEditor'
        self.menu = [item('Analysis/Options...')]
        def show():
            self.open_find()
            self.disabled.add(2)
            self.cls.update({4: 'TAnalysisOptionDlg', 6: 'TBitBtn', 7: 'TBitBtn'})
            self.kids[4] = [6, 7]
            self.names.update({4: 'Options', 6: 'OK', 7: 'Cancel'})
        self.change = show
        self.assertTrue(self.invoke('Analysis/Options...', 'netlist_editor')['verified'])
        self.assertFalse(sub._expected_dialog(2, 4, 'Analysis/Set Parameters...'))
        self.names[7] = 'Apply'
        self.assertFalse(sub._expected_dialog(2, 4, 'Analysis/Options...'))
        self.assertEqual(self.posts, [(2, 273, 81)])


if __name__ == '__main__':
    unittest.main()
