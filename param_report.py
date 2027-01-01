"""TINA9 parameter persistence report, offline and independent of the desktop."""
import base64
from collections import Counter, defaultdict
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import html
import json
import os
from pathlib import Path
import re
import tempfile
import param_diagnostics as diag

BASE = Path(__file__).resolve().parent
REPORT = 'TINA9_Parameters_V028'
IMAGES = (('before', '修改前'), ('after', '修改后'), ('reopen', '重开后'), ('original','原字段'),
          ('macro_row','宏参数栏'), ('macro_changed','宏参数修改'), ('choice_open','选项列表'),
          ('catalog_selected','目录选择'),('pin_selected','引脚选择'), ('edited','嵌套编辑器写入'))
STATES = {
    'passed': '重开通过', 'failed': '失败', 'unverified': '证据不足',
    'label_only':'仅位号通过', 'read_only': '只读', 'unsupported': '暂不支持', 'interrupted': '中断',
    'deferred': '暂缓', 'pending': '待测',
}
COLUMNS = (
    'icon_id category hint model dialog field row kind before target after reopened '
    'request_mode expected_model picker expected_shape shape after_shape reopen_shape read_error diagnosis '
    'original_field original_value original_reason macro_parameters parent_expected after_title reopen_title hint_verified place selection status raw_status passed changed write_match reopen_match files_match '
    'audit error cleanup_error attempts folder lab tsc sha256 saved_sha256 reopened_sha256 screenshots time'
).split()
NUM = re.compile(r'([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+]?\d{1,4})?)\s*'
                 r'(meg|Meg|MEG|[apfnmkuµμKMGT]?)\s*([A-Za-zΩ%]*)')
SCALE = {'a':-18, '':0, 'f':-15, 'p':-12, 'n':-9, 'u':-6, 'µ':-6, 'μ':-6, 'm':-3,
         'k':3, 'K':3, 'M':6, 'meg':6, 'Meg':6, 'MEG':6, 'G':9, 'T':12}


def text(value):
    return '' if value is None else str(value)


def esc(value):
    return html.escape(text(value), quote=True)


def scalar(value):
    """Do not treat 1m as 1M, or two strings with different unit suffixes as equal."""
    val = text(value).strip()
    m = NUM.fullmatch(val)
    if m:
        a, prefix, unit = m.groups()
        try:
            return Decimal(a.replace(',', '.')).scaleb(SCALE[prefix]), unit
        except InvalidOperation:
            pass
    return val


def same(a, b):
    return scalar(a) == scalar(b)


def file_hash(path):
    if (not path.is_file() or path.is_symlink() or not path.stat().st_size or
            path.resolve().parent != path.parent.resolve()):
        return ''
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(262144), b''):
            h.update(chunk)
    return h.hexdigest()


def assess(row, directory):
    """Require original run verdict, changed readings and two matching TSC files."""
    raw = row['raw_status']
    row.update(passed=0, audit='', changed=0, write_match=0, reopen_match=0, files_match=0,
               saved_sha256='', reopened_sha256='', screenshots='')
    if directory is None:
        row['status'] = 'pending'
        return
    before, target, after, opened = (text(row.get(k)).strip()
                                      for k in ('before', 'target', 'after', 'reopened'))
    row['changed'] = int(bool(before and after and not same(before, after)))
    row['write_match'] = int(bool(target and after and same(target, after)))
    row['reopen_match'] = int(bool(after and opened and same(after, opened)))
    reasons = []
    issue=diag.verification_error(row)
    if issue:
        reasons.append(issue)
    if not all((before, target, after, opened)):
        reasons.append('读数或目标值缺失')
    elif not row['changed'] or same(before, opened):
        reasons.append('值未发生改变')
    elif not row['write_match']:
        reasons.append('修改后的读数与目标值不同')
    elif not row['reopen_match']:
        reasons.append('重开后的读数与修改后不同')
    for stem in ('saved', 'reopened'):
        try:
            row[stem + '_sha256'] = file_hash(directory/(stem + '.TSC'))
        except OSError:
            row[stem + '_sha256'] = ''
    expected = text(row.get('sha256')).strip().lower()
    if not row['saved_sha256'] or not row['reopened_sha256']:
        reasons.append('工程副本缺失、为空或无法读取')
    elif not re.fullmatch('[0-9a-f]{64}', expected):
        reasons.append('记录中的 SHA-256 缺失或格式不正确')
    elif expected == row['saved_sha256'] == row['reopened_sha256']:
        row['files_match'] = 1
    else:
        reasons.append('工程副本与记录的 SHA-256 不一致')
    if raw in ('passed','label_only'):
        row['status'] = 'unverified' if reasons else 'passed'
        row['audit'] = '，'.join(reasons) or '已核对读数及两份工程文件'
        if not reasons and (raw=='label_only' or text(row.get('kind')).strip().lower()=='label'):
            row.update(status='label_only', audit='仅位号重开后匹配，电气参数未验证')
        row['passed'] = int(row['status'] == 'passed')
    elif raw not in STATES or raw == 'pending':
        row['status'] = 'unverified'
        row['audit'] = '终态记录无有效状态'
    else:
        row['status'] = raw
        if raw == 'failed':
            row['audit'] = '，'.join(reasons)


def collect(base,run_path=None):
    base = Path(base)
    run = Path(run_path) if run_path is not None else base/'ParamRuns'
    with (base/'params.csv').open('r', encoding='utf-8-sig', newline='') as f:
        ref = list(csv.DictReader(f))
    ids = {i['icon_id'] for i in ref}
    if not ids or len(ref) != len(ids) or any(not re.fullmatch(r'\d\d-\d\d', k) for k in ids):
        raise ValueError('Invalid or duplicate icon_id in params.csv')
    newest = {}
    counts = Counter()
    warnings = []
    for path in run.glob('Case_*/result.json'):
        try:
            if path.resolve().parent.parent != run.resolve() or path.is_symlink() or path.parent.is_symlink():
                warnings.append(path.parent.name + ' 的结果路径异常')
                continue
            stat = path.stat()
            record = json.loads(path.read_text('utf-8-sig'))
            if not isinstance(record, dict) or record.get('icon_id') not in ids:
                warnings.append(path.parent.name + ' 的入口编号无效')
                continue
        except (ValueError, TypeError, OSError):
            warnings.append(path.parent.name + ' 的结果暂不可读')
            continue
        key = record['icon_id']
        counts[key] += 1
        rank = (stat.st_mtime_ns, path.parent.name)
        if key not in newest or rank > newest[key][0]:
            newest[key] = rank, record
    rows = []
    for item in ref:
        key = item['icon_id']
        rank, rec = newest.get(key, (None, {}))
        # Use the catalog for identity only. Never take historical readings or dialog data.
        row = {k: rec.get(k, '') for k in COLUMNS}
        row.update(icon_id=key, category=item.get('category', ''), hint=item.get('hint', ''),
                   model=rec.get('model') or item.get('model', ''),
                   raw_status=text(rec.get('status')), attempts=counts[key],
                   folder=rank[1] if rank else '', time=(datetime.fromtimestamp(rank[0]/1e9)
                   .strftime('%Y-%m-%d %H:%M:%S') if rank else ''))
        directory = run/row['folder'] if rank else None
        assess(row, directory)
        row['diagnosis']=diag.diagnosis(row)
        if directory:
            row['screenshots'] = ' '.join(stem for stem, _ in IMAGES
                    if image_path(directory, stem))
        rows.append(row)
    return rows, warnings


def image_path(directory, stem):
    path = directory/(stem+'.png')
    try:
        if (path.is_file() and not path.is_symlink() and path.resolve().parent == directory.resolve()
                and 0 < path.stat().st_size <= 12*1024*1024):
            with path.open('rb') as f:
                if f.read(8) == b'\x89PNG\r\n\x1a\n':
                    return path
    except OSError:
        pass


def tally(rows):
    counts = Counter(r['status'] for r in rows)
    electrical = [r for r in rows if text(r.get('kind')).strip().lower()!='label' and r['raw_status']!='label_only']
    return dict(total=len(rows), recorded=sum(r['attempts'] > 0 for r in rows),
                attempts=sum(r['attempts'] for r in rows),
                read=sum(bool(text(r['before'] if r['kind']!='label' else r['original_value']).strip()) for r in rows),
                write_matched=sum(r['changed'] and r['write_match'] for r in electrical),
                reopened=sum(bool(text(r['reopened']).strip()) for r in electrical),
                **{s: counts[s] for s in STATES})


def summary(rows, warnings):
    groups = defaultdict(list)
    for r in rows:
        groups[r['category']].append(r)
    totals = tally(rows)
    return dict(version='0.2.8', **totals, status_counts={s: totals[s] for s in STATES},
                categories={k:tally(g) for k,g in groups.items()}, warnings=warnings)


HEAD = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TINA9 · 参数保存与重开测试</title><style>
:root{font:14px/1.6 system-ui,"Microsoft YaHei",sans-serif;color:#18374b;background:#f3f6f9}
*{box-sizing:border-box}main{max-width:1400px;margin:auto;padding:22px}
h1{font-size:26px;line-height:1.4;margin:5px 0}h2{font-size:17px}p{max-width:1100px}
small,dt,figcaption{display:block;color:#52677a;font-size:12px}
aside{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:1em 0}
aside div,section{background:white;border:1px solid #d9e3ec;border-radius:8px;padding:12px}
aside div:first-child{background:#13435c;color:white}aside b{display:block;font-size:23px}
nav{position:sticky;top:0;z-index:2;background:#f3f6f9;padding-top:10px}
form{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin-bottom:9px}
input,select,button{background:white;border:1px solid #becedc;border-radius:5px;color:inherit;font:inherit;padding:6px;max-width:100%}
input{flex:1;min-width:180px}button,summary{cursor:pointer}output{font-weight:bold}
summary,header{display:grid;grid-template-columns:2.1fr 1.2fr repeat(4,1fr) 1fr;gap:12px;padding:11px 13px;align-items:center;overflow-wrap:anywhere}
header{background:#183950;color:white;border-radius:6px 6px 0 0}
summary{list-style:none;background:white;border-bottom:1px solid #dce6ec}
summary::-webkit-details-marker{display:none}summary:hover,details[open] summary{background:#e5eef6}
summary b{font:600 13px monospace;color:#146159}
summary strong{font-weight:600;border-radius:5px;padding:3px 6px;background:#edf1f4;color:#4e6375;text-align:center}
.passed strong{background:#dff4eb;color:#106441}.failed strong,.unverified strong,.interrupted strong{background:#ffe7df;color:#9a3926}
.label_only strong,.deferred strong{background:#fff1d9;color:#774400}
section{border-radius:0;background:#f9fcff}dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin:0}
dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}.wide{grid-column:1/-1}
.photos{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:1em}
figure{margin:0}img{border:1px solid #ccd9e2;max-width:100%;height:auto;cursor:zoom-in}
dialog{max-width:96vw;padding:10px;border:0;border-radius:10px}dialog img{display:block;max-height:86vh;cursor:zoom-out}dialog::backdrop{background:#12283ecc}
table{border-collapse:collapse;width:100%;background:white}td,th{text-align:right;border:1px solid #dce6ec;padding:5px 9px}th:first-child,td:first-child{text-align:left}
@media(max-width:820px){main{padding:10px}nav{position:static}header{display:none}summary{grid-template-columns:1fr 1fr;gap:6px}
summary span:before{content:attr(data-label);display:block;color:#52677a;font-size:12px}.photos{grid-template-columns:1fr}}
</style><body><main>
<small>TINA9 MCP　/　V0.2.8</small><h1>参数保存与重开测试</h1>
<p>每个图标按最新一份结果统计。只有原记录通过、参数发生改变、修改后和重开后都读到目标值，且两份工程与记录的 SHA-256 一致，才计入通过。位号测试单列。非空字段读数可能是模型名称或外形标识。每个图标测试一个代表型号和一个字段，射频表只改顶部实部。测试值用于检查保存功能，不作电路设计建议。未记录的入口不沿用旧版本读数。</p>
"""

FOOT = """</main><dialog><button type="button">关闭</button><img alt="截图预览"></dialog><script>
const q=s=>document.querySelector(s), form=q('form'), rows=[...document.querySelectorAll('details.item')], box=q('dialog');
function filter(){
 const f=new FormData(form), word=f.get('q').trim().toLowerCase();let n=0;
 for(const item of rows){
  const d=item.dataset;
  item.hidden=!!((word&&!item.textContent.toLowerCase().includes(word))||
   (f.get('group') && d.group!==f.get('group'))||
   (f.get('kind') && d.kind!==f.get('kind'))||
   (f.get('state') && d.state!==f.get('state')));
  if(!item.hidden)n++;
 }
 q('output').textContent=n+' / '+rows.length;
}
form.addEventListener('input',filter);form.addEventListener('change',filter);
form.addEventListener('reset',()=>setTimeout(filter,0));form.addEventListener('submit',e=>e.preventDefault());
q('#fold').onclick=()=>rows.forEach(r=>r.open=false);
document.addEventListener('click',e=>{
 if(box.open && (e.target===box||e.target.closest('dialog'))){box.close();return}
 if(e.target.matches('figure img')){q('dialog img').src=e.target.src;box.showModal()}
});
filter();
</script></body></html>"""


def options(name, label, items):
    target = [f'<select name="{name}" aria-label="{label}"><option value="">{label}</option>']
    target.extend(f'<option value="{esc(value)}">{esc(desc)}</option>' for value, desc in items)
    return ''.join(target) + '</select>'


def details(run, r):
    icon, state = r['icon_id'], r['status']
    head = (f'<details class="item {state}" data-state="{state}" data-group="{esc(r["category"])}" '
            f'data-kind="{esc(r["kind"])}"><summary><span><b>{icon}</b> {esc(r["hint"])}'
            f'<small>{esc(r["category"])}　{esc(r["model"])}</small></span>')
    yield head
    for field, caption in [('field','参数'), ('before','修改前'), ('target','目标值'), ('after','修改后'), ('reopened','重开后')]:
        yield f'<span data-label="{caption}">{esc(r[field]) or "—"}</span>'
    yield f'<strong>{STATES[state]}</strong></summary><section>'
    if not r['attempts']:
        yield '尚无该入口的终态记录。</section></details>'
        return
    yield '<dl>'
    for key, label in [('dialog','属性标题'), ('row','行号'), ('kind','参数类型'), ('raw_status','原始状态'),
                       ('attempts','结果记录数'), ('time','结果文件时间'), ('folder','实际测试目录'),
                       ('diagnosis','诊断'), ('expected_model','指定型号'), ('shape','初始外形'), ('after_shape','修改后外形'), ('reopen_shape','重开后外形'),
                       ('after_title','修改后标题'), ('reopen_title','重开后标题'), ('selection','选型方式'), ('original_field','原字段'), ('original_value','原读数'), ('original_reason','改测位号的原因'), ('lab','原测试页'), ('cleanup_error','清理异常'), ('tsc','记录中的工程'), ('audit','核对说明'), ('error','原始备注或异常'),
                       ('sha256','记录的 SHA-256'), ('saved_sha256','saved.TSC 的 SHA-256'),
                       ('reopened_sha256','reopened.TSC 的 SHA-256')]:
        value = text(r.get(key))
        if value:
            attr = ' class="wide"' if key in ('error','audit','original_reason') or 'sha256' in key else ''
            yield f'<div{attr}><dt>{label}</dt><dd>{esc(value)}</dd></div>'
    yield '</dl><div class="photos">'
    for stem, label in IMAGES:
        path = image_path(run/r['folder'], stem)
        if stem not in ('before','after','reopen') and not path:
            continue
        yield '<figure><figcaption>'+label+'</figcaption>'
        if path:
            encoded = base64.b64encode(path.read_bytes()).decode('ascii')
            yield f'<img alt="{icon} {label}" loading="lazy" src="data:image/png;base64,{encoded}">'
        else:
            yield '<small>未记录截图</small>'
        yield '</figure>'
    yield '</div></section></details>'


def write_html(stream, run, rows, stats):
    stream.write(HEAD)
    stream.write('<aside>')
    for key, label in [('passed','重开通过'), ('recorded','已有记录'), ('read','非空字段读数'),
                       ('write_matched','写入读回匹配'), ('label_only','仅位号通过'), ('pending','待测')]:
        number = str(stats[key]) + (' / '+str(stats['total']) if key in ('recorded','passed') else '')
        stream.write(f'<div>{label}<b>{number}</b></div>')
    stream.write('</aside>')
    if stats['warnings']:
        stream.write('<p>以下文件未计入结果。'+esc('，'.join(stats['warnings']))+'</p>')
    stream.write('<details><summary>按分类统计</summary><div style="overflow:auto"><table><tr><th>分类</th><th>总数</th>')
    for label in STATES.values():
        stream.write('<th>'+label+'</th>')
    stream.write('</tr>')
    for group, counts in stats['categories'].items():
        stream.write(f'<tr><td>{esc(group)}</td><td>{counts["total"]}</td>')
        for s in STATES:
            stream.write(f'<td>{counts[s]}</td>')
        stream.write('</tr>')
    stream.write('</table></div></details><nav><form>')
    stream.write('<input name="q" type="search" placeholder="搜索编号、型号、参数或异常" aria-label="搜索">')
    stream.write(options('group','全部分类',((c,c) for c in stats['categories'])))
    stream.write(options('kind','全部类型',((k,k) for k in sorted({str(r['kind']) for r in rows if r['kind']}))))
    stream.write(options('state','全部状态',((s,f'{label} ({stats[s]})') for s,label in STATES.items())))
    stream.write('<button type="reset">重置</button><button type="button" id="fold">收起全部</button><output></output></form>')
    stream.write('<header><span>图标与型号</span><span>参数</span><span>修改前</span><span>目标值</span>'
                 '<span>修改后</span><span>重开后</span><span>核对结果</span></header></nav>')
    for row in rows:
        stream.writelines(details(run,row))
    stream.write(FOOT)


def safe_csv(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '@', '+', '-')) and not NUM.fullmatch(value.strip()):
        return "'" + value
    return value


def atomic(path, writer, encoding='utf8'):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, encoding=encoding,
                                      newline='', delete=False) as f:
        tmp = Path(f.name)
        try:
            writer(f)
            f.close()
            os.replace(tmp,path)
        finally:
            f.close()
            tmp.unlink(missing_ok=True)


def build(base=BASE) -> list[dict]:
    base = Path(base)
    run = base/'ParamRuns'
    run.mkdir(exist_ok=True)
    rows,warnings = collect(base)
    stats = summary(rows,warnings)
    def write_csv(file):
        writer=csv.DictWriter(file,COLUMNS,extrasaction='ignore')
        writer.writeheader()
        for r in rows:
            writer.writerow({k:safe_csv(v) for k,v in r.items()})
    atomic(run/(REPORT+'.csv'),write_csv,'utf-8-sig')
    atomic(run/(REPORT+'.html'),lambda f: write_html(f,run,rows,stats))
    atomic(run/'summary.json',lambda f: json.dump(stats,f,ensure_ascii=False,indent=2))
    return rows


if __name__ == '__main__':
    print(json.dumps(tally(build()), ensure_ascii=False))

