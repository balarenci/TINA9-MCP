import run_batch as rb
from unittest.mock import patch
from pathlib import Path
import tempfile
e=dict(pid=2,window=3,title='a',visible=True,enabled=True)
seq=iter([dict(e,visible=False),dict(e,enabled=False),e,dict(e,title='b')]+[dict(e,title='b')]*6)
tries=[]
def call(name,**kw):
    if name=='tina_sessions':return [next(seq)]
    if name=='tina_windows':return [dict(window=4,cls='dialog',title='error')]
    assert name=='tina_batch' and 'execute' not in kw and kw['title']=='b'
    tries.append(kw)
    if len(tries)==1:raise ValueError('Check active window and title')
    return dict(count=1)
with tempfile.TemporaryDirectory() as d,patch.object(rb,'root',Path(d)),patch.object(rb.client,'call',call),patch.object(rb.batch.u,'IsIconic',return_value=False),patch.object(rb.batch.u,'GetForegroundWindow',return_value=3),patch.object(rb.time,'sleep'):
    assert rb.ready(['00-08'])['title']=='b' and len(tries)==2
    assert 'dialog' in (Path(d)/'startup.log').read_text('utf8')
print('PASS startup state transitions')
