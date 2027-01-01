"""Save As into an exclusive directory. Never replace a user-specified file."""
from hashlib import sha256
from pathlib import Path
import re
import tempfile
import time
import winui as ui
import lab
import parts


def menu_item(w, expression):
    rows = list(ui.actions(w))
    chosen = parts.unique([item for item in rows if re.fullmatch(expression,item[0],re.I)])
    ui.require(chosen[3] and chosen[4] and sum(item[1] == chosen[1] for item in rows) == 1,
               'Menu unavailable or ambiguous')
    return chosen


def save_copy(w, a, root):
    ui.require(w == ui.editor and ui.caption(w) == a['title'], 'Wrong schematic')
    row = menu_item(w, r'File/Save As\.{3}')
    if not a.get('execute'):
        return dict(preview=row[0], directory=str(root), overwrite=False,
                    changes_active_document=True)
    lab.guard(w)
    root.mkdir(parents=True, exist_ok=True)
    ui.folder = Path(tempfile.mkdtemp(prefix='copy_',dir=root))
    path = ui.folder / ('Drawing_' + ui.folder.name + '.TSC')
    lab.guard(w)
    ui.require(not path.exists() and ui.caption(w) == a['title'] and
               menu_item(w,r'File/Save As\.{3}') == row, 'Target changed')
    before = set(ui.top())
    ui.post(w,273,row[1])
    def save_dialog():
        h=ui.u.GetForegroundWindow()
        return h if h not in before and h in ui.top() and not ui.u.IsWindowEnabled(w) and (
            re.search(r'save|另存|保存',ui.caption(h),re.I)) else None
    h=ui.wait(save_dialog,'No new foreground Save As window',8)
    lab.guard(h)
    ui.require(not path.exists() and ui.dialog_for(r'save|export|as text|另存|保存|导出') == h,
               'Ambiguous save window or destination')
    ui.filebox(path,True)
    def saved():
        title=ui.caption(w)
        suffix=' - Schematic Editor'
        return (title.endswith(suffix) and title[:-len(suffix)].strip().casefold()
                in (path.stem.casefold(),path.name.casefold()) and ui.u.IsWindowEnabled(w)
                and path.is_file() and path.stat().st_size > 0)
    ui.wait(saved, 'Check the active document and new TSC. Do not retry blindly.',8)
    ui.require(path.resolve().parent == ui.folder.resolve(), 'Destination changed')
    digest=sha256(path.read_bytes()).hexdigest()
    time.sleep(.2)
    ui.require(saved() and digest == sha256(path.read_bytes()).hexdigest(),'Save still changing')
    return dict(path=str(path.relative_to(root)),title=ui.caption(w),window=w,
                sha256=digest,bytes=path.stat().st_size,saved=True,reopened=False)


def export_diagram(w,a,root):
    ui.require(ui.caption(w,1)=='TDFWindow' and ui.caption(w)==a['title'],
               'Expected a TINA diagram with this exact title')
    expression=r'File/(?:Export.*/.*(?:text|ascii|txt).*|Export.*(?:text|ascii|txt).*|Save as text.*)'
    item=menu_item(w,expression)
    if not a.get('execute'):
        return dict(preview=item[0],title=a['title'],directory=str(root),close=False)
    lab.guard(w)
    root.mkdir(parents=True, exist_ok=True)
    ui.folder = Path(tempfile.mkdtemp(prefix='run_', dir=root))
    ui.require(ui.caption(w)==a['title'] and menu_item(w,expression)==item,'Diagram changed')
    lab.guard(w)
    data=ui.export_chart(w,'current')
    return dict(file=str(ui.folder/'current.txt'),bytes=len(data),log=str(ui.folder/'run.log'),
                chart_title=a['title'],numeric_rows_detected=True,series_verified=False)
