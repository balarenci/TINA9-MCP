"""Dispatch regression with simulated Win32 responses. No actual posts."""
import toolbar as t
from unittest.mock import patch
def run():
    paths=[r for r in t.routes.values() if not r.startswith(('combo:', 'hint:'))]
    panels=[dict(role='toolbar-panel',rect=[167,44,1856,71],control=5)]
    items=panels+[dict(cls='TComboBox',control=8)]
    panels[0]['cls']='TPanel'
    def rect(h,ptr):ptr._obj[:]=panels[0]['rect'];return 1
    with patch.object(t.ui,'actions',return_value=[(p,i+1,'',True,True) for i,p in enumerate(paths)]),patch.object(t.ui,'enabled',return_value=True),patch.object(t.ui,'post') as post,patch.object(t.ui,'visible',return_value=True),patch.object(t.parts,'layout',return_value=(6,[8,9])),patch.object(t.parts,'send') as send,patch.object(t.surfaces,'surfaces',return_value=panels),patch.object(t.surfaces,'hover') as hover,patch.object(t,'u') as u,patch.object(t.ui,'pid',return_value=2),patch.object(t.ui,'process',2,create=True):
        u.GetParent.return_value=5;u.GetForegroundWindow.return_value=1;u.GetWindowRect.side_effect=rect
        for label,route in t.routes.items():
            send.reset_mock();post.reset_mock()
            t.act(1,items,label,False,False)
            assert not send.called and not post.called
            hover.return_value=dict(samples=[dict(hints=[label])])
            send.side_effect=[0,1,1]
            r=t.act(1,items,label,True,False)
            if route.startswith('combo:'):assert r['verified'] and send.call_count==3
            elif route.startswith('hint:'):
                assert r['sent'] and send.call_count==2
                hover.return_value=dict(samples=[dict(hints=['unrelated'])])
                try:t.act(1,items,label,True,False)
                except RuntimeError:pass
                else:raise AssertionError(label)
                assert send.call_count==2
            else:post.assert_called_once_with(1,273,paths.index(route)+1)
    print('PASS simulated dispatch:',len(t.routes))
if __name__=='__main__':run()

