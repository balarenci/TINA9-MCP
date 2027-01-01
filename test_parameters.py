import param_lab as P
from unittest.mock import patch
import unittest,sys,server,tempfile
from pathlib import Path
class Roundtrip(unittest.TestCase):
    def test_registry(self):
        assert len(P.plan({}))==234
        assert sum(bool(x['model']) for x in P.plan({}))==80
        assert not any(t['name']=='tina_param_verify' for t in server.tools)
        for bad in ('09-99','00-08 00-08','../../bad'):
            with self.assertRaises(RuntimeError):P.plan({'query':bad})
    def test_numeric(self):
        for a,b in [('1k','1000'),('1.1u','1100n'),('3,5','3.5'),('1M','1e6'),('No','No')]:assert P.same(a,b)
        for a,b in [('1m','1M'),('',''),('2V','2A'),('1n','1u'),('No','Yes')]:assert not P.same(a,b)
    def test_saved(self):
        for reopened,expected in [('2.2k','passed'),('1k','failed'),('','failed')]:
            with tempfile.TemporaryDirectory() as folder:
                out=Path(folder);p=out/'scratch.TSC';p.write_bytes(b'blank')
                def command(w,doc,name):
                    if name=='File/Save':
                        p.write_bytes(b'modified')
                        P.os.utime(p,ns=(1000,1000))
                with patch.object(P,'issue',command),patch.object(P.L,'current'),patch.object(P.ui,'filebox'),patch.object(P,'project',return_value=True),patch.object(P,'read_at',return_value=reopened),patch.object(P.time,'sleep'):
                    r=dict(before='1k',target='2200',after='2.2k',kind='numeric')
                    P.persist(0,p,out,r)
                    assert r['status']==expected
                    assert (out/'saved.TSC').read_bytes()==(out/'reopened.TSC').read_bytes()
if __name__=='__main__':unittest.main()
