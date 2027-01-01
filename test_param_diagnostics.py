"""Offline round-trip guard tests. All GUI interactions are simulated."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import tempfile
import unittest
import param_diagnostics as diag
import param_lab as lab
import nested
import param_report as report


class Diagnostics(unittest.TestCase):
    def setUp(self):
        self.fields=lab.table('field_profiles.csv')
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def macro(self):
        return dict(icon_id='06-00',model='EXAMPLE',expected_model='EXAMPLE',
                    dialog='U1 - EXAMPLE',selection='row confirmed',hint_verified=True,
                    picker='TMacroPicker Operational Amplifiers',request_mode='macro_first_term',
                    expected_shape='<Amplifier5>')

    def simulate(self,record,request,readings,expected_after=''):
        title=record['dialog']
        with ExitStack() as stack:
            for obj,key,val in [
                (lab,'dialog',8),(lab.B,'close',None),(lab.B,'finish_edit',True),
                (lab.picker,'shot',None),(lab,'read_at',expected_after)]:
                stack.enter_context(patch.object(obj,key,return_value=val))
            stack.enter_context(patch.object(lab.ui,'caption',
                side_effect=lambda h,cls=False:'TSchPropertyEditor' if cls else title))
            stack.enter_context(patch.object(lab,'locate',
                side_effect=lambda h,row: (11,readings[row]) if row in readings else None))
            text=stack.enter_context(patch.object(lab,'enter',return_value=True))
            macro=stack.enter_context(patch.object(nested,'macro_value',return_value=True))
            result=lab.edit(7,None,self.root,record,self.fields[record['icon_id']],request)
            return result,text,macro

    def test_unmapped_inventory(self):
        rows=[r for r in self.fields.values() if r['kind']=='unsupported']
        self.assertEqual(35,len(rows))
        self.assertEqual(28,sum(map(diag.shape_profile,rows)))
        with patch.object(lab.L,'create') as created:
            for profile in rows:
                args=dict(query=profile['icon_id'],value='Label=EX87')
                result=lab.run(0,[],self.root,args)
                self.assertEqual(result['diagnostics']['mode'],'label_only')
                self.assertFalse(result['diagnostics']['electrical_candidate'])
                if diag.shape_profile(profile):
                    args.update(model='EXAMPLE',value='R=2K')
                    result=lab.run(0,[],self.root,args)
                    self.assertEqual(result['model'],'EXAMPLE')
                    self.assertFalse(result['diagnostics']['live_verified'])
            created.assert_not_called()
            self.assertFalse(list(self.root.iterdir()))

    def test_bad_requests_stop_before_new_sheet(self):
        with patch.object(lab.L,'create') as created:
            for args in (
                dict(query='00-00',value='R=2K'),dict(query='00-00',value='Label=2'),
                dict(query='00-06',value='Label=R2'),dict(query='00-00',model='X',value='Label=R2'),
                dict(query='06-00',model='X'),dict(query='06-00',model='*',value='R=2K'),
                dict(query='06-00',model='X',value='R=2K C=1U'),
                dict(query='06-00 06-01',model='X',value='R=2K')):
                with self.assertRaises(RuntimeError):
                    lab.run(0,[],self.root,dict(args,execute=True))
            created.assert_not_called()

    def test_single_term_and_units(self):
        self.assertEqual(diag.replace_first('R=1K  TOL=5%','R=2K'),'R=2K  TOL=5%')
        self.assertEqual(diag.replace_first('C=22U ESR=10M','C=24U'),'C=24U ESR=10M')
        self.assertEqual(diag.replace_first('TOL=0','TOL=1'),'TOL=1')
        for value in ('R=2','R=2k','R=2M','C=2K','R=1.0K','R=+1K','R=2K C=3','R=2K\n'):
            self.assertFalse(diag.replace_first('R=1K',value))
        for old in ('','R=1K R=3K','R=1K ?','R=1K\nTOL=0','R=1K '+'x'*250):
            self.assertFalse(diag.replace_first(old,'R=2K'))

    def test_explicit_ground(self):
        r=dict(icon_id='00-00',dialog='GND1 - Ground')
        ok,text,macro=self.simulate(r,'Label=GND87',{0:'GND1'},'GND87')
        self.assertTrue(ok)
        self.assertEqual(r['kind'],'label')
        text.assert_called_once_with(8,11,'GND1','GND87',0)
        macro.assert_not_called()

    def test_macro(self):
        r=self.macro()
        ok,text,macro=self.simulate(r,'R=2K',{3:'<Amplifier5>',5:'R=1K TOL=5%'},'R=2K TOL=5%')
        self.assertTrue(ok)
        self.assertEqual((r['target'],r['row'],r['field']),('R=2K TOL=5%',5,'SubCkt-Parameters'))
        text.assert_not_called()
        macro.assert_called_once()

    def test_reject_instead_of_label_fallback(self):
        for values in ({3:'<Other>',5:'R=1K'},{3:'<Amplifier5>'},{3:'<Amplifier5>',5:''},
                       {3:'<Amplifier5>',5:'R=1M'}):
            r=self.macro()
            result,text,macro=self.simulate(r,'R=2K',dict(values))
            self.assertFalse(result)
            self.assertIn(r['status'],('unsupported','read_only'))
            text.assert_not_called()
            macro.assert_not_called()

    def test_model_and_picker_mismatch(self):
        for changes in (dict(model='MISS'),dict(dialog='X1 - MISS'),dict(hint_verified=False),
                        dict(selection='index only'),dict(picker='Other')):
            r=dict(self.macro(),**changes)
            ok,text,macro=self.simulate(r,'R=2K',{3:'<Amplifier5>',5:'R=1K'})
            self.assertFalse(ok)
            text.assert_not_called()
            macro.assert_not_called()

    def test_nested_guard(self):
        with patch.object(nested,'open_child') as child:
            for target in ('R=2M','R=2K C=1U','R=1.0K','R=2K\n'):
                self.assertFalse(nested.macro_value(1,2,None,dict(before='R=1K',target=target)))
            child.assert_not_called()

    def test_dialog_and_empty_are_different(self):
        r=dict(dialog='GND1 - Ground',row=0,kind='label',icon_id='00-00')
        with patch.object(lab,'dialog',return_value=0):
            self.assertEqual('',lab.read_at(1,None,self.root,r,'reopen'))
        self.assertEqual(diag.diagnosis(r),'reopen_dialog_missing')
        r.update(reopen_title=' - Ground',reopened='')
        self.assertEqual(diag.diagnosis(r),'ground_reopen_title_blank')

    def test_disk_model_evidence(self):
        r=dict(self.macro(),status='passed',kind='text',shape='<Amplifier5>',after_shape='<Amplifier5>',
               reopen_shape='<Amplifier5>',before='R=1K',target='R=2K',after='R=2K',reopened='R=2K',
               after_title='U1 - EXAMPLE',reopen_title='U1 - EXAMPLE',sha256=hashlib.sha256(b'test').hexdigest())
        case=self.root/'Case_06-00_dummy'
        case.mkdir()
        for stem in ('saved.TSC','reopened.TSC'):
            (case/stem).write_bytes(b'test')
        for extra in ({},dict(reopen_title='U1 - DIFFERENT'),dict(reopen_shape='different'),
                      dict(model='wrong'),dict(selection='unverified')):
            (case/'result.json').write_text(json.dumps(dict(r,**extra)),encoding='utf8')
            rows,_=report.collect(lab.base,self.root)
            current=next(row for row in rows if row['icon_id']=='06-00')
            self.assertEqual(current['status'],'unverified' if extra else 'passed')

    def test_unchanged_reference_rejected(self):
        r=dict(icon_id='00-00',dialog='GND1 - Ground')
        ok,text,macro=self.simulate(r,'Label=GND1',{0:'GND1'})
        self.assertFalse(ok)
        text.assert_not_called()
        macro.assert_not_called()

if __name__=='__main__':
    unittest.main()
