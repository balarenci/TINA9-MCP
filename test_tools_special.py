"""Offline checks for the three narrowly scoped Tools dialog routes."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import Mock,patch

import tools_special as op


class SpecialTools(TestCase):
    def setUp(self):
        self.cls={11:'TSchematicEditor',12:'TApplication',22:'#32770',30:'ComboBox',
                  31:'ComboBox',32:'ComboBoxEx32',33:'ComboBox',34:'Edit',35:'SysListView32',
                  36:'Edit',41:'TApBitBtn',42:'TApBitBtn'}
        self.labels={41:'打开(&O)',42:'取消'}
        self.ids={30:1136,31:1137,32:1148,33:0,34:1148,36:1001}
        self.parent={33:32,34:33,36:31}
        self.style={30:3}
        self.fg=22
        self.owner=11
        self.disabled={11}
        self.foreign=set()
        self.text='PrivateLeaf.ban'
        self.filters=['Private description (*.BAN)','All files (*.*)']
        self.index=0
        self.check=0
        self.option='Allow fault switching'
        self.password=False
        self.writes=[]
        self.after=lambda:None
        self.guard=Mock()
        u=SimpleNamespace(GetForegroundWindow=lambda:self.fg,
                          GetWindow=lambda h,code:self.owner if h==22 else 12,
                          IsIconic=lambda k:False,IsWindowEnabled=lambda k:k not in self.disabled,
                          IsChild=lambda h,k:h==22 and k>=30 and k in self.cls,
                          GetParent=lambda k:self.parent.get(k,22),
                          GetDlgCtrlID=lambda k:self.ids.get(k,0),
                          GetWindowLongW=lambda k,code:self.style.get(k,0))
        for context in [patch.multiple(op.ui,create=True,u=u,editor=11,process=100,
                                      pid=lambda k:101 if k in self.foreign else 100,
                                      caption=self.caption,visible=lambda k:k in self.cls,
                                      children=lambda h:[k for k in self.cls if k>=30]),
                        patch.object(op.dialog,'u',u),patch.object(op.parts,'send',self.send),
                        patch.object(op.time,'sleep')]:
            context.start()
            self.addCleanup(context.stop)

    def caption(self,k,cls=False):
        if cls:return self.cls.get(k,'')
        self.assertIn(k,self.labels,'No reads from edits, files, or password controls')
        return self.labels[k]

    def send(self,k,msg,index=0,buf=None):
        self.assertIn(k,(30,34,45),'No other controls may receive messages')
        if k==30:
            if msg==0x157:return 0
            if msg==0x146:return len(self.filters)
            if msg==0x147:return self.index
            if msg in (0x149,0x148):
                if msg==0x148:buf.value=self.filters[index]
                return len(self.filters[index])
            if msg==0x14e:
                self.index=index
                self.writes.append(('filter',index))
                self.after()
                return index
        if k==34:
            if msg==0xd2:return int(self.password)
            if msg==13:
                buf.value=self.text
                return len(self.text)
            if msg==12:
                self.text=buf.value
                self.writes.append(('edit',self.text))
                self.after()
                return 1
        if k==45:
            if msg==13:
                buf.value=self.option
                return len(self.option)
            if msg==0xf0:return self.check
            if msg==0xf5:
                self.check=1-self.check
                self.writes.append(('check',self.check))
                self.after()
                return 0
        self.fail('Unexpected control message')

    def items(self,key):
        result=op.describe(key,22,11)
        self.assertNotIn('Private',json.dumps(result))
        for r in result['items']:
            self.assertEqual(set(r),{'name','enabled','actionable','reason'})
        return {r['name'] for r in result['items'] if r['actionable']}

    def run_action(self,key,name):
        out=op.invoke(key,22,11,name,self.guard)
        self.assertTrue(out['verified'] and out['restored'] and not out['submitted'])
        self.assertNotIn('Private',json.dumps(out))
        return out['evidence']

    def protect(self):
        self.cls={11:'TSchematicEditor',12:'TApplication',22:'TProtectCircDlg',41:'TBitBtn',
                  42:'TBitBtn',43:'TBitBtn',45:'TCheckBox',46:'TEdit',47:'TEdit'}
        self.labels={11:'InsideR_abcdefgh - Schematic Editor'}

    def test_backannotate_filter_only(self):
        self.assertEqual(self.items('backannotate'),
                         {'file_filter_read','file_filter_roundtrip','filename_roundtrip'})
        r=self.run_action('tina_tools_backannotate','file_filter_read')
        self.assertEqual(r['filter'],'*.BAN')
        self.assertFalse(self.writes)
        self.run_action('backannotate','file_filter_roundtrip')
        self.assertEqual(self.writes,[('filter',1),('filter',0)])
        self.assertEqual(self.index,0)

    def test_save_english_and_split_button(self):
        self.cls[41]='Button'
        self.style[41]=12
        self.labels[41]='&Save'
        self.filters=['Macro (*.tsm)']
        self.text=''
        self.assertEqual(self.items('export_macro'),{'file_filter_read','filename_roundtrip'})
        r=self.run_action('export_macro','filename_roundtrip')
        self.assertTrue(r['test_name'].endswith('.TSM'))
        self.assertEqual(self.writes,[('edit',r['test_name']),('edit','')])
        self.assertGreater(self.guard.call_count,3)

    def test_prepopulated_leaf_is_private_and_restored(self):
        self.ids[34]=1001
        old=self.text
        self.run_action('backannotate','filename_roundtrip')
        self.assertEqual(self.text,old)
        self.assertEqual(len(self.writes),2)

    def test_refuse_unsafe_original_and_unrecognized_targets(self):
        for self.text in (r'\\server\file','*.tsm','name\nnext',r'C:\..\file.ban','*.*',
                          r'C:\dir\file.ban:ads',r'.\relative.ban','bad?.BAN',r'C:\NUL.ban'):
            with self.assertRaises(RuntimeError):self.run_action('backannotate','filename_roundtrip')
        for name in ('file_submit','cancel','folder','OK','Help','browse','fault_switch_roundtrip'):
            with self.assertRaises(RuntimeError):self.run_action('backannotate',name)
        with self.assertRaises(RuntimeError):self.run_action('export_macro','file_filter_read')
        with self.assertRaises(RuntimeError):self.run_action('tools_open','file_filter_read')
        self.assertFalse(self.writes)

    def test_restore_original_masks_and_local_paths_without_reporting_or_saving(self):
        with patch.object(op,'_fixed_drive',side_effect=lambda s:s.upper() in ('C:\\','D:\\')):
            for key,ext,label in [('backannotate','BAN','Open'),('export_macro','TSM','Save')]:
                self.labels[41]=label
                self.filters=['*.'+ext]
                for old in ('*.'+ext,'*.'+ext.lower(),r'C:\Private Folder\*.'+ext,
                            r'D:\Private\InsideR_abcdefgh.'+ext,'D:/目录/Private.'+ext):
                    self.writes.clear()
                    self.text=old
                    evidence=self.run_action(key,'filename_roundtrip')
                    self.assertEqual(self.writes,[('edit',evidence['test_name']),('edit',old)])
                    self.assertEqual(self.text,old)
                    if len(old)>5:self.assertNotIn(old,evidence.values())
                self.text=r'Z:\mapped\file.'+ext
                self.writes.clear()
                with self.assertRaises(RuntimeError):self.run_action(key,'filename_roundtrip')
                self.assertFalse(self.writes)

    def test_wrong_and_ambiguous_types_and_private_alternative(self):
        self.filters[1]='Private (*.txt)'
        self.assertNotIn('file_filter_roundtrip',self.items('backannotate'))
        for value in ('*.TSM','*.BANX','*.BAN;*.TXT',r'C:\Private (*.BAN)','*.*'):
            self.filters[0]=value
            with self.assertRaises(RuntimeError):self.run_action('backannotate','file_filter_read')
        self.assertFalse(self.writes)

    def test_refuse_masked_disabled_duplicated_or_search_edits(self):
        self.password=True
        self.assertNotIn('filename_roundtrip',self.items('backannotate'))
        self.password=False
        self.disabled.add(34)
        self.assertNotIn('filename_roundtrip',self.items('backannotate'))
        self.disabled.remove(34)
        self.ids[36]=1152
        self.parent[36]=22
        self.assertNotIn('filename_roundtrip',self.items('backannotate'))
        self.ids[36]=1001
        self.ids[32]=1137
        self.ids[34]=1001
        self.assertNotIn('filename_roundtrip',self.items('backannotate'))
        self.assertFalse(self.writes)

    def test_stale_owner_focus_and_control(self):
        self.owner=91
        with self.assertRaises(RuntimeError):self.run_action('backannotate','file_filter_read')
        self.owner=12
        self.fg=11
        with self.assertRaises(RuntimeError):self.run_action('backannotate','file_filter_roundtrip')
        self.fg=22
        self.foreign.add(30)
        with self.assertRaises(RuntimeError):self.run_action('backannotate','file_filter_roundtrip')
        self.assertFalse(self.writes)

    def test_interrupted_write_conflict_and_guards(self):
        self.after=lambda:setattr(self,'text','ChangedByOperator')
        with self.assertRaises(RuntimeError):self.run_action('backannotate','filename_roundtrip')
        self.assertEqual(self.text,'ChangedByOperator')
        self.assertEqual(len(self.writes),1)
        self.guard.side_effect=RuntimeError('Stale ticket')
        with self.assertRaises(RuntimeError):self.run_action('backannotate','file_filter_roundtrip')
        self.assertEqual(len(self.writes),1)

    def test_restore_on_transient_readback_error(self):
        values=iter(['old',RuntimeError('interruption'),'test','old'])
        writes=[]
        def read():
            value=next(values)
            if isinstance(value,Exception):raise value
            return value
        with self.assertRaises(RuntimeError):
            op._roundtrip(read,lambda x,y:writes.append((x,y)),'old','test')
        self.assertEqual(writes,[('old','test'),('test','old')])

    def test_protection_only_exact_test_copy_and_only_one_option(self):
        self.protect()
        with patch.object(op,'_test_copy',return_value=True):
            self.assertEqual(self.items('protect_circuit'),{'fault_switch_roundtrip'})
            r=self.run_action('protect_circuit','fault_switch_roundtrip')
            self.assertEqual(r['states'],[0,1,0])
            self.assertEqual(self.writes,[('check',1),('check',0)])
            for label in ('Remember settings','Allow switching all circuits','fault global switching',''):
                self.option=label
                with self.assertRaises(RuntimeError):self.run_action('protect_circuit','fault_switch_roundtrip')
            for name in ('apply_protection','password_fields','help'):
                with self.assertRaises(RuntimeError):self.run_action('protect_circuit',name)
            self.assertEqual(len(self.writes),2)
            self.cls[22]='TUnprotectCircDlg'
            with self.assertRaises(RuntimeError):self.run_action('protect_circuit','fault_switch_roundtrip')

    def test_protection_refuses_unknown_copy(self):
        self.protect()
        with patch.object(op,'_test_copy',return_value=False):
            self.assertFalse(self.items('protect_circuit'))
            with self.assertRaises(RuntimeError):self.run_action('protect_circuit','fault_switch_roundtrip')
        self.assertFalse(self.writes)

    def test_copy_verification_no_real_files(self):
        self.protect()
        import stat
        metadata=SimpleNamespace(st_file_attributes=0,st_mode=stat.S_IFREG,st_size=2,st_nlink=1)
        with (patch.dict(op.os.environ,{'TINA9_WORKSPACE':r'D:\Temporary\InsideRun_20270101_220000_abcdefgh'}),
              patch.object(Path,'lstat',return_value=metadata),patch.object(Path,'read_bytes',return_value=b'R1'),
              patch.object(op,'R1_SHA',op.hashlib.sha256(b'R1').hexdigest())):
            self.assertTrue(op._test_copy(11))
            self.labels[11]='InsideR_another1 - Schematic Editor'
            self.assertFalse(op._test_copy(11))
            self.labels[11]='InsideR_abcdefgh - Schematic Editor'
            metadata.st_nlink=2
            self.assertFalse(op._test_copy(11))
            metadata.st_nlink=1
            metadata.st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
            self.assertFalse(op._test_copy(11))


if __name__=='__main__':main()
