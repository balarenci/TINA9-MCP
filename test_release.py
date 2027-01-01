"""No live UI. Exercise the public entry point and title guards."""
import unittest
from pathlib import Path
from unittest.mock import patch
import server

class TestRelease(unittest.TestCase):
    def test_title(self):
        for name in ("test","TEST.TSC","test*"):
            self.assertTrue(server.matches_document(name+" - Schematic Editor",Path("test.TSC")))
        for title in ("test2 - Schematic Editor","test - Diagram","mytest - Schematic Editor"):
            self.assertFalse(server.matches_document(title,Path("test.TSC")))

    def test_mode(self):
        self.assertEqual(server.self_test()["tools"],12)
        self.assertEqual(server.self_test()["pickers"],80)
        with self.assertRaises(RuntimeError):
            server.run("tina_param_verify",{"pid":1,"title":"test","execute":True})

    def test_foreground_guard(self):
        spec=dict(name="tina_lab",inputSchema=dict(required=["pid","title"],properties={
            "pid":{"type":"integer"},"title":{"type":"string"},"execute":{"type":"boolean"}}))
        with patch.object(server,"tools",[spec]),patch.object(server,"WRITE",True),patch.object(server,"sessions",return_value=[dict(pid=1,window=3)]),patch.object(server.ui,"enum",return_value=[3]),patch.object(server.ui,"pid",return_value=1),patch.object(server.ui,"visible",return_value=True),patch.object(server.ui,"caption",return_value="test"),patch.object(server.u,"IsWindowEnabled",return_value=True),patch.object(server.u,"GetForegroundWindow",return_value=99):
            with self.assertRaisesRegex(RuntimeError,"foreground"):
                server.run("tina_lab",{"pid":1,"title":"test","execute":True})
            self.assertIn("preview",server.run("tina_lab",{"pid":1,"title":"test"}))

if __name__=="__main__":
    unittest.main()
