"""Exercise a simulated existing schematic. No mouse or TINA access."""
import unittest
from unittest.mock import patch
import property_ops as props


class SelectedProperties(unittest.TestCase):
    def setUp(self):
        self.target = dict(title='R38 - Resistor', window=10, pid=1, icon='00-06', ref='R38')
        self.current = '1k'
        self.control = 12
        self.grid = (0, 0, 350, 180)
        self.rect = (240, 46, 340, 61)
        self.commands = []
        self.enabled = {1:False, 10:True}
        self.top = [1,10]
        self.focus = 10
        self.names = {1:'copy - Schematic Editor',10:self.target['title'],12:'',14:'&OK'}
        self.classes = {1:'TSchematicEditor',10:'TSchPropertyEditor',11:'TAttributeGrid',
                        12:'TpiMaskEdit',13:'TAttributeEditor',14:'TButton'}
        def install(target, **values):
            p = patch.multiple(target, create=True, **values)
            p.start()
            self.addCleanup(p.stop)
        def post(handle,msg,cmd=0):
            self.commands.append((handle,msg,cmd))
            if handle == 14:
                self.top = [1]
                self.focus = 1
                self.enabled[1] = True
            if handle == 1:
                self.top = [1,10]
                self.focus = 10
                self.enabled[1] = False
        def enter(h, k, old, new, row):
            self.assertEqual((h,k,old,row), (10,12,self.current,3))
            self.current = new
            return True
        def guard(w):
            if self.focus != w:
                raise RuntimeError('focus')
        install(props.ui, editor=1, visible=lambda w:w in self.top, top=lambda:list(self.top),
                caption=lambda k,cls=False:(self.classes if cls else self.names)[k],
                children=lambda w:[11,12,14], enabled=lambda k,w:True,
                actions=lambda w:[('Edit/Properties...',111,'',True,True)],
                post=post,wait=lambda predicate,*args:predicate())
        install(props, u=type('Fake', (), dict(GetForegroundWindow=lambda _s:self.focus,
                GetParent=lambda _s,k:13,IsWindowEnabled=lambda _s,k:self.enabled[k]))())
        install(props.lab, guard=guard, rect=lambda k:self.grid if k==11 else self.rect,
                read_edit=lambda k:self.current)
        install(props.params, enter=enter, locate=lambda h,r:(12,self.current))

    def run_tool(self, verb, **extras):
        a = {**self.target, **extras}
        return props.run('tina_property_'+verb, a['window'], a)

    def test_read(self):
        self.assertEqual(self.run_tool('read')['value'], '1k')
        self.assertEqual(self.commands, [])
        self.assertEqual(self.run_tool('focus',execute=True)['control'], 12)
        self.assertEqual(self.commands, [])

    def test_wrong_selection_row_or_model(self):
        for change in (dict(ref='R1'), dict(icon='00-08'), dict(title='R9 - Resistor'),
                       dict(icon='00-00'), dict(icon='99-99')):
            with self.assertRaises(RuntimeError):
                self.run_tool('read', **change)
        self.rect = (240, 31, 340, 46)
        with self.assertRaises(RuntimeError):
            self.run_tool('read')
        self.assertEqual(self.commands, [])

    def test_stale_change_and_bad_inputs(self):
        args = dict(field='Resistance [Ohm]',control=12,before='1k',value='2.2k',execute=True)
        for change in (dict(before='2k'), dict(control=99), dict(field='Capacitance [F]'),
                       dict(value='1k'), dict(value='1000'), dict(value='1k\n'),
                       dict(value='INFINITY'), dict(value='1E10000'), dict(value='1k 2k')):
            with self.assertRaises(RuntimeError):
                self.run_tool('stage',**{**args,**change})
        self.focus = 20
        with self.assertRaises(RuntimeError):
            self.run_tool('stage',**args)
        self.assertEqual(self.current, '1k')
        self.assertEqual(self.commands, [])

    def test_stage_and_apply_are_distinct(self):
        args = dict(field='Resistance [Ohm]',control=12,before='1k',value='2.2k')
        self.assertEqual(self.run_tool('stage',**args)['preview'], 'stage')
        self.assertEqual(self.current, '1k')
        self.assertFalse(self.run_tool('stage',execute=True,**args)['confirmed'])
        self.assertEqual(self.current, '2.2k')
        self.assertEqual(self.commands, [])
        args.pop('value')
        with self.assertRaises(RuntimeError):
            self.run_tool('apply',execute=True,**args)
        args['before']='2.2k'
        self.assertIn('preview',self.run_tool('apply',**args))
        self.assertEqual(self.commands, [])
        report = self.run_tool('apply',execute=True,**args)
        self.assertFalse(report['verified'])
        self.assertFalse(report['saved'])
        self.assertTrue(report['dialog_closed'])
        self.assertEqual(self.commands, [(14,245,0)])

    def test_open_only_selected(self):
        self.focus, self.top, self.enabled[1] = 1, [1], True
        args = dict(title=self.names[1],window=1)
        self.assertFalse(self.run_tool('open',**args)['selection_verified'])
        self.assertFalse(self.commands)
        self.assertTrue(self.run_tool('open',execute=True,**args)['selection_verified'])
        self.assertEqual(self.commands, [(1,273,111)])

    def test_incorrect_selection_never_confirms(self):
        self.focus, self.top, self.enabled[1] = 1, [1], True
        with self.assertRaises(RuntimeError):
            self.run_tool('open',window=1,title=self.names[1],ref='R3',execute=True)
        self.assertEqual(self.commands, [(1,273,111)])


if __name__ == '__main__':
    unittest.main()
