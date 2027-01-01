from unittest.mock import patch
import lab
def field(title='R1 - Resistor', value='1k', y=46, parent=4, duplicate=False):
    def caption(h,cls=0):
        return {1:'TSchPropertyEditor',2:'TAttributeGrid',3:'TpiMaskEdit',4:'TAttributeEditor',5:'TEdit'}[h] if cls else title
    with patch.object(lab.ui,'caption',caption),patch.object(lab.ui,'children',return_value=[2,3,4,5]+[3]*duplicate),patch.object(lab.ui,'visible',return_value=True),patch.object(lab.ui,'log'),patch.object(lab.u,'IsWindowEnabled',return_value=True),patch.object(lab.u,'GetParent',return_value=parent),patch.object(lab,'rect',lambda k:(0,y if k==3 else 0,100,100)),patch.object(lab,'read_edit',lambda k:value if k==3 else '10'):
        return lab.get_field(1)
for v in ('1k','2.2k','2200','2,2k'):
    assert field(value=v)==(3,v)
for kw in [dict(title='R2 - Resistor'),dict(y=24),dict(parent=5),dict(value='10'),dict(duplicate=True)]:
    assert field(**kw) is None
print('9 resistance field checks passed')
