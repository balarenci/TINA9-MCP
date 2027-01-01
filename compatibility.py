"""Read-only inventory. Resolution is not proof of a successful operation."""
from collections import Counter

import parts
import toolbar
import winui as ui


def menu_report(rows, available):
    paths=Counter(r[0] for r in rows)
    commands=Counter(r[1] for r in rows)
    counts=Counter()
    by_group={}
    for path,cmd,_,enabled,allowed in rows:
        reason=('excluded' if not allowed else
                'ambiguous' if paths[path]!=1 or commands[cmd]!=1 else
                'disabled' if not enabled else
                'blocked' if not available else 'addressable')
        counts[reason]+=1
        bucket=by_group.setdefault(path.partition('/')[0],{})
        bucket[reason]=bucket.get(reason,0)+1
    return dict(total=len(rows),status=dict(counts),sections=by_group)


def inspect(w, items):
    ui.require(w==ui.editor and ui.pid(w)==ui.process,'Expected the session editor')
    u=ui.u
    ready=bool(ui.visible(w) and u.IsWindowEnabled(w) and not u.IsIconic(w))
    fg=u.GetForegroundWindow()==w
    menus=menu_report(list(ui.actions(w)),ready)
    routes=[]
    for label in toolbar.routes:
        try:
            t=toolbar.resolve(w,items,label)
            routes.append(dict(label=label,status=t['status']))
        except (RuntimeError, OSError):
            routes.append(dict(label=label,status='unresolved'))
    try:
        tabs=parts.state(items)
        panel=dict(count=tabs['count'],index=tabs['index'],matches_reference_count=tabs['count']==14)
    except (OSError,RuntimeError) as e:
        code=getattr(e,'winerror',None)
        panel=dict(unavailable=True,error=str(e),winerror=code,
                   reason='access_denied' if code==5 else 'control_unavailable')
    import param_lab
    fields=param_lab.table('field_profiles.csv')
    return dict(pid=ui.process,window=w,editor_ready=ready,foreground=fg,
                menu=menus,visible_controls=dict(Counter(i['cls'] for i in items if i['visible'])),
                toolbar=dict(total=len(routes),status=dict(Counter(r['status'] for r in routes)),
                             needs_review=[r for r in routes if r['status']!='ready']),
                categories=panel,reference=dict(icons=len(fields),
                    scalar_profiles=sum(r['kind']=='numeric' for r in fields.values())),
                execution_tested=False)
