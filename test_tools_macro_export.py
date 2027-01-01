"""Mock-only acceptance of the one-shot macro export. No GUI or file writes."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import Mock,patch
import os
import stat

import test_tools_special as forms
import tools_macro_export as op


class ExportTest(TestCase):
    def setUp(self):
        win=self.win=forms.SpecialTools()
        win.setUp()
        self.addCleanup(win.doCleanups)
        win.labels.update({11:'InsidePack_abcdefgh - Schematic Editor',
                           22:'Export Macro...',41:'&Save'})
        win.filters=['Macro (*.TSM)']
        win.text='PrivateSource.TSM'
        self.root=Path(r'D:\Temporary\InsideRun_20270101_215900_abcdefgh')
        self.source=self.root/'InsidePack_abcdefgh.TSC'
        self.folder=self.root/'macro_12345678'
        self.path=self.folder/'InsidePack.TSM'
        self.directory_id=(10,100)
        self.macro_hash='b'*64
        self.source_hash=op.PACK_SHA
        self.exists=False
        self.visible=True
        self.ready=True
        self.guard=Mock()
        win.guard=self.guard
        op.ui.u.IsWindowVisible=lambda h:self.visible
        def mock(ctx):
            m=ctx.start()
            self.addCleanup(ctx.stop)
            return m
        mock(patch.dict(os.environ,{'TINA9_WORKSPACE':str(self.root)}))
        mock(patch.object(op.special,'_fixed_drive',return_value=True))
        self.directory=mock(patch.object(op,'_directory',return_value=self.directory_id))
        self.read=mock(patch.object(op,'_read',side_effect=self.read_values))
        self.mkdir=mock(patch.object(op.tempfile,'mkdtemp',return_value=str(self.folder)))
        mock(patch.object(Path,'iterdir',lambda p:iter([self.path] if self.exists else [])))
        mock(patch.object(Path,'lstat',side_effect=FileNotFoundError))
        mock(patch.object(Path,'exists',lambda p:self.exists))
        self.post=mock(patch.object(op.ui,'post',side_effect=self.submit))

    def read_values(self,p):
        if p==self.source:return ((10,100,20191,123),self.source_hash)
        self.assertEqual(p,self.path)
        self.assertTrue(self.exists)
        return ((10,450,2048,456),self.macro_hash)

    def submit(self,k,msg):
        self.assertEqual((k,msg),(41,245))
        self.assertEqual(self.win.text,str(self.path))
        self.exists=True
        self.win.fg=11
        self.win.disabled.remove(11)
        self.visible=False

    def run_export(self,execute=True):
        result=op.export(22,11,self.guard,execute)
        self.assertNotIn('PrivateSource',str(result))
        return result

    def test_preview_has_no_side_effects(self):
        result=op.export(22,11,self.guard)
        self.assertTrue(result['preview'])
        self.assertFalse(result['posted'] or result['submitted'] or result['verified'])
        self.assertFalse(self.win.writes)
        self.mkdir.assert_not_called()
        self.post.assert_not_called()
        with self.assertRaises(RuntimeError):self.run_export(1)

    def test_success_requires_two_matching_reads(self):
        r=self.run_export()
        self.assertEqual(r['sha256'],self.macro_hash)
        self.assertEqual(r['bytes'],2048)
        self.assertEqual(r['file'],str(self.path))
        self.assertTrue(all(r[k] for k in ('verified','posted','submitted','closed','editor_restored','restored')))
        self.assertFalse(r['evidence']['import_verified'])
        self.assertEqual(sum(x.args==(self.path,) for x in self.read.call_args_list),2)
        self.mkdir.assert_called_once_with(prefix='macro_',dir=self.root)
        self.post.assert_called_once_with(41,245)
        self.assertEqual(self.win.writes,[('edit',str(self.path))])

    def test_unknown_editor_workspace_and_digest(self):
        with patch.dict(os.environ,{'TINA9_WORKSPACE':r'D:\Temp'}):
            with self.assertRaises(RuntimeError):self.run_export()
        self.win.labels[11]='InsidePack_abcdefgh * - Schematic Editor'
        with self.assertRaises(RuntimeError):self.run_export()
        self.win.labels[11]='InsidePack_abcdefgh - Schematic Editor'
        self.source_hash='d'*64
        with self.assertRaises(RuntimeError):self.run_export()
        self.assertFalse(self.win.writes)
        self.mkdir.assert_not_called()
        self.post.assert_not_called()

    def test_reject_foreign_dialog_and_wrong_filter(self):
        self.win.filters=['*.BAN']
        with self.assertRaises(RuntimeError):self.run_export()
        self.win.filters=['*.TSM']
        self.win.owner=999
        with self.assertRaises(RuntimeError):self.run_export()
        self.win.owner=11
        self.win.labels[22]='Open File'
        with self.assertRaises(RuntimeError):self.run_export()
        self.assertFalse(self.win.writes)
        self.mkdir.assert_not_called()

    def test_block_masked_field(self):
        self.win.password=True
        with self.assertRaises(RuntimeError):self.run_export()
        self.assertFalse(self.win.writes)
        self.mkdir.assert_not_called()

    def test_no_overwrite_or_autoconfirm(self):
        self.exists=True
        with self.assertRaises(RuntimeError):self.run_export()
        self.post.assert_not_called()
        self.exists=False
        self.win.after=lambda:setattr(self,'exists',True)
        with self.assertRaises(RuntimeError):self.run_export()
        self.post.assert_not_called()

    def test_different_directory_after_prepare(self):
        self.win.after=lambda:setattr(self.directory,'return_value',(20,200))
        with self.assertRaises(RuntimeError):self.run_export()
        self.post.assert_not_called()

    def test_stale_ticket_between_staging_and_submission(self):
        self.win.after=lambda:setattr(self.guard,'side_effect',RuntimeError('Expired'))
        with self.assertRaises(RuntimeError):self.run_export()
        self.post.assert_not_called()

    def test_operator_changes_text(self):
        self.win.after=lambda:setattr(self.win,'text','Operator.TSM')
        with self.assertRaises(RuntimeError):self.run_export()
        self.post.assert_not_called()
        self.assertEqual(self.win.text,'Operator.TSM')

    def test_secondary_prompt_is_never_acknowledged(self):
        self.post.side_effect=lambda *a:setattr(self.win,'fg',444)
        reply=self.run_export()
        self.assertTrue(reply['submitted'])
        self.assertFalse(reply['verified'] or reply['closed'])
        self.post.assert_called_once_with(41,245)

    def test_missing_output_is_unverified(self):
        self.post.side_effect=lambda *a:None
        with patch.object(op.time,'monotonic',side_effect=[0,9]):
            r=self.run_export()
        self.assertFalse(r['verified'])
        self.post.assert_called_once()

    def test_unstable_output_is_unverified(self):
        def changed(path):
            val=self.read_values(path)
            if path==self.path:self.macro_hash='c'*64
            return val
        self.read.side_effect=changed
        reply=self.run_export()
        self.assertFalse(reply['verified'])
        self.assertNotIn('sha256',reply)
        self.post.assert_called_once()

    def test_reject_hardlinks_reparse_and_empty_output(self):
        for code,n,size in ((0,2,256),(stat.FILE_ATTRIBUTE_REPARSE_POINT,1,256),(0,1,0)):
            meta=SimpleNamespace(st_mode=stat.S_IFREG,st_nlink=n,st_size=size,st_file_attributes=code)
            with patch.object(Path,'lstat',return_value=meta):
                with self.assertRaises(RuntimeError):op._file_info(self.path)


if __name__=='__main__':main()
