from unittest.mock import patch
import batch,picker,server,sys
from collections import Counter
from pathlib import Path
import importlib
assert Counter(x.split()[0] for x in picker.catalog().values())=={'TPartPicker':38,'TMacroPicker':42}
assert set(picker.catalog()) <= {i['icon_id'] for i in batch.icons()}
assert not any(t['name']=='tina_pick' for t in server.tools)
sys.argv.append('--allow-control')
importlib.reload(server)
with patch.object(server,'sessions',return_value=[dict(pid=1,window=2)]),patch.object(server.ui,'enum',return_value=[2]),patch.object(server.ui,'pid',return_value=1),patch.object(server.ui,'visible',return_value=True),patch.object(server.ui,'caption',return_value='test'),patch.object(server.u,'IsWindowEnabled',return_value=True),patch.object(server,'controls',return_value=[]):
    def probe(**kwargs):return server.run('tina_pick',dict(pid=1,title='test',**kwargs))
    assert probe()['count']==80
    assert probe(query='01-21',value='part')['count']==1
    for kw in [dict(query='00-06'),dict(query='00-10 01-21',value='part'),dict(query='unknown')]:
        try:probe(**kw)
        except RuntimeError:pass
        else:raise AssertionError(kw)
print('PASS picker preview, 80 IDs and exact selection scope')
