"""Offline checks only. All UI entry points are mocks."""
import tempfile
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import param_choice as pc
from param_choice import _point


class ChoiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        def mock(name):
            p = patch.object(pc, name)
            self.addCleanup(p.stop)
            return p.start()
        self.L, self.ui, self.u, self.parts = map(mock, ('L','ui','u','parts'))
        self.ui.require.side_effect = self.require
        self.ui.caption.side_effect = lambda z, cls=False: (
            {1:'TSchPropertyEditor',2:'TpiMaskEdit',3:'TAttributeEditor',4:'TListBox'}[z]
            if cls else 'Test property')
        self.ui.process = self.ui.pid.return_value = 10
        self.u.GetParent.return_value = 3
        self.u.GetWindow.return_value = 0
        self.u.IsChild.side_effect = lambda h,z: h == 1 and z in (2,3,4)
        self.u.GetWindowLongW.return_value = 0
        self.L.rect.side_effect = {2:(240,50,331,63),3:(238,49,348,64),4:(237,64,348,120)}.__getitem__
        self.ui.top.return_value = []
        self.ui.children.side_effect = lambda h: [4] if self.open else []
        self.L.read_edit.side_effect = lambda k: self.value
        self.L.click.side_effect = self.click
        self.parts.send.side_effect = self.send
        self.value = 'Off'
        self.open = True
        self.options = ['Off', 'On']
        self.point = mock('_point')
        self.point.return_value = (260,85)

    @staticmethod
    def require(cond, msg):
        if not cond:
            raise RuntimeError(msg)

    def click(self, h, z, x, y):
        self.assertEqual(h, 1)
        self.assertIn(z, (3,4))
        self.open = z == 3
        if z == 4:
            self.value = 'On'

    def send(self,z,m,i=0,buf=None):
        self.assertEqual(z,4)
        if m == 0x18b:
            return len(self.options)
        if m == 0x189:
            buf.value = self.options[i]
        else:
            self.assertEqual(m,0x18a)
        return len(self.options[i])

    def run_one(self):
        return pc.choose(1,2,'Off','On',self.out)[0]

    def raster(self, dark, fallback=False):
        def origin(z,p):
            p._obj.x, p._obj.y = (238,49) if z == 3 else (0,0)
            return 1
        self.u.ClientToScreen.side_effect = origin
        def capture(z):
            x0,y0,w,h = (238,49,110,15) if z == 3 else (0,0,438,217)
            pixels = bytearray(b'\xff' * (4*w*h))
            if not (z == 3 and fallback):
                for y in range(49,64):
                    for x in range(333,348):
                        if dark(x,y):
                            i = 4*((y-y0)*w + x-x0)
                            pixels[i:i+4] = b'\0'*4
            return w,h,bytes(pixels)
        self.L.gc.raster.side_effect = capture

    def test_dropdown(self):
        self.open = False
        self.raster(lambda x,y: 55 <= y <= 58 and abs(x-340) <= 58-y)
        self.assertTrue(self.run_one())
        self.assertEqual(self.L.click.call_count,2)
        self.assertTrue((self.out/'choices.json').is_file())
        trace = json.loads((self.out/'choice_trace.json').read_text(encoding='utf-8'))
        self.assertEqual(trace['choice_row']['arrow'],[340,56])
        self.assertEqual(trace['after_arrow'][0]['cls'],'TListBox')

    def test_dialog_fallback(self):
        self.open = False
        self.raster(lambda x,y: 55 <= y <= 58 and abs(x-340) <= 58-y, True)
        self.assertTrue(self.run_one())
        self.assertEqual(self.L.gc.raster.call_count,2)

    def test_no_list(self):
        self.open = False
        self.L.click.side_effect = None
        self.raster(lambda x,y: 55 <= y <= 58 and abs(x-340) <= 58-y)
        self.assertFalse(self.run_one())
        self.L.click.assert_called_once_with(1,3,340,56)
        trace = json.loads((self.out/'choice_trace.json').read_text(encoding='utf-8'))
        self.assertEqual(trace['stage'],'arrow_clicked')
        self.assertEqual(trace['after_arrow'],[])

    def test_visible_list(self):
        self.assertTrue(self.run_one())
        self.L.click.assert_called_once_with(1,4,260,85)

    def test_ellipsis(self):
        self.open = False
        self.raster(lambda x,y: x in (336,337,339,340,342,343) and y in (56,57))
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_no_exact_unique_match(self):
        for self.options in (['Off','ON'],['Off','On','On'],['On']):
            self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_process_and_focus(self):
        self.ui.pid.side_effect = lambda z: 23 if z == 2 else 10
        self.assertFalse(self.run_one())
        self.L.guard.side_effect = RuntimeError('foreground')
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_readback_required(self):
        self.L.click.side_effect = None
        self.assertFalse(self.run_one())

    def test_stale_row(self):
        self.value = 'On'
        self.assertFalse(self.run_one())
        self.L.click.assert_not_called()

    def test_new_independent_list(self):
        self.u.IsChild.side_effect=lambda h,z:z in (2,3)
        self.ui.caption.side_effect=lambda z,c:'ListBox' if z==4 else ''
        self.ui.children.side_effect=None
        self.ui.children.return_value=[]
        self.ui.top.return_value=[4]
        self.L.rect.side_effect={2:(240,50,331,63),3:(238,49,348,64),4:(238,64,348,105)}.__getitem__
        self.u.GetWindowThreadProcessId.return_value=30
        self.assertEqual(pc._lists(1,2),[])
        self.assertEqual(pc._lists(1,2,{4}),[4])
        self.u.GetWindowThreadProcessId.side_effect=lambda z,_:z
        self.assertEqual(pc._lists(1,2,{4}),[])
    def test_wrong_list_owner(self):
        self.u.IsChild.side_effect = lambda h,z: h == 1 and z in (2,3)
        self.ui.children.return_value = []
        self.ui.children.side_effect = None
        self.ui.top.return_value = [4]
        self.u.GetWindow.return_value = 11
        self.assertEqual(pc._lists(1,2), [])
        self.u.GetWindow.return_value = 3
        self.assertEqual(pc._lists(1,2), [4])
        self.u.GetWindow.return_value = 1
        self.ui.pid.side_effect = lambda z: 55 if z == 4 else 10
        self.assertEqual(pc._lists(1,2), [])

    def test_point(self):
        def send(z,msg,i,buf=None):
            if msg == 0x198:
                buf._obj.right, buf._obj.top, buf._obj.bottom = 110,15,30
            return 0
        def size(z,buf):
            buf._obj.right,buf._obj.bottom = 110,55
            return 1
        def screen(z,buf):
            buf._obj.x += 237
            buf._obj.y += 64
            return 1
        self.parts.send.side_effect = send
        self.u.GetClientRect.side_effect = size
        self.u.ClientToScreen.side_effect = screen
        self.assertEqual(_point(4,1),(292,86))
        self.u.GetClientRect.side_effect = lambda z,buf: 0
        with self.assertRaisesRegex(RuntimeError,'No option geometry'):
            _point(4,1)


if __name__ == '__main__':
    unittest.main()
