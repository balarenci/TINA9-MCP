"""Finite V0.2.12 Tools checks on a fresh R1 duplicate through an existing MCP channel."""
import hashlib
from pathlib import Path
import re
import stat

from tools_special import R1_SHA


_FIND = ('Edit/Find...', 'Edit/Replace...')
_SELECT = 'Edit/Select All'
_PLANS = {
    'interpreter': ('TI_Class', (_SELECT, *_FIND)),
    'netlist_editor': ('TNetlistEditor', (_SELECT, *_FIND)),
    'filter_design': ('TAnalog_form1', ('Check',)),
    'flowchart_editor': ('TFlowChartMainForm', ('Tools/Options',)),
    'design_tool': ('TfrmDesignTool', _FIND),
}
KEYS = tuple(_PLANS)
_CHILD = {'Check': 'TResponse_form1', 'Tools/Options': 'TdlgFlowChartOptions',
          **{name: '#32770' for name in _FIND}}
_IGNORED = {'TApplication', 'THintWindow', 'TBorderWindow', 'TPUtilWindow', 'tooltips_class32',
            'TTooltipWindow', 'SysShadow'}
_DECLINE = 'decline_blank_design_save'


def _require(condition, message):
    if not condition:
        raise RuntimeError(message)


def _file(path):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and not path.is_symlink() and path.resolve(strict=True) == path
             and info.st_nlink == 1 and 0 < info.st_size <= 65536, 'Expected ordinary R1 fixture')
    data = path.read_bytes()
    _require(hashlib.sha256(data).hexdigest() == R1_SHA, 'Unexpected R1 fixture hash')
    return data


def _identity(row):
    return {k: row[k] for k in ('pid', 'window', 'title')}


def _feature(mapping, key, name):
    _require(mapping.get('tool') == key and mapping.get('count') == len(mapping['features']),
             'Wrong feature inventory')
    matches = [r for r in mapping['features'] if r['name'] == name]
    _require(len(matches) == 1, 'Missing or ambiguous action: ' + name)
    row = matches[0]
    _require(row['enabled'] and row['actionable'] and row['auto'], 'Action unavailable: ' + name)
    if name == 'Check':
        ok = row['kind'] == 'button' and row['feature'] == 'control:' + str(row['control'])
    else:
        ok = (row['kind'] == 'menu' and row['path'] == name
              and row['feature'] == 'menu:' + str(row['id']))
    _require(ok and sum(r['feature'] == row['feature'] for r in mapping['features']) == 1,
             'Feature identity mismatch')
    return row['feature']


def execute(key, source: Path, out: Path, call, check, log) -> dict:
    """Run exactly one pre-defined window plan. Unconfirmed posts never trigger replay."""
    _require(type(key) is str and key in _PLANS, 'Unsupported desktop Tools task')
    cls, plan = _PLANS[key]
    check()
    source, out = Path(source).absolute(), Path(out).absolute()
    run = re.fullmatch(r'InsideRun_[0-9]{8}_[0-9]{6}_([a-z0-9_]{8})', out.name)
    _require(run and out.is_dir() and out.resolve(strict=True) == out and not any(out.glob('*.TSC')),
             'Need a new InsideRun workspace')
    path = out / ('InsideR_' + run[1] + '.TSC')
    _require(source.suffix.lower() == '.tsc' and source.parent != out, 'Invalid R1 input')
    data = _file(source)
    titles = {n + ' - Schematic Editor' for n in (path.stem, path.name)}

    def rpc(method, **args):
        check()
        result = call(method, **args)
        check()
        return result

    def session():
        entries = rpc('tina_sessions')
        _require(len(entries) == 1 and entries[0]['visible'] and entries[0]['cls'] == 'TSchematicEditor',
                 'Expected one visible schematic editor')
        return _identity(entries[0])

    def guard(editor, *forms):
        _require(_file(source) == data == _file(path) and session() == editor,
                 'Editor or R1 copy changed')
        expected = {w['window']: w for w in (editor, *forms)}
        rows = rpc('tina_windows', pid=editor['pid'])
        seen = {}
        for r in rows:
            if r['cls'] in _IGNORED:
                continue
            if r['cls'] == 'TRedirectorWindow' and not r['title'] and forms and forms[-1]['cls']=='#32770':
                continue
            h = r['window']
            _require(h in expected and h not in seen and r['visible']
                     and _identity(r) == _identity(expected[h])
                     and r['cls'] == expected[h].get('cls', 'TSchematicEditor'),
                     'Unexpected or changed TINA surface')
            seen[h] = r
        active = (forms[-1] if forms else editor)['window']
        _require(seen.keys() == expected.keys() and seen[active]['enabled'], 'Target no longer active')

    start = session()
    _require(start['title'] not in titles, 'Test fixture already active')
    with path.open('xb') as f:
        f.write(data)
    guard(start)
    params = dict(pid=start['pid'], title=start['title'], path=path.name)
    preview = rpc('tina_open', **params)
    _require(preview.get('preview') == 'tina_open' and _identity(preview['target']) == start,
             'Copy preview changed')
    guard(start)
    opened = rpc('tina_open', **params, execute=True)
    editor = session()
    _require(editor == _identity(opened) == dict(start, title=editor['title']) and editor['title'] in titles,
             'Wrong test editor after open')
    guard(editor)
    route = 'tina_tools_' + key
    preview = rpc(route, **editor)
    target = preview['target']
    _require(preview.get('preview') == route and not preview.get('posted') and target['name'] == route
             and target['available'] and target['foreground'] and target['kind'] == 'open',
             'Tool unavailable or preview mismatch')
    log('TOOLS OPEN', key, path.name)
    guard(editor)
    result = rpc(route, **editor, execute=True)
    h = result.get('surface')
    _require(result.get('verified') and result.get('posted') and result.get('window_matched')
             and result.get('id') == target['id'] and result.get('ticket') and h and h['cls'] == cls
             and h['pid'] == editor['pid'] and h['window'] != editor['window']
             and result.get('close_action') in ('cancel', 'close_view'), 'Tool opening unconfirmed')
    args = dict(_identity(h), ticket=result['ticket'])
    actions = []
    for name in plan:
        guard(editor, h)
        feature = _feature(rpc('tina_inside_map', **args), key, name)
        request = dict(args, feature=feature, probe=True)
        preview = rpc('tina_inside_action', **request)
        _require(preview.get('preview') and not preview.get('posted'), 'Invalid action preview')
        log('TOOLS TEST', key, name)
        guard(editor, h)
        effect = rpc('tina_inside_action', **request, execute=True)
        _require(effect.get('verified') and effect.get('posted') and not effect.get('notice')
                 and not effect.get('error'), 'Action not confirmed: ' + name)
        if name == _SELECT:
            _require(effect.get('effect') == 'all_selected' and effect.get('restored')
                     and not effect.get('child'), 'Editor did not restore its blank buffer')
        else:
            child = effect.get('child')
            expected = 'filter_check_opened' if name == 'Check' else 'dialog_opened'
            _require(effect.get('effect') == expected and child and child['cls'] == _CHILD[name]
                     and child['pid'] == editor['pid'] and child['control'] == h['window']
                     and child['window'] not in (editor['window'], h['window']), 'Unexpected nested window')
            nested = dict(_identity(child), control=h['window'], ticket=args['ticket'])
            guard(editor, h, child)
            info = rpc('tina_inside_child', **nested)
            _require(info.get('can_cancel') and info.get('cls') == child['cls']
                     and not info.get('posted') and not info.get('validation') and not info.get('notice'),
                     'No recognized nested Cancel')
            guard(editor, h, child)
            closed = rpc('tina_inside_child', **nested, execute=True)
            _require(closed.get('verified') and closed.get('posted')
                     and closed.get('effect') == 'cancelled_child' and not closed.get('notice'),
                     'Nested cancellation not confirmed')
        guard(editor, h)
        actions.append(name)
        log('TOOLS VERIFIED', key, name)

    ready = rpc('tina_tools_close', **args)
    _require(ready.get('action') == result['close_action'] and not ready.get('confirm_required')
             and not ready.get('posted'), 'Unexpected close action')
    guard(editor, h)
    closed = rpc('tina_tools_close', **args, execute=True)
    follow = closed.get('followup')
    if follow:
        # Only the non-editing Find/Replace fixture may decline this precise blank-save prompt.
        _require(key == 'design_tool' and tuple(actions) == _FIND and closed.get('posted')
                 and not closed.get('closed') and closed.get('action') == 'cancel'
                 and follow.get('action') == _DECLINE and follow.get('cls') == 'TDesignToolConfDlg'
                 and follow.get('ticket') and follow['ticket'] != args['ticket'], 'Manual prompt review needed')
        prompt = dict(pid=editor['pid'], window=follow['window'], title='Confirm', cls=follow['cls'])
        question = dict(_identity(prompt), ticket=follow['ticket'])
        guard(editor, h, prompt)
        ready = rpc('tina_tools_close', **question)
        _require(ready.get('confirm_required') and ready.get('action') == _DECLINE
                 and not ready.get('posted'), 'Unexpected confirmation preview')
        guard(editor, h, prompt)
        closed = rpc('tina_tools_close', **question, confirm=_DECLINE, execute=True)
    _require(closed.get('posted') and closed.get('closed') and closed.get('verified')
             and closed.get('editor_restored') and not closed.get('followup'), 'Tool close unconfirmed')
    guard(editor)
    log('TOOLS RESTORED', key, len(actions))
    return dict(verified=True, key=key, actions=actions, editor=editor, fixture=path.name,
                editor_restored=True, declined_blank_save=bool(follow), inputs_unchanged=True)
