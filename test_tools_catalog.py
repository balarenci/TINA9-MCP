"""Simulated Tools menu and window states. No application commands or UI input."""
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import tools_catalog as tc


class Catalog(TestCase):
    def setUp(self):
        self.rows = [(route['path'], 900+i, '', True, True)
                     for i, route in enumerate(tc.ROUTES.values())]
        self.flags = {}
        self.foreground = 11
        self.visible = self.enabled = True
        self.iconic = False
        self.pid = 1001
        self.cls = 'TSchematicEditor'
        self.menu = 31
        self.post = Mock(side_effect=AssertionError('Catalog must not post commands'))
        self.state = Mock(side_effect=lambda menu,mid,mode:self.flags.get(mid,0))
        self.u = SimpleNamespace(
            GetMenu=lambda w:self.menu, GetMenuState=self.state,
            GetForegroundWindow=lambda:self.foreground, IsWindowEnabled=lambda w:self.enabled,
            IsIconic=lambda w:self.iconic)
        setup = patch.multiple(tc.ui, create=True, editor=11, process=1001, u=self.u,
                               caption=lambda w,cls:self.cls, pid=lambda w:self.pid,
                               visible=lambda w:self.visible, actions=lambda w:list(self.rows),
                               post=self.post)
        setup.start()
        self.addCleanup(setup.stop)

    def tearDown(self):
        self.post.assert_not_called()

    def snapshot(self):
        return {r['name']: r for r in tc.catalog(11)}

    def test_routes_and_schema(self):
        rows = tc.catalog(11)
        self.assertEqual(len(rows),26)
        self.assertEqual(len(set(r['path'] for r in rows)),26)
        self.assertEqual(Counter(r['kind'] for r in rows),
                         dict(open=17,library=3,protection=2,toggle=2,document=2))
        for i,r in enumerate(rows):
            self.assertEqual(set(r),set('name path kind id enabled supported checked available '
                                        'foreground blocked_by description'.split()))
            self.assertRegex(r['name'],r'^tina_tools_[a-z_]+$')
            self.assertTrue(r['path'].startswith('Tools/') and r['description'])
            self.assertEqual(r['id'],900+i)
            self.assertTrue(r['enabled'] and r['supported'] and r['available'])
            self.assertIs(r['checked'],False)
            self.assertTrue(r['foreground'])
            self.assertEqual(r['blocked_by'],'')
            self.state.assert_any_call(31,900+i,0)

    def test_toggle_state_tracks_live_id_and_background(self):
        self.foreground = 99
        i = next(i for i,x in enumerate(self.rows) if x[0]=='Tools/Lock Schematic Editor')
        self.rows[i] = ('Tools/Lock Schematic Editor',2255,'',True,True)
        self.flags[2255] = 8
        data = self.snapshot()
        lock = data['tina_tools_lock_schematic_editor']
        self.assertTrue(lock['available'] and lock['checked'])
        self.assertFalse(lock['foreground'])
        self.assertFalse(data['tina_tools_dock_netlist_editor']['checked'])
        self.flags[2255]=0
        self.assertFalse(self.snapshot()[lock['name']]['checked'])

    def test_missing_duplicate_path_and_duplicate_command(self):
        self.rows.pop(0)
        self.rows.append(('Tools/Equation Editor',2012,'',True,True))
        self.rows.append(('File/Other',902,'',True,True))
        data = self.snapshot()
        self.assertEqual(len(data),26)
        for name,reason in [('diagram_window','missing'),('equation_editor','ambiguous_path'),
                            ('interpreter','ambiguous_id')]:
            r=data['tina_tools_'+name]
            self.assertFalse(r['available'])
            self.assertIsNone(r['checked'])
            self.assertEqual(r['blocked_by'],reason)
        self.assertEqual(self.state.call_count,23)

    def test_menu_and_parent_flags_are_both_checked(self):
        self.rows[0] = (self.rows[0][0],900,'',False,True)
        self.rows[1] = (self.rows[1][0],901,'',True,False)
        self.flags.update({902:8|3,903:-1,904:0xffffffff})
        rows=tc.catalog(11)
        self.assertEqual([r['blocked_by'] for r in rows[:5]],
                         ['disabled','unsupported','disabled','unknown_state','unknown_state'])
        self.assertFalse(any(r['available'] for r in rows[:5]))
        self.assertTrue(rows[2]['checked'])
        self.assertIsNone(rows[3]['checked'])

    def test_blocked_editor(self):
        for attr,bad in [('visible',False),('enabled',False),('iconic',True)]:
            with patch.object(self,attr,bad):
                self.assertTrue(all(not r['available'] and r['blocked_by']=='window_blocked'
                                    for r in tc.catalog(11)))

    def test_invalid_or_stale_target(self):
        with self.assertRaises(RuntimeError):
            tc.catalog(42)
        for attr,bad in [('pid',1002),('cls','TDFWindow')]:
            with patch.object(self,attr,bad),self.assertRaises(RuntimeError):
                tc.catalog(11)
        self.state.assert_not_called()
        self.u.GetMenu=Mock(side_effect=[31,32])
        with self.assertRaisesRegex(RuntimeError,'Menu changed'):
            tc.catalog(11)


if __name__ == '__main__':
    main()
