"""Three fixed, single-attempt local tests. No user-supplied paths or commands."""
from decimal import Decimal
from hashlib import sha256
from math import isfinite
from pathlib import Path
import re
import secrets
import stat
import struct
import time


# Per-site AC fixture fingerprints are not shipped. None is a disabled
# profile, never a wildcard. The public direct-mode AC tools are unaffected.
HASHES = {
    'ac_a': None,
    'ac_b': None,
    'resistor': 'eb4044f7cf707a34892a173a418e0478c4e629710ca6d6155ad85c4b762ed5f0',
}
# SHA-256 of the six original 601-row sweeps, packed as big-endian binary64.
# The reference files and their local paths stay outside the controller package.
_BASELINES = {
    'ac_a': None,
    'ac_b': None,
}
_PREFIX = {'ac_a': 'SweepA', 'ac_b': 'SweepB', 'resistor': 'ProbeR'}
_IGNORE = {'TApplication', 'THintWindow', 'TBorderWindow', 'TPUtilWindow',
           'SysShadow', 'tooltips_class32', 'TTooltipWindow'}
_TITLE = ' - Schematic Editor'
_AC_TITLE = re.compile(r'Noname - AC Ampli[1-9][0-9]{0,8}')


def validate(action, params):
    if type(action) is not str or action not in HASHES or not HASHES[action] or type(params) is not dict:
        raise ValueError('Invalid desktop test')
    if action == 'resistor':
        if (set(params) != {'ohms'} or type(params['ohms']) is not int
                or not 100 <= params['ohms'] <= 100000):
            raise ValueError('Expected integer ohms from 100 to 100000')
    elif params:
        raise ValueError('Sweep takes no parameters')
    return dict(params)


class _Review(RuntimeError):
    pass


def _require(ok, reason):
    if not ok:
        raise _Review(reason)


def _plain(p):
    return not (p.is_symlink() or getattr(p.lstat(), 'st_file_attributes', 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _read(path, digest=None):
    _require(_plain(path) and path.is_file() and path.stat().st_nlink == 1
             and 0 < path.stat().st_size <= 4_000_000, 'unexpected_file')
    data = path.read_bytes()
    _require(not digest or sha256(data).hexdigest() == digest, 'digest_changed')
    return data


def _artifact(root, answer, drawing=False):
    path = Path(answer['path' if drawing else 'file'])
    if not path.is_absolute():
        path = root / path
    folder = path.parent
    expected = 'Drawing_' + folder.name + '.TSC' if drawing else 'current.txt'
    _require(folder.parent == root and path.name == expected and
             re.fullmatch(('copy_' if drawing else 'run_') + r'[a-z0-9_]{8}', folder.name)
             and _plain(folder) and path.resolve(strict=True) == path, 'unexpected_output')
    data = _read(path)
    _require(len(data) == answer['bytes'], 'size_changed')
    return path, data


def _numeric_digest(data):
    encoding = 'utf-16' if data.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
    lines = [line.split() for line in data.decode(encoding).splitlines() if line.strip()]
    _require(len(lines) == 6 * 602, 'unexpected_sweep_dimensions')
    digest = sha256()
    for idx in range(6):
        offset = idx * 602
        fields = ['*Frequency'] + [f'{name}[{idx+1}]-{kind}'
                                   for name in ('Vout1', 'Vout2') for kind in ('abs', 'phase')]
        _require(lines[offset] == fields, 'unexpected_signal_order')
        previous = 0.
        for parts in lines[offset+1:offset+602]:
            values = tuple(float(x.replace(',', '.')) for x in parts)
            _require(len(values) == 5 and all(map(isfinite, values)) and values[0] > previous,
                     'invalid_sweep_row')
            previous = values[0]
            digest.update(struct.pack('>5d', *values))
    return digest.hexdigest()


def _reuse_proof(previous, editor, chart, export, path, size):
    """Only accept a fresh sweep on a formerly hidden, unnamed TINA diagram."""
    _require(previous['cls'] == 'TDFWindow' and previous['visible'] is False
             and previous['pid'] == editor['pid'] == chart['pid']
             and previous['window'] == chart['window'] and previous['title'] != chart['title']
             and (previous['title'] == '' or _AC_TITLE.fullmatch(previous['title']))
             and _AC_TITLE.fullmatch(chart['title']), 'unexpected_chart')
    log = path.with_name('run.log')
    _require(export.get('log') == str(log) and _plain(log) and log.stat().st_size <= 32768,
             'missing_sweep_evidence')
    raw = _read(log)
    lines = raw.decode('utf-8-sig').splitlines()
    # The first export comes from winui.sweep. A standalone export of an existing
    # diagram has no sweep target or AC confirmation, even if its numbers match.
    _require(len(lines) == 10 and lines[0] == 'Sweep target ' + editor['title']
             and re.fullmatch(r'Command &Analysis/&AC Analysis/&AC Transfer Characteristic\.\.\. \d+', lines[1])
             and lines[2:5] == ['AC dialog ready', 'Confirm AC Transfer Characteristic TBitBtn OK',
                                'AC dialog closed; waiting for a new chart']
             and lines[5].startswith('Diagram ' + chart['title'] + ' [') and lines[5].endswith(']')
             and re.fullmatch(r'Command &File/&Export/As &Text\.\.\. \d+', lines[6])
             and lines[7] == 'File ' + str(path) and lines[8].startswith('Confirm Save diagram')
             and lines[9] == f'Export {path} {size} bytes 3606 numeric lines',
             'sweep_evidence_mismatch')
    return log, sha256(raw).hexdigest()


def _identity(item):
    return {key: item[key] for key in ('pid', 'window', 'title')}


def _matches(editor, path):
    return editor['title'] in (path.stem + _TITLE, path.name + _TITLE)


def _value(text, ohms):
    m = re.fullmatch(r'(\d+(?:[.,]\d+)?(?:[Ee][+-]?\d{1,3})?)\s*(k?)', text.strip())
    return bool(m and Decimal(m[1].replace(',', '.')) * (1000 if m[2] else 1) == ohms)


def _native_close(editor, chart, check):
    """Equivalent to winui.export_chart(close=True), only for the new, verified chart."""
    import winui as ui
    w, h, pid = chart['window'], editor['window'], editor['pid']
    owner = ui.u.GetWindow(w, 4)
    check()
    _require(ui.pid(w) == ui.pid(h) == pid and ui.caption(h, 1) == 'TSchematicEditor'
             and ui.caption(h) == editor['title'] and ui.caption(w) == chart['title']
             and ui.chart(w) and ui.u.GetForegroundWindow() == w and not ui.u.IsIconic(w)
             and ui.u.IsWindowVisible(h) and ui.u.IsWindowVisible(w) and ui.u.IsWindowEnabled(w)
             and (owner == h or (owner and owner == ui.u.GetWindow(h, 4)
                                  and ui.pid(owner) == pid and ui.caption(owner, 1) == 'TApplication')),
             'chart_identity_changed')
    # A stdio server has its own process state. Never alter another local binding.
    _require(getattr(ui, 'process', pid) == pid, 'wrong_process')
    temporary = not hasattr(ui, 'process')
    try:
        if temporary:
            ui.process = pid
        ui.post(w, 16)
    finally:
        if temporary:
            del ui.process


def _idle_dialog(h,check):
    import ctypes
    from ctypes import wintypes
    import winui as ui
    point=wintypes.POINT()
    last=None
    quiet=0
    for _ in range(150):
        check()
        w=h['window']
        _require(ui.pid(w)==h['pid'] and ui.caption(w,1)=='TSchPropertyEditor'
                 and ui.caption(w)==h['title'],'resistor_changed')
        current=(point.x,point.y) if ui.u.GetCursorPos(ctypes.byref(point)) else None
        if current and current==last and ui.u.GetForegroundWindow()==w and ui.u.IsWindowEnabled(w):
            quiet+=1
            if quiet>=15:return
        else:
            quiet=0
        last=current
        time.sleep(.22)
    raise _Review('pointer_not_idle')


class _Job:
    def __init__(self, action, source, out, call, check, log):
        self.action, self.source, self.root = action, source, out
        self.call, self.check, self.log = call, check, log
        self.step = 'input'
        self.evidence = {}
        self.editor = None
        self.token = secrets.token_hex(4)
        self.inputs = {source: HASHES[action]}

    def guard_files(self):
        self.check()
        for path, digest in self.inputs.items():
            _require(_plain(path.parent) and path.parent.resolve(strict=True) == path.parent,
                     'input_directory_changed')
            _read(path, digest)
        self.check()

    def rpc(self, name, **args):
        self.check()
        if args.get('execute'):
            self.step = name
            self.guard_files()
            self.log('EXEC', name)
            self.check()
        result = self.call(name, **args)
        self.check()
        return result

    def session(self):
        rows = self.rpc('tina_sessions')
        _require(len(rows) == 1 and rows[0]['visible'] and rows[0]['cls'] == 'TSchematicEditor',
                 'ambiguous_editor')
        e = _identity(rows[0])
        if self.editor:
            _require((e['pid'], e['window']) == (self.editor['pid'], self.editor['window']),
                     'editor_changed')
        return e

    def windows(self, extra=None, hidden=False):
        e = self.editor
        _require(self.session() == e, 'document_changed')
        rows = self.rpc('tina_windows', pid=e['pid'], hidden=hidden)
        visible = [r for r in rows if r['visible'] and r['cls'] not in _IGNORE]
        sheets = [r for r in visible if r['cls'] == 'TSchematicEditor']
        _require(len(sheets) == 1 and _identity(sheets[0]) == e, 'editor_not_visible')
        others = [r for r in visible if r['cls'] != 'TSchematicEditor']
        if not extra:
            _require(not others and sheets[0]['enabled'], 'pending_window')
        else:
            _require(len(others) == 1 and others[0]['cls'] == extra and others[0]['enabled']
                     and others[0]['pid'] == e['pid'], 'unexpected_dialog')
            if extra == 'TSchPropertyEditor':
                _require(not sheets[0]['enabled'], 'not_modal')
            return _identity(others[0])
        snapshot = {r['window']: dict(r) for r in rows}
        _require(len(snapshot) == len(rows), 'duplicate_window')
        return snapshot

    def open_copy(self, raw, prefix):
        path = self.root / f'{prefix}_{self.token}.TSC'
        self.check()
        with path.open('xb') as dst:
            dst.write(raw)
        self.inputs[path] = sha256(raw).hexdigest()
        self.windows()
        _require(_read(path) == raw, 'working_copy_changed')
        reply = self.rpc('tina_open', pid=self.editor['pid'], title=self.editor['title'],
                         path=path.name, execute=True)
        time.sleep(.45)
        e = self.session()
        _require(e == _identity(reply) and _matches(e, path), 'unexpected_open_document')
        self.editor = e
        self.windows()
        return path

    def sweep(self):
        before = self.windows(hidden=True)
        existing = set(self.root.iterdir())
        e = self.editor
        first = self.rpc('tina_ac', pid=e['pid'], title=e['title'], execute=True)
        path1, data1 = _artifact(self.root, first)
        _require(path1.parent not in existing, 'old_export')
        digest = _numeric_digest(data1)
        self.evidence.update(points=3606, series=6, points_per_series=601,
                             baseline_match=digest == _BASELINES[self.action], numeric_sha256=digest,
                             files=[path1.relative_to(self.root).as_posix()], chart_closed=False)
        _require(digest == _BASELINES[self.action], 'reference_mismatch')
        self.evidence.update(first_hz=1, last_hz=520, exports_verified=1)
        self.inputs[path1] = sha256(data1).hexdigest()
        chart = self.windows('TDFWindow')
        _require(_AC_TITLE.fullmatch(chart['title']), 'unexpected_chart')
        prior = before.get(chart['window'])
        if prior is not None:
            log, fingerprint = _reuse_proof(prior, e, chart, first, path1, len(data1))
            self.inputs[log] = fingerprint
            self.log('AC', self.action, 'verified reuse of hidden diagram')
        self.evidence['reused_hidden_chart'] = prior is not None
        _require(self.windows('TDFWindow') == chart, 'chart_changed')
        second = self.rpc('tina_export_diagram', **chart, execute=True)
        path2, data2 = _artifact(self.root, second)
        _require(path1 != path2 and path2.parent not in existing and second['chart_title'] == chart['title']
                 and second['numeric_rows_detected'] and _numeric_digest(data2) == digest
                 and _read(path1) == data1, 'repeat_export_mismatch')
        self.inputs[path2] = sha256(data2).hexdigest()
        self.evidence.update(repeat_equal=True, exports_verified=2)
        self.evidence['files'].append(path2.relative_to(self.root).as_posix())
        self.log('AC', self.action, '3606 rows matched twice')
        menu = self.rpc('tina_menu', pid=e['pid'], window=chart['window'], query='File/Close')
        close = [r for r in menu['items'] if r['path'] == 'File/Close']
        _require(self.windows('TDFWindow') == chart, 'chart_changed')
        self.step = 'close_chart'
        if close:
            _require(len(close) == 1 and close[0]['enabled'] and close[0]['supported'], 'close_unavailable')
            posted = self.rpc('tina_invoke', **chart, path='File/Close', execute=True)
            _require(posted['posted'], 'close_not_posted')
        else:
            self.log('CLOSE', 'new verified AC window')
            _native_close(e, chart, self.guard_files)
        time.sleep(.6)
        self.windows()
        self.evidence['chart_closed'] = True

    def read_r(self, expected):
        self.windows()
        e = self.editor
        _require(self.rpc('tina_invoke', **e, path='Edit/Select All', execute=True)['posted'],
                 'not_selected')
        time.sleep(.38)
        self.windows()
        data = self.rpc('tina_property_open', **e, icon='00-06', ref='R1',
                        probe=True, before=str(expected), execute=True)
        h = self.windows('TSchPropertyEditor')
        _require(data['matches_expected'] and data['selection_verified'] and
                 h['title'] == data['title'] == 'R1 - Resistor' and h['window'] == data['window'],
                 'unexpected_resistor')
        args = dict(h, icon='00-06', ref='R1')
        v = self.rpc('tina_property_read', **args)
        _require(v['field'] == data['field'] == 'Resistance [Ohm]' and v['control'] == data['control']
                 and v['value'] == data['value'] and _value(v['value'], expected), 'resistance_mismatch')
        return h, dict(args, field=v['field'], control=v['control']), v['value']

    def cancel_read(self, h):
        controls = self.rpc('tina_controls', pid=h['pid'], window=h['window'], limit=300)
        buttons = [r for r in controls['items'] if r['cls'] in ('TButton', 'TBitBtn', 'TApBitBtn')
                   and r['label'] == 'Cancel' and r['enabled']]
        _require(len(buttons) == 1 and controls['total'] == len(controls['items'])
                 and self.windows('TSchPropertyEditor') == h, 'cancel_unavailable')
        self.rpc('tina_click', **h, control=buttons[0]['control'], label='Cancel', execute=True)
        time.sleep(.42)
        self.windows()

    def stage_r(self,h,args,before,ohms):
        for attempt in range(3):
            self.guard_files()
            _require(self.windows('TSchPropertyEditor') == h,'resistor_changed')
            try:
                return self.rpc('tina_property_stage', **args, before=before, value=str(ohms), execute=True)
            except RuntimeError as err:
                # This exact lab.move guard runs before the first WM_CHAR. Unknown
                # errors, submission timeouts and failed Apply are never retried.
                if str(err)!='tina_property_stage Pointer moved' or attempt==2:
                    raise
                self.log('WAIT cursor moved before entry, verify field before retry',attempt+1)
                _idle_dialog(h,self.check)
                self.guard_files()
                _require(self.windows('TSchPropertyEditor')==h,'resistor_changed')
                current=self.rpc('tina_property_read',**h,icon='00-06',ref='R1')
                _require(current['field']==args['field'] and current['control']==args['control']
                         and current['value']==before,'field_changed_after_pause')
                self.evidence['cursor_recoveries']=attempt+1

    def resistor(self, ohms):
        h, args, before = self.read_r(2200)
        self.evidence.update(before=before, requested_ohms=ohms)
        if ohms != 2200:
            _require(self.windows('TSchPropertyEditor') == h, 'resistor_changed')
            stage = self.stage_r(h,args,before,ohms)
            _require(stage['staged'] and not stage['confirmed'] and stage['value'] == str(ohms)
                     and stage['control'] == args['control'] and self.windows('TSchPropertyEditor') == h,
                     'stage_mismatch')
            applied = self.rpc('tina_property_apply', **args, before=stage['value'], execute=True)
            _require(applied['dialog_closed'] and applied.get('editor') == self.editor['window']
                     and applied.get('editor_title') == self.editor['title'], 'apply_unconfirmed')
            time.sleep(.35)
            h, _, after = self.read_r(ohms)
        else:
            after = before
        self.cancel_read(h)
        self.evidence.update(after=after, changed=ohms != 2200)
        saved = self.rpc('tina_save_copy', **self.editor, execute=True)
        path, data = _artifact(self.root, saved, drawing=True)
        digest = sha256(data).hexdigest()
        e = self.session()
        _require(saved['saved'] and digest == saved['sha256'] and saved['window'] == e['window']
                 and saved['title'] == e['title'] and _matches(e, path), 'save_unconfirmed')
        self.editor = e
        self.inputs[path] = digest
        reopened = self.open_copy(data, 'ReadR')
        h, _, value = self.read_r(ohms)
        self.cancel_read(h)
        _require(_read(reopened, digest) == _read(path, digest), 'saved_drawing_changed')
        self.evidence.update(reopened=value, copy_digest=digest, file=path.relative_to(self.root).as_posix())
        self.log('R1', 'reopened', ohms, 'ohms')

    def run(self, params):
        self.check()
        _require(self.source.name == self.action + '.TSC' and self.source.parent.name == 'inputs'
                 and _plain(self.source.parent) and self.root.is_dir() and _plain(self.root)
                 and not any(self.root.iterdir()), 'invalid_workspace')
        self.root = self.root.resolve(strict=True)
        raw = _read(self.source, HASHES[self.action])
        self.editor = self.session()
        first = self.open_copy(raw, _PREFIX[self.action])
        if self.action == 'resistor':
            self.resistor(params['ohms'])
        else:
            self.sweep()
        self.step = 'final_check'
        _require(_read(first) == raw == _read(self.source), 'test_input_changed')
        self.windows()
        return dict(verified=True, status='verified', editor=dict(self.editor), evidence=self.evidence)


def execute(action, params, source: Path, out: Path, call, check, log) -> dict:
    """Controller validates the foreground sheet and binds the initial session before entry."""
    params = validate(action, params)
    job = _Job(action, source, out, call, check, log)
    try:
        return job.run(params)
    except InterruptedError:
        raise
    except (RuntimeError, OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError) as exc:
        reason = str(exc) if isinstance(exc, _Review) else type(exc).__name__
        log('REVIEW', job.step, reason)
        return dict(verified=False, status='review', editor=None, step=job.step,
                    reason=reason, evidence=job.evidence)
