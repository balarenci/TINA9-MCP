"""Offline simulation of the two reversible first-page probes."""
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import Mock,patch
import json

import tools_wizard as op


class WizardTests(TestCase):
    def setUp(self):
        self.fg=20
        self.owner=10
        self.actors=set()
        self.writes=[]
        self.after=lambda k:None
        self.guard=Mock()
        u=SimpleNamespace(GetWindow=lambda h,code:self.owner if h==20 else 111,
                          IsWindowEnabled=lambda k:k!=10,IsChild=lambda h,k:h==20 and k in self.classes,
                          GetForegroundWindow=lambda:self.fg,IsIconic=lambda k:False,
                          GetParent=lambda k:self.parent.get(k,20),GetDlgCtrlID=lambda k:k)
        for ctx in [patch.multiple(op.ui,create=True,u=u,editor=10,process=56,
                                   pid=lambda k:57 if k in self.actors else 56,caption=self.caption,
                                   visible=lambda k:True,children=lambda h:list(self.classes),
                                   enabled=lambda k,h:self.enabled(k)),
                    patch.object(op.special,'_test_copy',return_value=True),
                    patch.object(op.fields,'describe',side_effect=self.describe),
                    patch.object(op.fields,'change',side_effect=self.change)]:
            ctx.start()
            self.addCleanup(ctx.stop)
        self.start('pcb_component_wizard')

    def start(self,key):
        self.key=key
        if key=='pcb_component_wizard':
            self.title='PCB Component Wizard'
            self.cls='TfrmPCBOnlyCompWizard'
            siblings=['TGroupBox','TEdit','TEdit','TComboBox','TComboBox','TListBox']
            self.parent_cls='TGroupBox'
            self.child_cls='TEdit'
            self.labels={31:'Select an existing group ...',32:'... or define a new group'}
            self.base=''
        else:
            self.title='PCB Design'
            self.cls='TPCBWizard'
            siblings=['TPanel','TCheckBox','TCheckBox','TComboBox','TRadioButton','TRadioButton',
                      'TFloatEdit','TFloatEdit']
            self.parent_cls='TPanel'
            self.child_cls='TCheckBox'
            self.labels={31:'&Start new project',32:'Modify existing project',33:'Show all projects',
                         44:'No template',45:'Use board template'}
            self.base=0
        self.parent={31:30,32:30,33:30}
        self.classes={30:self.parent_cls,31:'TRadioButton',32:'TRadioButton',33:self.child_cls,
                      34:'TBitBtn',35:'TBitBtn',36:'TBitBtn',**dict(enumerate(siblings,40))}
        self.values={31:1,32:0,33:self.base}
        self.writes=[]
        self.force_disabled=False

    def enabled(self,k):
        return k!=33 or (self.values[32]==1 and not self.force_disabled)

    def caption(self,k,cls=False):
        if k==20:return self.cls if cls else self.title
        if cls:return 'TSchematicEditor' if k==10 else self.classes[k]
        self.assertIn(k,self.labels,'Do not access project, list or edit contents')
        return self.labels[k]

    def describe(self,h,k):
        self.assertIn(k,[31,32,33],'No project, list or button reads')
        kind='radio' if k!=33 else 'text' if self.child_cls=='TEdit' else 'check'
        return dict(type=kind,state=self.values[k],editable=self.enabled(k))

    def change(self,h,k,old,new,guard):
        guard()
        self.assertIn(k,[31,32,33],'No OK, Help, Cancel or project selection')
        self.assertEqual(old,self.values[k])
        self.assertTrue(self.enabled(k))
        self.writes.append((k,new))
        self.values[k]=new
        if k in (31,32):
            self.assertEqual(new,1)
            self.values[63-k]=0
        self.after(k)
        guard()
        return self.describe(h,k)

    def action(self):
        return op.invoke(self.key,20,10,op.ROUTES[self.key]['name'],self.guard)

    def test_group_name_roundtrip(self):
        info=op.describe('tina_tools_pcb_component_wizard',20,10)['items'][0]
        self.assertTrue(info['actionable'] and info['enabled'])
        self.assertEqual(info['name'],'pcb_group_name_roundtrip')
        self.assertEqual(self.writes,[])
        result=self.action()
        self.assertTrue(result['verified'] and result['restored'] and not result['submitted'])
        self.assertEqual(self.writes,[(32,1),(33,'MCP10'),(33,''),(31,1)])
        self.assertEqual(self.values,{31:1,32:0,33:''})

    def test_modify_checkbox_and_restore_both_states(self):
        for state in (0,1):
            self.start('pcb_design')
            self.values[33]=state
            info=op.describe(self.key,20,10)['items'][0]
            self.assertEqual(info['name'],'pcb_show_all_roundtrip')
            result=self.action()
            self.assertEqual(self.writes,[(32,1),(33,1-state),(33,state),(31,1)])
            self.assertEqual(result['evidence']['enabled'],[False,True,False])
            self.assertFalse(result['submitted'])

    def test_no_new_or_rack_wizard_and_invalid_action(self):
        for key in ('component_bar_editor','new_macro_wizard'):
            self.assertEqual(op.describe(key,20,10),{'items':[]})
            with self.assertRaises(RuntimeError):op.invoke(key,20,10,'next',self.guard)
        with self.assertRaises(RuntimeError):op.invoke(self.key,20,10,'OK',self.guard)
        self.assertFalse(self.writes)

    def test_unknown_data_stays_private(self):
        self.values[33]='PrivateName'
        desc=op.describe(self.key,20,10)
        self.assertFalse(desc['items'][0]['actionable'])
        self.assertNotIn('Private',json.dumps(desc))
        with self.assertRaises(RuntimeError):self.action()
        self.assertFalse(self.writes)

    def test_no_other_document_or_dialog(self):
        op.special._test_copy.return_value=False
        with self.assertRaises(RuntimeError):self.action()
        op.special._test_copy.return_value=True
        self.owner=99
        with self.assertRaises(RuntimeError):self.action()
        self.owner=10
        self.title='Other wizard'
        with self.assertRaises(RuntimeError):self.action()
        self.assertFalse(self.writes)

    def test_no_stale_controls_or_wrong_project_option(self):
        self.start('pcb_design')
        self.labels[33]='Save all projects'
        with self.assertRaises(RuntimeError):self.action()
        self.start('pcb_component_wizard')
        self.parent[41]=30
        with self.assertRaises(RuntimeError):self.action()
        self.start('pcb_component_wizard')
        self.actors.add(33)
        with self.assertRaises(RuntimeError):self.action()
        self.assertFalse(self.writes)

    def test_disabled_dependency_returns_to_original_mode(self):
        self.force_disabled=True
        with self.assertRaises(RuntimeError):self.action()
        self.assertEqual(self.writes,[(32,1),(31,1)])

    def test_recover_known_change_after_error(self):
        def fail(k):
            if k==33 and self.values[k]=='MCP10':raise RuntimeError('late readback failure')
        self.after=fail
        with self.assertRaises(RuntimeError):self.action()
        self.assertEqual(self.values,{31:1,32:0,33:''})

    def test_lost_focus_and_operator_change(self):
        self.after=lambda k:setattr(self,'fg',99)
        with self.assertRaises(RuntimeError):self.action()
        self.assertEqual(self.writes,[(32,1)])
        self.fg=20
        self.start('pcb_component_wizard')
        def interfere(k):
            if k==33:self.values[k]='Operator'
        self.after=interfere
        with self.assertRaises(RuntimeError):self.action()
        self.assertEqual(self.values[33],'Operator')
        self.assertEqual(self.writes,[(32,1),(33,'MCP10')])

    def test_changed_ticket(self):
        self.guard.return_value=False
        with self.assertRaises(RuntimeError):self.action()
        self.assertFalse(self.writes)


if __name__=='__main__':main()
