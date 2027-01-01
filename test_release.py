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
        state = server.self_test()
        self.assertEqual(state["tools"],18)
        self.assertEqual(state["tools_menu"],26)
        self.assertEqual(state["pickers"],80)
        self.assertEqual(state["version"],"0.2.12-alpha.3")
        with self.assertRaises(RuntimeError):
            server.run("tina_param_verify",{"pid":1,"title":"test","execute":True})

    def test_tools_menu_read_only(self):
        from tools_catalog import ROUTES
        names={t["name"] for t in server.tools if t["name"].startswith("tina_tools_")}
        self.assertEqual(names,{"tina_tools_list","tina_tools_inspect"})
        with patch.object(server,"sessions",side_effect=AssertionError("Unexpected session lookup")):
            for name in [*ROUTES,"tina_tools_close"]:
                with self.subTest(name=name),self.assertRaises(RuntimeError):
                    server.run(name,dict(pid=1,window=2,title="test"))
            for name in names:
                spec=next(t["inputSchema"] for t in server.tools if t["name"]==name)
                args={k:{"integer":1,"string":"sample","boolean":False}[spec["properties"][k]["type"]]
                      for k in spec["required"]}
                for bad in [{},dict(args,pid=True),dict(args,pid="1"),dict(args,execute=False)]:
                    with self.subTest(name=name,args=bad),self.assertRaises(RuntimeError):
                        server.run(name,bad)

    def test_foreground_guard(self):
        spec=dict(name="tina_lab",inputSchema=dict(required=["pid","title"],properties={
            "pid":{"type":"integer"},"title":{"type":"string"},"execute":{"type":"boolean"}}))
        with patch.object(server,"tools",[spec]),patch.object(server,"WRITE",True),patch.object(server,"sessions",return_value=[dict(pid=1,window=3)]),patch.object(server.ui,"enum",return_value=[3]),patch.object(server.ui,"pid",return_value=1),patch.object(server.ui,"visible",return_value=True),patch.object(server.ui,"caption",return_value="test"),patch.object(server.u,"IsWindowEnabled",return_value=True),patch.object(server.u,"GetForegroundWindow",return_value=99):
            with self.assertRaisesRegex(RuntimeError,"foreground"):
                server.run("tina_lab",{"pid":1,"title":"test","execute":True})
            self.assertIn("preview",server.run("tina_lab",{"pid":1,"title":"test"}))

if __name__=="__main__":
    unittest.main()
