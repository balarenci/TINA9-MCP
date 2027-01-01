import contextlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import tools_flowchart as flow

class TestFlow(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(TemporaryDirectory()))
        def install(obj,key,**kw):return stack.enter_context(patch.object(obj,key,**kw))
        self.sample=self.root/'FCabcdefgh.TFC'
        self.sample.write_bytes(b'read only')
        self.fg=2
        self.title='TINA FlowChart Editor  -  < noname >'
        self.posts=[]
        self.label=''
        self.mask=None
        self.jpeg=False
        self.wrong=False
        self.substitute=False
        self.other=False
        install(flow,'_input',return_value=(self.sample,1))
        install(flow.ui,'editor',create=True,new=1)
        install(flow.ui,'process',create=True,new=10)
        install(flow.ui,'pid',return_value=10)
        install(flow.ui,'caption',side_effect=lambda w,cl=False:'TFlowChartMainForm' if cl else 'sheet' if w==1 else self.title)
        install(flow.ui,'visible',side_effect=lambda w:w==1 or self.fg!=1 and (w==2 or w==self.fg))
        install(flow.ui,'enabled',return_value=True)
        install(flow.ui,'actions',return_value=[(flow.OPEN,543,'',True,True),(flow.IMAGE,547,'',True,True)])
        self.u=install(flow.ui,'u')
        self.u.GetWindow.return_value=999
        self.u.GetForegroundWindow.side_effect=lambda:self.fg
        self.u.IsWindowEnabled.side_effect=lambda w:w==self.fg
        self.u.GetMenuState.return_value=0
        install(flow.ops,'_fingerprint',side_effect=lambda h:(10,'TFlowChartMainForm',self.title,999,(),()))
        install(flow.ops,'_cleanup',return_value=('close_view',2))
        install(flow.ops,'_top',side_effect=lambda:{1} if self.fg==1 else {1,2,self.fg})
        install(flow.ui,'post',side_effect=self.post)
        install(flow.ui,'wait',side_effect=lambda f,msg,timeout:self.assertTrue(f(),msg))
        install(flow.time,'sleep',return_value=None)
        install(flow.menus,'_file_controls',side_effect=lambda h,w,path:
                (22,(11,'open' if w==3 else 'save'),2,12,13,'TFC') if not self.wrong else None)
        install(flow,'_filter',side_effect=lambda k:self.mask or ('*.TFC' if self.fg==3 else '*.JPG' if self.jpeg else '*.BMP'))
        install(flow.dialog,'_text',side_effect=lambda k:self.label)
        install(flow.parts,'send',side_effect=self.fill)
        self.read=install(flow.tools_picture,'read_picture',return_value={'bytes':29162,'width':85,'height':100,
                                                                      'bpp':24,'sha256':'a'*64})
    def fill(self,k,m,a,b):
        self.label=b.value
        if self.substitute:self.label='another'
        if self.other and self.fg==4:Path(self.label).write_bytes(b'existing')
        return 1
    def post(self,w,m,n=0):
        self.posts.append((w,m,n))
        if m==273:
            self.fg=3 if n==543 else 4
            self.label=''
        elif m==16:self.fg=1
        elif m==245:
            if w==11 and self.fg==3:self.title='TINA FlowChart Editor  -  < FCabcdefgh.TFC >'
            self.fg=2
    def test_fixed_target(self):
        self.assertTrue(flow.invoke(2,lambda:None)['preview'])
        self.assertFalse(self.posts)
        self.assertTrue(flow.invoke(2,lambda:None,True)['verified'])
        self.assertEqual(self.posts,[(2,273,543),(11,245,0),(2,273,547),(11,245,0),(2,16,0)])
    def test_requested_jpeg_matches_real_default(self):
        self.jpeg=True
        with patch.object(flow.tools_picture,'read_jpeg',return_value=self.read.return_value) as read:
            result=flow.invoke(2,lambda:None,True)
            self.assertTrue(result['verified'])
            self.assertEqual(result['picture_filter'],'*.JPG')
            self.assertEqual(read.call_args.args[2].name,'FlowPicture.jpg')
            self.assertFalse(self.read.called)
    def test_no_replace(self):
        self.other=True
        with self.assertRaises(RuntimeError):flow.invoke(2,lambda:None,True)
        self.assertEqual(self.posts[-1],(2,273,547))
        self.assertEqual(Path(self.label).read_bytes(),b'existing')
    def test_user_path_changed(self):
        self.substitute=True
        with self.assertRaises(RuntimeError):flow.invoke(2,lambda:None,True)
        self.assertEqual(self.posts,[(2,273,543)])
    def test_wrong_filter_cancel(self):
        self.mask='*.TSM'
        self.assertFalse(flow.invoke(2,lambda:None,True)['verified'])
        self.assertEqual(self.posts,[(2,273,543),(22,245,0),(2,16,0)])
    def test_never_confirm_unknown_prompt(self):
        self.wrong=True
        with self.assertRaises(RuntimeError):flow.invoke(2,lambda:None,True)
        self.assertEqual(self.posts,[(2,273,543)])
    def test_titles(self):
        self.assertFalse(flow._title('TINA FlowChart Editor - original.tfc',self.sample))
        self.assertFalse(flow._title('TINA FlowChart Editor - < FCabcdefgh.TFC >*',self.sample))
        self.assertFalse(flow._title('TINA FlowChart Editor - < FCabcdefgh.TFC >'))
        self.assertTrue(flow._title('TINA FlowChart Editor  -  < noname >'))
if __name__=='__main__':unittest.main()
