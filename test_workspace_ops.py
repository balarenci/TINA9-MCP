"""Save As, diagram export and identity guard tests, no desktop needed."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import workspace_ops as op


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'new'
        self.a={'title':'test - Schematic Editor'}
        self.title=self.a['title']
        self.tops=[1]
        self.commands=[]
        self.rows=[('File/Save As...',110,'',True,True)]
        def post(*args):
            self.commands.append(args)
            self.tops.append(2)
        def save(p, flag):
            self.assertTrue(flag)
            self.assertFalse(p.exists())
            p.write_bytes(b'fake circuit')
            self.title=p.stem+' - Schematic Editor'
            self.tops.remove(2)
        def caption(h,cls=False):
            if h==1:return self.title
            if h==2:return 'Save As'
            return 'TDFWindow' if cls else 'Diagram'
        def wait(test,message,*args):
            result=test()
            if not result:raise TimeoutError(message)
            return result
        class Windows:
            def GetForegroundWindow(_):return self.tops[-1]
            def IsWindowEnabled(_,w):return w==self.tops[-1]
        for mod,params in ((op.ui,dict(editor=1,folder=None,u=Windows(),actions=lambda w:self.rows,
                           top=lambda:list(self.tops),caption=caption,post=post,dialog_for=lambda q:2,
                           filebox=save,wait=wait)),(op.lab,dict(guard=lambda w:None))):
            p=patch.multiple(mod,create=True,**params)
            p.start()
            self.addCleanup(p.stop)

    def test_no_overwrite(self):
        self.assertFalse(op.save_copy(1,self.a,self.root)['overwrite'])
        self.assertFalse(self.root.exists())
        a=op.save_copy(1,dict(self.a,execute=True),self.root)
        b=op.save_copy(1,dict(self.a,execute=True,title=a['title']),self.root)
        self.assertNotEqual(a['path'],b['path'])
        self.assertEqual((self.root/a['path']).read_bytes(),b'fake circuit')
        self.assertEqual(a['sha256'],b['sha256'])
        self.assertFalse(a['reopened'])

    def test_disallow(self):
        with self.assertRaises(RuntimeError):
            op.save_copy(1,dict(title='other',execute=True),self.root)
        self.rows.append(('Other',110,'',True,True))
        with self.assertRaises(RuntimeError):
            op.save_copy(1,dict(self.a,execute=True),self.root)
        self.assertFalse(self.commands)
        self.assertFalse(self.root.exists())

    def test_diagram_preview(self):
        self.rows=[('File/Export/As Text...',180,'',True,True)]
        self.assertFalse(op.export_diagram(3,dict(title='Diagram'),self.root)['close'])
        self.assertFalse(self.root.exists())
        self.rows.append(('File/Export/ASCII...',181,'',True,True))
        with self.assertRaises(RuntimeError):
            op.export_diagram(3,dict(title='Diagram',execute=True),self.root)
        self.assertFalse(self.commands)


if __name__ == '__main__':
    unittest.main()
