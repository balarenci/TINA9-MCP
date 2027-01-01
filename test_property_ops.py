"""No TINA instance required. Existing-sheet edits use a simulated modal grid."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import property_ops as op


class SelectedProperties(unittest.TestCase):
    def setUp(self):
        self.focus = 10
        self.visible = [1,10]
        self.names = {1:'copy - Schematic Editor',10:'R38 - Resistor',14:'&OK'}
        self.classes = {1:'TSchematicEditor',10:'TSchPropertyEditor',11:'TAttributeGrid',
                        12:'TpiMaskEdit',13:'TAttributeEditor',14:'TButton'}
        self.controls = [11,12,14]
        self.value = '1k'
        self.bounds = (240,46,340,61)
        self.commands, self.edits, self.locations = [], [], []
        self.menu = [('Edit/Properties...',111,'',True,True)]
        self.accept = True
        self.write_back = True
        self.modal = True

        def post(h,msg,cmd=0):
            self.commands.append((h,msg,cmd))
            if h == 1:
                self.visible, self.focus = [1,10],10
            elif h == 14 and self.accept:
                self.visible, self.focus = [1],1

        def enter(h,k,old,new,row):
            self.assertEqual((h,k,old,row),(10,12,self.value,3))
            self.edits.append(new)
            if self.write_back:
                self.value=new
            return True

        def locate(h,row):
            self.locations.append((h,row))
            self.bounds=(240,46,340,61)
            return 12,self.value

        def wait(predicate,message,seconds):
            result=predicate()
            if not result:
                raise TimeoutError(message)
            return result

        u=SimpleNamespace(GetForegroundWindow=lambda:self.focus, GetParent=lambda k:13,
                          IsWindowEnabled=lambda k:k!=1 or not self.modal or 10 not in self.visible,
                          IsIconic=lambda k:False,GetAsyncKeyState=lambda key:0)
        for mod,values in (
            (op.ui,dict(editor=1,u=u,visible=lambda w:w in self.visible,top=lambda:list(self.visible),
                        caption=lambda k,cls=False:(self.classes if cls else self.names)[k],
                        children=lambda h:list(self.controls),enabled=lambda k,h:True,
                        actions=lambda w:list(self.menu),post=post,wait=wait)),
            (op,dict(u=u)),(op.lab,dict(u=u,rect=lambda k:(0,0,350,180) if k==11 else self.bounds,
                                      read_edit=lambda k:self.value)),
            (op.params,dict(locate=locate,enter=enter))):
            ctx=patch.multiple(mod,create=True,**values)
            ctx.start()
            self.addCleanup(ctx.stop)

    def invoke(self,verb,**extras):
        w=1 if verb=='open' else 10
        a=dict(title=self.names[w],window=w,pid=77,icon='00-06',ref='R38')
        if verb in ('stage','apply'):
            a.update(field='Resistance [Ohm]',control=12,before=self.value)
        if verb=='stage':
            a['value']='2.2k'
        a.update(extras)
        return op.run('tina_property_'+verb,w,a)

    def test_read_requires_correct_row_but_never_moves_it(self):
        self.assertEqual(self.invoke('read')['value'],'1k')
        self.bounds=(240,31,340,46)
        with self.assertRaisesRegex(RuntimeError,'row'):
            self.invoke('read')
        self.assertIn('preview',self.invoke('focus'))
        self.assertEqual(self.locations,[])
        self.assertEqual(self.invoke('focus',execute=True)['control'],12)
        self.assertEqual(self.locations,[(10,3)])
        self.assertFalse(self.commands or self.edits)

    def test_stage_apply_and_reopen(self):
        self.assertEqual(self.invoke('stage')['preview'],'stage')
        self.assertEqual(self.value,'1k')
        stage=self.invoke('stage',execute=True)
        self.assertEqual((stage['value'],stage['previous']),('2.2k','1k'))
        self.assertTrue(stage['staged'])
        self.assertFalse(stage['confirmed'] or stage['saved'] or self.commands)
        with self.assertRaises(RuntimeError):
            self.invoke('apply',before='1k',execute=True)
        self.assertIn('preview',self.invoke('apply'))
        self.assertFalse(self.commands)
        report=self.invoke('apply',execute=True)
        self.assertTrue(report['dialog_closed'])
        self.assertFalse(report['verified'] or report['saved'])
        self.assertEqual(self.commands,[(14,245,0)])
        self.assertFalse(self.invoke('open')['selection_verified'])
        reread=self.invoke('open',probe=True,before='2200',execute=True)
        self.assertTrue(reread['matches_expected'] and reread['selection_verified'])
        self.assertFalse(reread['saved'])
        self.assertEqual(self.edits,['2.2k'])
        self.assertEqual(self.commands,[(14,245,0),(1,273,111)])

    def test_wrong_component_or_stale_field(self):
        for args in [dict(ref='R1'),dict(icon='00-08'),dict(title='R9 - Resistor'),
                     dict(icon='00-00'),dict(icon='99-99'),dict(before='9k'),
                     dict(control=99),dict(field='Capacitance [F]')]:
            with self.subTest(args=args),self.assertRaises(RuntimeError):
                self.invoke('stage',execute=True,**args)
        self.modal=False
        with self.assertRaises(RuntimeError):
            self.invoke('stage',execute=True)
        self.assertFalse(self.edits or self.commands)

    def test_bad_scalars_unchanged_or_incomplete_input(self):
        for value in ('1k','1000','1k\n','1E10000','NaN','1k 2k','1'*33):
            with self.subTest(value=value),self.assertRaises(RuntimeError):
                self.invoke('stage',execute=True,value=value)
        self.assertEqual(self.edits,[])
        self.write_back=False
        with self.assertRaisesRegex(RuntimeError,'mismatch'):
            self.invoke('stage',execute=True)
        self.assertFalse(self.commands)

    def test_focus_loss_and_read_race(self):
        self.focus=999
        for action in ('stage','apply','focus'):
            with self.assertRaisesRegex(RuntimeError,'foreground'):
                self.invoke(action,execute=True)
        self.focus=10
        with patch.object(op.lab,'read_edit',side_effect=['1k','9k']):
            with self.assertRaisesRegex(RuntimeError,'changed'):
                self.invoke('stage',execute=True)
        self.assertFalse(self.edits or self.commands or self.locations)

    def test_mismatched_selection_does_not_write(self):
        self.visible,self.focus=[1],1
        with self.assertRaises(RuntimeError):
            self.invoke('open',probe=True,ref='R7',execute=True)
        self.assertEqual(self.commands,[(1,273,111)])
        self.assertFalse(self.locations or self.edits)

    def test_no_ambiguous_properties_command(self):
        self.visible,self.focus=[1],1
        self.menu.append(('Other/Command',111,'',True,True))
        with self.assertRaises(RuntimeError):
            self.invoke('open',execute=True)
        self.assertFalse(self.commands)

    def test_validation_window_is_left_open(self):
        self.accept=False
        result=self.invoke('apply',execute=True)
        self.assertFalse(result['dialog_closed'] or result['verified'] or result['saved'])
        self.assertIn('warning',result)
        self.assertEqual(self.commands,[(14,245,0)])

    def test_failed_reopen_comparison(self):
        self.visible,self.focus=[1],1
        with self.assertRaises(RuntimeError):
            self.invoke('open',before='2k',execute=True)
        report=self.invoke('open',probe=True,before='2k',execute=True)
        self.assertFalse(report['matches_expected'])
        self.assertEqual(self.commands,[(1,273,111)])


if __name__=='__main__':
    unittest.main()
