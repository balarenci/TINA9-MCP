"""Offline tests of the V0.2.7 report. Use python -B test_param_report.py."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import param_report as report


class ReportTests(unittest.TestCase):
    payload = b'synthetic test project'
    digest = hashlib.sha256(payload).hexdigest()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.run = self.base/'ParamRuns'
        shutil.copyfile(Path(__file__).with_name('params.csv'), self.base/'params.csv')

    def case(self, key='00-06', *, run=None, suffix='', **kw):
        root = self.run if run is None else run
        directory = root/('Case_'+key+suffix)
        directory.mkdir(parents=True)
        rec = dict(icon_id=key, kind='numeric', field='Resistance', row=3, status='passed',
                   before='1k', target='2200', after='2.2k', reopened='2,2k', sha256=self.digest)
        rec.update(kw)
        for name in ('saved.TSC','reopened.TSC'):
            (directory/name).write_bytes(self.payload)
        (directory/'result.json').write_text(json.dumps(rec), encoding='utf8')
        return directory

    def collect(self, run=None):
        rows, warnings = report.collect(self.base,run)
        return {r['icon_id']:r for r in rows}, report.summary(rows,warnings)

    def test_no_runs_does_not_reuse_old_measurements(self):
        rows = report.build(self.base)
        self.assertEqual(234,len(rows))
        self.assertTrue(all(r['status']=='pending' and r['attempts']==0 for r in rows))
        self.assertTrue(all(not r['before'] and not r['after'] and not r['reopened'] for r in rows))
        summary = json.loads((self.run/'summary.json').read_text(encoding='utf8'))
        self.assertEqual((234,0,0),(summary['pending'],summary['passed'],summary['recorded']))
        self.assertEqual(234,sum(r['total'] for r in summary['categories'].values()))

    def test_numeric_enum_and_complex(self):
        self.case()
        self.case('00-01', before=0, target='2.2k V', after='2200V', reopened='2.2e3 V')
        self.case('01-00', kind='enum', before='OFF', target='ON', after='ON', reopened='ON')
        self.case('00-19', kind='complex', before='1+0j', target='1+1j', after='1+1j', reopened='1+1j')
        rows, counts = self.collect()
        self.assertEqual(4,counts['passed'])
        self.assertTrue(all(rows['00-06'][k]==1 for k in
                            ('changed','write_match','reopen_match','files_match','passed')))

    def test_label_only_never_counts_as_electrical(self):
        params = dict(kind='label', field='Label', before='U1', target='U8', after='U8', reopened='U8',
                      original_field='SubCkt', original_value='Amplifier', original_reason='read-only')
        self.case('00-00', status='label_only', **params)
        self.case('00-01', status='passed', **params)
        bad = self.case('00-02', status='label_only', **params)
        (bad/'reopened.TSC').unlink()
        rows, counts = self.collect()
        self.assertEqual((2,0,0,1),(counts['label_only'],counts['passed'],counts['write_matched'],counts['unverified']))
        self.assertEqual('label_only',rows['00-01']['status'])
        self.assertEqual('Amplifier',rows['00-00']['original_value'])
        self.assertEqual('unverified',rows['00-02']['status'])

    def test_wrong_unit_missing_or_unchanged(self):
        self.case('00-00', target='1m', after='1m', reopened='1M')
        self.case('00-01', target='2A', after='2V', reopened='2V')
        self.case('00-02', before='2200')
        self.case('00-03', reopened=None)
        self.case('00-04', before='')
        self.case('00-05', target='3.3k')
        self.case('00-06', status='failed')
        rows, counts = self.collect()
        self.assertEqual((0,6,1),(counts['passed'],counts['unverified'],counts['failed']))
        self.assertEqual(0,rows['00-02']['changed'])
        self.assertEqual(0,rows['00-00']['reopen_match'])
        self.assertEqual(0,rows['00-01']['write_match'])

    def test_missing_modified_and_wrong_digest(self):
        (self.case('00-00')/'saved.TSC').unlink()
        (self.case('00-01')/'reopened.TSC').write_bytes(b'changed')
        (self.case('00-02')/'saved.TSC').write_bytes(b'')
        self.case('00-03',sha256='0'*64)
        self.case('00-04',sha256='not a valid digest')
        self.case('00-05',sha256='')
        rows, counts = self.collect()
        self.assertEqual((0,6),(counts['passed'],counts['unverified']))
        for v in rows.values():
            if v['attempts']:
                self.assertEqual(0,v['files_match'])
                self.assertEqual('passed',v['raw_status'])
                self.assertTrue(v['audit'])

    def test_newest_result_wins_even_after_pass(self):
        # Make timestamps explicit; suffix order alone gives the opposite answer.
        old = self.case(suffix='_z')
        new = self.case(suffix='_a',status='interrupted',error='sample interruption')
        os.utime(old/'result.json',(1700000000,1700000000))
        os.utime(new/'result.json',(1700000100,1700000100))
        rows, counts = self.collect()
        self.assertEqual((1,2,0),(counts['recorded'],counts['attempts'],counts['passed']))
        self.assertEqual(new.name,rows['00-06']['folder'])
        self.assertEqual('interrupted',rows['00-06']['status'])

    def test_unrelated_icon_and_broken_json(self):
        self.case('99-99')
        (self.case('00-01')/'result.json').write_text('{',encoding='utf8')
        rows, counts = self.collect()
        self.assertEqual((234,0,2),(len(rows),counts['recorded'],len(counts['warnings'])))
        self.assertNotIn('99-99',rows)

    def test_offline_html_and_csv_escape(self):
        payload = '"><script>bad()</script>'
        f = self.case(dialog=payload,field='=1+1',error='  +SUM(1,2)',model='@SUM(1)',kind='-cmd')
        for stem in ('before','after','reopen'):
            (f/(stem+'.png')).write_bytes(b'\x89PNG\r\n\x1a\n'+b'test')
        self.case('00-07',before='-1.5V')
        report.build(self.base)
        csv_path=self.run/(report.REPORT+'.csv')
        self.assertTrue(csv_path.read_bytes().startswith(b'\xef\xbb\xbf'))
        with csv_path.open(encoding='utf-8-sig',newline='') as fp:
            indexed={r['icon_id']:r for r in csv.DictReader(fp)}
        self.assertEqual(234,len(indexed))
        for col in ('field','error','model','kind'):
            self.assertTrue(indexed['00-06'][col].startswith("'"))
        self.assertEqual('-1.5V',indexed['00-07']['before'])
        html=(self.run/(report.REPORT+'.html')).read_text(encoding='utf8')
        self.assertNotIn(payload,html)
        self.assertIn('&lt;script&gt;bad()&lt;/script&gt;',html)
        self.assertEqual(3,html.count('data:image/png;base64,'))
        self.assertEqual(234,html.count('<details class="item'))

    @unittest.skipUnless(os.name=='nt','The local stdio server loads Windows UI libraries')
    def test_read_only_mcp_uses_custom_workspace(self):
        # Copy modules into a sandbox and poison default results. No TINA session is needed.
        for module in Path(__file__).parent.glob('*.py'):
            shutil.copyfile(module,self.base/module.name)
        self.case(status='failed')
        workspace=self.base/'custom workspace'
        self.case(run=workspace)
        def snapshot():
            return {f.relative_to(workspace): (f.stat().st_mtime_ns,f.read_bytes())
                    for f in workspace.rglob('*') if f.is_file()}
        before=snapshot()
        messages=[
            ('initialize',dict(protocolVersion='2025-06-18',capabilities={})),
            ('tools/list',{}),
            ('tools/call',dict(name='tina_param_results',arguments=dict(query='00-06'))),
            ('tools/call',dict(name='tina_param_results',arguments=dict(limit=300))),
        ]
        stdin=''.join(json.dumps(dict(id=n,jsonrpc='2.0',method=method,params=params))+'\n'
                      for n,(method,params) in enumerate(messages,1))
        proc=subprocess.run([sys.executable,'-B',str(self.base/'server.py')],cwd=self.base,
                            input=stdin,capture_output=True,text=True,encoding='utf8',timeout=20,
                            env=dict(os.environ,TINA9_WORKSPACE=str(workspace),PYTHONIOENCODING='utf-8'),
                            check=True)
        replies=[json.loads(line)['result'] for line in proc.stdout.splitlines()]
        names={t['name'] for t in replies[1]['tools']}
        self.assertIn('tina_param_results',names)
        self.assertNotIn('tina_param_verify',names)
        for reply in replies[2:]:
            self.assertFalse(reply['isError'],reply)
        one,all_items=[json.loads(reply['content'][0]['text']) for reply in replies[2:]]
        self.assertEqual((234,1,0),(all_items['total'],all_items['summary']['passed'],all_items['summary']['failed']))
        self.assertEqual('passed',next(r['status'] for r in one['items'] if r['icon_id']=='00-06'))
        self.assertEqual(before,snapshot())
        self.assertFalse((workspace/'summary.json').exists())


if __name__=='__main__':
    unittest.main()
