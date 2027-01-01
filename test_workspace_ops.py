"""Temporary test workspace and simulated Save As / diagram windows."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import workspace_ops as op


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'workspace'
        self.names={1:'source - Schematic Editor',2:'Save As',3:'Transient 1'}
        self.classes={1:'TSchematicEditor',2:'#32770',3:'TDFWindow'}
        self.tops=[1]
        self.commands=[]
        self.files=[]
        self.rows=[('File/Save As...',110,'',True,True)]
        self.schematic=b'test schematic'
        self.data=b'1 23\n2 42\n'
        self.save_dialog=2
        self.after_post=None
        self.set_title=True

        def post(*args):
            self.commands.append(args)
            self.tops.append(2)
            if self.after_post:
                self.after_post()

        def save(path,flag):
            self.assertTrue(flag)
            self.assertFalse(path.exists())
            self.files.append(path)
            path.write_bytes(self.schematic)
            if self.set_title:
                self.names[1]=path.stem+' - Schematic Editor'
            self.tops.remove(2)

        def wait(test,message,seconds):
            result=test()
            if not result:
                raise TimeoutError(message)
            return result

        def export(w,tag,close=False):
            self.assertEqual((w,tag,close),(3,'current',False))
            path=op.ui.folder/(tag+'.txt')
            self.assertFalse(path.exists())
            self.files.append(path)
            path.write_bytes(self.data)
            return self.data

        user32=SimpleNamespace(GetForegroundWindow=lambda:self.tops[-1],
                               IsWindowEnabled=lambda w:w==self.tops[-1],
                               IsIconic=lambda w:False,GetAsyncKeyState=lambda key:0)
        for mod,values in (
            (op.ui,dict(editor=1,folder=None,u=user32,actions=lambda w:list(self.rows),
                        visible=lambda h:h in self.tops,top=lambda:list(self.tops),
                        caption=lambda h,cls=False:(self.classes if cls else self.names)[h],
                        post=post,dialog_for=lambda p:self.save_dialog,
                        filebox=save,wait=wait,export_chart=export)),
            (op.lab,dict(u=user32)),(op.time,dict(sleep=lambda t:None))):
            ctx=patch.multiple(mod,create=True,**values)
            ctx.start()
            self.addCleanup(ctx.stop)

    def save(self,**kw):
        return op.save_copy(1,{'title':self.names[1],'execute':True,**kw},self.root)

    def export(self,**kw):
        return op.export_diagram(3,{'title':self.names[3],'execute':True,**kw},self.root)

    def test_preview_and_new_path_on_every_save(self):
        preview=self.save(execute=False)
        self.assertFalse(preview['overwrite'])
        self.assertTrue(preview['changes_active_document'])
        self.assertFalse(self.root.exists() or self.commands)
        a=self.save()
        self.schematic=b'another schematic'
        b=self.save()
        self.assertNotEqual(a['path'],b['path'])
        for r,expected in [(a,b'test schematic'),(b,self.schematic)]:
            path=self.root/r['path']
            self.assertTrue(path.resolve().is_relative_to(self.root.resolve()))
            self.assertEqual(path.read_bytes(),expected)
            self.assertEqual(r['sha256'],sha256(expected).hexdigest())
            self.assertEqual(r['bytes'],len(expected))
            self.assertTrue(r['saved'])
            self.assertFalse(r['reopened'])
        self.assertEqual(self.commands,[(1,273,110)]*2)

    def test_destination_appearing_after_post_stays_untouched(self):
        def appear():
            d=op.ui.folder
            (d/('Drawing_'+d.name+'.TSC')).write_bytes(b'preserve')
        self.after_post=appear
        with self.assertRaisesRegex(RuntimeError,'destination'):
            self.save()
        self.assertEqual(self.files,[])
        self.assertEqual(next(self.root.rglob('*.TSC')).read_bytes(),b'preserve')

    def test_blocked_ambiguous_or_stale(self):
        with self.assertRaises(RuntimeError):
            self.save(title='other')
        self.tops.append(88)
        with self.assertRaisesRegex(RuntimeError,'foreground'):
            self.save()
        self.tops=[1]
        for rows in [
            [('File/Save As...',110,'',False,True)],
            [('File/Save As...',110,'',True,False)],
            self.rows + [('File/Other',110,'',True,True)],
            self.rows + [('File/Save As...',112,'',True,True)]]:
            self.rows=rows
            with self.assertRaises(RuntimeError):
                self.save()
        self.assertFalse(self.commands or self.files or self.root.exists())

    def test_ambiguous_save_dialog(self):
        self.save_dialog=99
        with self.assertRaisesRegex(RuntimeError,'Ambiguous save'):
            self.save()
        self.assertFalse(self.files)
        self.assertEqual(self.commands,[(1,273,110)])

    def test_save_requires_matching_title(self):
        self.set_title=False
        with self.assertRaises(TimeoutError):
            self.save()
        self.assertEqual(len(self.files),1)
        self.assertEqual(self.commands,[(1,273,110)])

    def test_export_numeric_diagram(self):
        self.tops=[1,3]
        self.rows=[('File/Export/As Text...',180,'',True,True)]
        self.assertFalse(self.export(execute=False)['close'])
        self.assertFalse(self.root.exists())
        a,b=self.export(),self.export()
        self.assertNotEqual(a['file'],b['file'])
        self.assertEqual(Path(a['file']).read_bytes(),self.data)
        self.assertEqual(a['bytes'],len(self.data))
        self.assertTrue(a['numeric_rows_detected'])
        self.assertFalse(a['series_verified'])
        self.assertEqual(self.tops,[1,3])

    def test_export_rejects_wrong_target_or_conflicting_menu(self):
        self.rows=[('File/Export/As Text...',180,'',True,True)]
        with self.assertRaisesRegex(RuntimeError,'foreground'):
            self.export()
        self.tops=[1,3]
        with self.assertRaises(RuntimeError):
            self.export(title='other')
        with self.assertRaises(RuntimeError):
            op.export_diagram(1,dict(title=self.names[1],execute=True),self.root)
        self.rows.append(('File/Export/ASCII...',181,'',True,True))
        with self.assertRaises(RuntimeError):
            self.export()
        self.assertFalse(self.files or self.commands or self.root.exists())


if __name__=='__main__':
    unittest.main()
