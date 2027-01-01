"""Offline special editor checks. No input or messages to actual windows."""
from pathlib import Path
from unittest.mock import patch
import tempfile, unittest
import param_lab as P, nested as N

class TestEditors(unittest.TestCase):
    def test_capacitance_only(self):
        template='C=22U ESR=10M ESL=0.09N IR=1000MEG'
        self.assertEqual(P.capacitor_string(template),'C=24U ESR=10M ESL=0.09N IR=1000MEG')
        for v in ('C=22U ESR=10M ESL=', 'C=22U', 'R=22U',template+' extra'):
            self.assertEqual(P.capacitor_string(v),'')
    def test_macro_scope(self):
        with patch.object(N,'open_child') as open_:
            for target in ['C=24U ESR=0','R=24U ESR=10M','C=22U ESR=10M']:
                self.assertFalse(N.macro_value(1,2,None,dict(before='C=22U ESR=10M',target=target)))
            self.assertFalse(open_.called)
    def test_editor_series(self):
        for icon,old,new,typ in [('01-15','100','110','relay'),('09-09','650n','660n','timing'),('11-03','1','1.1','complex')]:
            d=dict(icon_id=icon,field='Type')
            with patch.object(N,'open_child',return_value=5),patch.object(N,'real_box',return_value=(8,old)),patch.object(N,'relay_box',return_value=(8,old)),patch.object(N.L,'read_edit',return_value=new),patch.object(N,'finish') as finish,patch.object(N.picker,'shot'),patch.object(N.L,'guard'),patch.object(N.parts,'send'):
                self.assertEqual(old,N.complex_value(3,4,Path('x'),d,'before'))
                finish.assert_called_once_with(3,5,True)
                self.assertEqual((typ,old,new),(d['kind'],d['before'],d['target']))
    def test_editable_row_unknown(self):
        with patch.object(N,'open_child',return_value=5),patch.object(N,'real_box',return_value=None),patch.object(N,'finish') as finish,patch.object(N.picker,'shot'),patch.object(N.parts,'send') as send:
            self.assertEqual('',N.complex_value(3,4,Path('x'),dict(icon_id='11-03'),'before'))
            finish.assert_called_once_with(3,5)
            self.assertFalse(send.called)
    def test_profile_key_coverage(self):
        t=P.table('field_profiles.csv')
        self.assertEqual(set(t),set(P.table('params.csv')))
        for key in N.RELAY | N.IDS | {'09-09'}:
            self.assertTrue(t[key]['nested_field'])
        for key in ['00-18','04-21','10-03','13-04','13-29']:
            self.assertEqual('catalog',t[key]['kind'])
        for key in ('09-01','09-08','09-10'):
            self.assertEqual('RC Lin',t[key]['target'])
if __name__=='__main__':unittest.main()
