"""Runtime inventory, MCP tool and file guard checks. No TINA input required."""
from contextlib import contextmanager
import importlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import compatibility as report
import server
import winui as ui


class Compatibility(unittest.TestCase):
    def test_counts(self):
        data=[('File/New',1,'',True,True),('File/Recent 1',2,'',True,False),
              ('Edit/Copy',3,'',False,True),('Edit/Delete',4,'',True,True),
              ('Edit/Delete',5,'',True,True),('A',6,'',True,True),('B',6,'',True,True)]
        m=report.menu_report(data,True)
        self.assertEqual(m['status'],dict(addressable=1,excluded=1,disabled=1,ambiguous=4))
        self.assertEqual(m['sections']['Edit'],dict(disabled=1,ambiguous=2))
        self.assertEqual(report.menu_report(data,False)['status']['blocked'],1)

    def test_missing_layout(self):
        with patch.multiple(ui,create=True,editor=9,process=10,pid=lambda w:10,
                visible=lambda w:False,actions=lambda w:[]), patch.object(ui,'u') as u, \
                patch.object(report.toolbar,'resolve',side_effect=RuntimeError), \
                patch.object(report.parts,'state',side_effect=OSError):
            u.GetForegroundWindow.return_value=88
            data=report.inspect(9,[])
            self.assertFalse(data['editor_ready'])
            self.assertFalse(data['foreground'])
            self.assertTrue(data['categories']['unavailable'])
            self.assertEqual(data['reference']['icons'],234)
            self.assertEqual(data['toolbar']['status']['unresolved'],27)
            self.assertFalse(data['execution_tested'])

    def test_profiles(self):
        from property_ops import profile
        from param_lab import table
        fields=table('field_profiles.csv')
        n=0
        for icon,field in fields.items():
            if field['kind']!='numeric':
                continue
            data=profile(dict(icon=icon,ref='X2'))
            self.assertEqual(data['field'],field['field'])
            self.assertEqual(data['row'],int(field['row']))
            self.assertTrue(data['property_title'].startswith('X2 - '))
            n+=1
        self.assertEqual(n,118)

    def test_calls_rejected_in_read_mode(self):
        for name in ('tina_analysis_open','tina_property_open','tina_dialog_select',
                     'tina_dialog_check','tina_property_stage','tina_property_apply',
                     'tina_property_focus','tina_export_diagram','tina_save_copy'):
            with self.assertRaisesRegex(RuntimeError,'Unknown tool'):
                server.run(name,dict(pid=77,window=42,title='test',execute=True))

    def test_focus_and_window_guards(self):
        self.addCleanup(importlib.reload,server)
        with patch.object(sys,'argv',['server.py','--allow-control']):
            importlib.reload(server)
        args=dict(pid=77,window=42,title='R3 - Resistor',icon='00-06',ref='R3',
                  control=80,field='Resistance [Ohm]',before='1k',value='2k',execute=True)
        with patch.object(server,'sessions',return_value=[dict(window=1,pid=77)]), \
                patch.multiple(ui,enum=lambda:[1,42],pid=lambda _:77,
                               visible=lambda _:True,caption=lambda _:args['title']), \
                patch.object(server,'u') as windows, patch('property_ops.run') as dispatch:
            windows.IsWindowEnabled.return_value=True
            windows.IsIconic.return_value=False
            windows.GetForegroundWindow.return_value=1
            for change in ({},{'window':99},{'title':'R2 - Resistor'},{'pid':0},
                           {'control':False},{'field':3},{'index':5}):
                with self.assertRaises(RuntimeError):
                    server.run('tina_property_stage',{**args,**change})
            dispatch.assert_not_called()
            windows.GetForegroundWindow.return_value=42
            server.run('tina_property_stage',args)
            dispatch.assert_called_once_with('tina_property_stage',42,args)


class FileDialog(unittest.TestCase):
    @contextmanager
    def dialog(self, focus=True, create_race=False):
        self.text=''
        self.closed=False
        def confirm(h):
            self.assertEqual(h,22)
            self.closed=True
        def send(k,msg,n,p,*rest):
            self.assertEqual(k,33)
            if msg == 12:
                self.text=p.value
                if create_race:
                    Path(self.text).write_bytes(b'existing')
            else:
                self.assertEqual(msg,13)
                p.value=self.text
            return 1
        with patch.multiple(ui,dialog_for=lambda pattern:22,visible=lambda w:True,
                            children=lambda h:[33],caption=lambda *a:'Edit',
                            enabled=lambda k,w:True,log=lambda *a:None,button=confirm), \
                patch.object(ui,'u') as u, patch.object(ui.time,'sleep'):
            u.GetForegroundWindow.return_value=22 if focus else 42
            u.GetDlgCtrlID.return_value=1148
            u.SendMessageTimeoutW.side_effect=send
            u.IsWindowVisible.side_effect=lambda w:not self.closed
            yield

    def test_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory,self.dialog():
            p=Path(directory)/'copy.TSC'
            p.write_bytes(b'keep')
            with self.assertRaisesRegex(RuntimeError,'Destination exists'):
                ui.filebox(p,True)
            self.assertFalse(self.closed or self.text)
            self.assertEqual(p.read_bytes(),b'keep')

    def test_new_file_and_existing_input(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'in.TSC'
            with self.dialog():
                ui.filebox(p,True)
                self.assertEqual(self.text,str(p))
                self.assertTrue(self.closed)
            p.write_bytes(b'source')
            with self.dialog():
                ui.filebox(p)
                self.assertTrue(self.closed)

    def test_race_or_stolen_focus(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'copy.TSC'
            with self.dialog(focus=False):
                with self.assertRaisesRegex(RuntimeError,'lost focus'):
                    ui.filebox(p,True)
                self.assertFalse(self.closed or self.text)
            with self.dialog(create_race=True):
                with self.assertRaisesRegex(RuntimeError,'Destination appeared'):
                    ui.filebox(p,True)
                self.assertFalse(self.closed)
                self.assertEqual(p.read_bytes(),b'existing')


if __name__=='__main__':
    unittest.main()
