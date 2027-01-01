import batch,run_batch,tempfile,json
from pathlib import Path
import server
from unittest.mock import patch
rows=batch.icons()
assert batch.run(None,[],None,{})['count']==234
assert batch.run(None,[],None,{'query':'04-02 00-06'})['count']==2
for x in ['14-99','../','00-06 111']:
    try:batch.run(None,[],None,{'query':x})
    except RuntimeError:pass
    else:raise AssertionError(x)
assert not any(t['name']=='tina_batch' for t in server.tools)
for v,d in [('100','110'),('1000','1100'),('1k','1.1k'),('4,7n','5,17n'),('2.2u','2.42u'),('-1',''),('1N1183',''),('0',''),('R1',''),('(Parameters)',''),('','')]:
    assert batch.target(v)==d,(v,batch.target(v))
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    def make(w,root):
        d=root/'Lab_test';d.mkdir()
        batch.ui.folder=d
        return d/'Probe_Lab_test.TSC'
    with patch.object(batch.L,'create',make),patch.object(batch,'shot',return_value='blank'),patch.object(batch,'select',return_value=False),patch.object(batch.L,'current'),patch.object(batch.L,'esc'),patch.object(batch.ui,'log'),patch.object(batch,'attempt') as probe,patch.object(run_batch,'root',root):
        assert batch.run(0,[],root,{'execute':True})['recorded']==234
        assert [c.args[3]['icon_id'] for c in probe.call_args_list]==[i['icon_id'] for i in rows]
        assert len(run_batch.report())==234
        assert all(i['write']=='untested' for i in run_batch.report().values())
print('PASS offline batch dispatch, reporting and value checks')
for name,v,expected in [('Ascii Key','97','98'),('Ascii Key','126','125'),('Ascii Key','200',''),('Hex Key','0','1'),('Hex KeyPad','15','14'),('Battery','5','5.5'),('Unknown','4','5'),('Capacitor','1u','1.1u')]:
    assert batch.test_value(name,v)==expected
with patch.object(batch.u,'GetForegroundWindow',return_value=2),patch.object(batch.u,'IsWindowEnabled',return_value=False),patch.object(batch.ui,'visible',return_value=True),patch.object(batch.ui,'caption',side_effect=['Ascii Key','TSchPropertyEditor']),patch.object(batch.time,'sleep'),patch.object(batch,'close') as cancel:
    item={}
    assert not batch.finish_edit(1,None,2,'Ascii Key',item)
    cancel.assert_called_once_with(1,None,2)
    assert item['write']=='rejected or still open'
with patch.object(batch.L,'current'),patch.object(batch.time,'sleep'),patch.object(batch,'cmd',return_value=True) as delete,patch.object(batch,'select',side_effect=[True,False,False]):
    batch.clear_page(1,None)
    assert delete.call_count==2
print('PASS integer keycodes, validation cancellation and retry')
