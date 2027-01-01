"""Offline replay. No desktop handles, TINA process or project files required."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import sys

import desktop_jobs as jobs


def sweep():
    lines = []
    for i in range(1, 7):
        lines.append(f'*Frequency Vout1[{i}]-abs Vout1[{i}]-phase Vout2[{i}]-abs Vout2[{i}]-phase')
        lines.extend(f'{n+1} 1 0 1 0' for n in range(601))
    return '\n'.join(lines).encode()


DATA = sweep()
DIGEST = jobs._numeric_digest(DATA)


def window(number, cls, title):
    return dict(window=number, pid=9, title=title, cls=cls, visible=True, enabled=True)


class Replay:
    def __init__(self, root):
        self.root = root
        self.editor = window(4, 'TSchematicEditor', 'Noname - Schematic Editor')
        self.chart = window(5, 'TDFWindow', 'Noname - AC Ampli9')
        self.opened = []
        self.calls = []
        self.v = '2.2k'
        self.pending = ''
        self.dialog = window(6, 'TSchPropertyEditor', 'R1 - Resistor')
        self.data = DATA
        self.second = None
        self.sweep_log = lambda text: text
        self.closed = False
        self.change = lambda *_: None

    def __call__(self, name, **a):
        self.calls.append(name)
        self.change(name, a)
        if name == 'tina_sessions':
            return [dict(self.editor)]
        if name == 'tina_windows':
            return [dict(self.editor)] + [dict(w) for w in self.opened if w['visible'] or a['hidden']]
        if name == 'tina_open':
            path = self.root / a['path']
            assert path.is_file() and a['title'] == self.editor['title']
            self.editor.update(title=path.stem + jobs._TITLE)
            return dict(self.editor)
        if name in ('tina_ac', 'tina_export_diagram'):
            if name == 'tina_ac':
                assert self.chart not in self.opened
                self.opened.append(self.chart)
                data, n = self.data, 1
            else:
                assert self.opened == [self.chart] and a['window'] == self.chart['window']
                data, n = self.second or self.data, 2
            path = self.root / ('run_%08d' % n) / 'current.txt'
            path.parent.mkdir()
            path.write_bytes(data)
            log = path.with_name('run.log')
            if name == 'tina_ac' and self.sweep_log:
                lines = ['Sweep target ' + self.editor['title'],
                         'Command &Analysis/&AC Analysis/&AC Transfer Characteristic... 167',
                         'AC dialog ready', 'Confirm AC Transfer Characteristic TBitBtn OK',
                         'AC dialog closed; waiting for a new chart',
                         'Diagram ' + self.chart['title'] + " [(414, '&File/&Export/As &Text...')]",
                         'Command &File/&Export/As &Text... 414', 'File ' + str(path),
                         'Confirm Save diagram1 Button 保存(&S)',
                         f'Export {path} {len(data)} bytes 3606 numeric lines']
                log.write_text(self.sweep_log('\n'.join(lines) + '\n'), encoding='utf-8')
            return dict(file=str(path), bytes=len(data), chart_title=self.chart['title'],
                        numeric_rows_detected=True, log=str(log))
        if name == 'tina_menu':
            return dict(items=[dict(path='File/Close', enabled=True, supported=True)])
        if name == 'tina_invoke':
            if a['path'] == 'File/Close':
                assert self.opened == [self.chart] and a['window'] == self.chart['window']
                self.opened.clear()
                self.closed = True
            else:
                assert a['path'] == 'Edit/Select All' and a['window'] == 4
            return dict(posted=True)
        if name in ('tina_property_open', 'tina_property_read'):
            if name == 'tina_property_open':
                assert not self.opened and a['ref'] == 'R1' and a['icon'] == '00-06'
                self.editor.update(enabled=False)
                self.opened.append(self.dialog)
            return dict(self.dialog, selection_verified=True, matches_expected=True, value=self.v,
                        control=31, field='Resistance [Ohm]')
        if name == 'tina_property_stage':
            assert a['before'] == self.v and a['control'] == 31
            self.pending = a['value']
            return dict(staged=True, confirmed=False, value=self.pending, control=31)
        if name in ('tina_property_apply', 'tina_click'):
            if name == 'tina_property_apply':
                assert self.pending and a['before'] == self.pending
                self.v = '1k' if self.pending == '1000' else self.pending
            else:
                assert a['label'] == 'Cancel' and a['control'] == 42
            self.editor.update(enabled=True)
            self.opened.clear()
            return dict(dialog_closed=True, editor=4, editor_title=self.editor['title'])
        if name == 'tina_controls':
            return dict(total=1, items=[dict(cls='TBitBtn', label='Cancel', enabled=True, control=42)])
        if name == 'tina_save_copy':
            path = self.root / 'copy_00000001' / 'Drawing_copy_00000001.TSC'
            path.parent.mkdir()
            raw = self.v.encode()
            path.write_bytes(raw)
            self.editor.update(title=path.stem + jobs._TITLE)
            return dict(path=str(path.relative_to(self.root)), window=4, title=self.editor['title'],
                        bytes=len(raw), saved=True, sha256=sha256(raw).hexdigest())
        raise AssertionError('Unexpected tool ' + name)


class Jobs(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.out = self.root / 'job'
        self.out.mkdir()
        self.inputs = self.root / 'inputs'
        self.inputs.mkdir()
        self.api = Replay(self.out)
        self.log, self.check = Mock(), Mock()
        digests = {}
        for action in jobs.HASHES:
            raw = action.encode()
            (self.inputs / (action + '.TSC')).write_bytes(raw)
            digests[action] = sha256(raw).hexdigest()
        for p in (patch.dict(jobs.HASHES, digests), patch.dict(jobs._BASELINES, ac_a=DIGEST, ac_b=DIGEST),
                  patch.object(jobs.time, 'sleep', return_value=None)):
            p.start()
            self.addCleanup(p.stop)

    def job(self, action='ac_a', **params):
        return jobs.execute(action, params, self.inputs / (action + '.TSC'), self.out,
                            self.api, self.check, self.log)

    def test_cursor_move_resumes_only_before_edit(self):
        def move(name,a):
            if name=='tina_property_stage' and self.api.calls.count(name)==1:
                raise RuntimeError('tina_property_stage Pointer moved')
        self.api.change=move
        with patch.object(jobs,'_idle_dialog') as idle:
            r=self.job('resistor',ohms=3300)
        self.assertTrue(r['verified'])
        self.assertEqual(idle.call_count,1)
        self.assertEqual(r['evidence']['cursor_recoveries'],1)
        self.assertEqual(self.api.calls.count('tina_property_apply'),1)
        self.assertEqual(self.api.calls.count('tina_save_copy'),1)

    def test_cursor_move_different_value_stops(self):
        def move(name,a):
            if name=='tina_property_stage':
                self.api.v='5k'
                raise RuntimeError('tina_property_stage Pointer moved')
        self.api.change=move
        with patch.object(jobs,'_idle_dialog'):
            r=self.job('resistor',ohms=3300)
        self.assertFalse(r['verified'])
        self.assertEqual(r['reason'],'field_changed_after_pause')
        self.assertEqual(self.api.calls.count('tina_property_stage'),1)
        self.assertNotIn('tina_property_apply',self.api.calls)

    def test_cursor_state_retry_limit(self):
        def move(name,a):
            if name=='tina_property_stage':
                raise RuntimeError('tina_property_stage Pointer moved')
        self.api.change=move
        with patch.object(jobs,'_idle_dialog'):
            r=self.job('resistor',ohms=3300)
        self.assertFalse(r['verified'])
        self.assertEqual(self.api.calls.count('tina_property_stage'),3)
        self.assertNotIn('tina_save_copy',self.api.calls)

    def test_schema(self):
        for bad in (True, 100., '1000', 99, 100001, None):
            with self.assertRaises(ValueError):
                self.job('resistor', ohms=bad)
        for name, params in (('ac_a', {'path':'elsewhere'}), ('ac_b', {'ohms':200}),
                             ('resistor', {}), ('shell', {}), ('resistor', {'ohms':200, 'file':'other'})):
            with self.assertRaises(ValueError):
                self.job(name, **params)
        for n in (100, 100000):
            self.assertEqual(jobs.validate('resistor', dict(ohms=n)), dict(ohms=n))
        self.assertFalse(self.api.calls)

    def test_a_twice_exported_and_closed(self):
        answer = self.job()
        self.assertTrue(answer['verified'] and self.api.closed)
        self.assertRegex(answer['editor']['title'], r'^SweepA_[0-9a-f]{8} - Schematic Editor$')
        self.assertEqual(answer['evidence']['points'], 3606)
        self.assertEqual(len(set(answer['evidence']['files'])), 2)
        self.assertEqual(self.api.calls.count('tina_ac'), 1)
        self.assertEqual(self.api.calls.count('tina_export_diagram'), 1)
        self.assertEqual(self.api.calls.count('tina_invoke'), 1)

    def test_b_utf16_second_export(self):
        self.api.second = DATA.decode().encode('utf-16')
        answer = self.job('ac_b')
        self.assertTrue(answer['verified'])
        self.assertTrue(answer['editor']['title'].startswith('SweepB_'))

    def test_compares_baseline_for_each_job(self):
        with patch.dict(jobs._BASELINES, ac_b='0'*64):
            result = self.job('ac_b')
        self.assertEqual(result['reason'], 'reference_mismatch')
        self.assertFalse(self.api.closed)

    def test_second_export_drift_does_not_close(self):
        self.api.second = DATA.replace(b' 1 0 1 0', b' 1 0 9 0', 1)
        answer = self.job()
        self.assertFalse(answer['verified'] or self.api.closed)
        self.assertEqual(answer['status'], 'review')
        self.assertIsNone(answer['editor'])

    def test_invalid_table(self):
        for broken in (b'1 2 3', DATA.replace(b'Vout2[2]', b'Other[2]'),
                       DATA.replace(b' 1 0 1 0', b' 1 0 nan 0', 1)):
            with self.assertRaises(RuntimeError):
                jobs._numeric_digest(broken)

    def test_foreign_window_prevents_a_command(self):
        self.api.opened.append(window(8, '#32770', 'Unexpected'))
        self.assertFalse(self.job()['verified'])
        self.assertNotIn('tina_open', self.api.calls)

    def test_chart_handle_already_existed_hidden(self):
        self.api.opened.append(dict(self.api.chart, visible=False))
        def change(name, _):
            if name == 'tina_ac':
                self.api.opened.clear()
        self.api.change = change
        self.assertEqual(self.job()['reason'], 'unexpected_chart')
        self.assertFalse(self.api.closed)

    def reuse(self, old='Noname - AC Ampli8', **changes):
        prior = dict(self.api.chart, visible=False, title=old)
        prior.update(changes)
        self.api.opened.append(prior)
        def change(name, _):
            if name == 'tina_ac':
                self.api.opened.clear()
        self.api.change = change

    def test_reused_hidden_ac_with_new_title_and_proof(self):
        self.reuse()
        result = self.job('ac_b')
        self.assertTrue(result['verified'] and result['evidence']['reused_hidden_chart'])
        self.assertTrue(result['evidence']['chart_closed'] and self.api.closed)
        self.assertEqual(result['evidence']['exports_verified'], 2)
        self.assertEqual(self.api.calls.count('tina_invoke'), 1)
        self.assertEqual(self.api.calls.count('tina_ac'), 1)

    def test_empty_hidden_ac_with_proof(self):
        self.reuse('')
        result = self.job()
        self.assertTrue(result['verified'] and self.api.closed)

    def reject_chart(self):
        result = self.job('ac_b')
        self.assertFalse(result['verified'] or self.api.closed)
        self.assertEqual(result['status'], 'review')
        evidence = result['evidence']
        self.assertTrue(evidence['baseline_match'])
        self.assertEqual(evidence['exports_verified'], 1)
        self.assertEqual(len(evidence['files']), 1)
        self.assertNotIn('repeat_equal', evidence)
        self.assertNotIn('tina_export_diagram', self.api.calls)
        self.assertNotIn('tina_invoke', self.api.calls)
        return result

    def test_preexisting_user_chart_not_touched(self):
        self.reuse('user file - AC Ampli1')
        result = self.reject_chart()
        self.assertNotIn('user file', repr(result))

    def test_preexisting_visible_diagram_blocks_open(self):
        self.reuse(visible=True)
        self.assertEqual(self.job()['reason'], 'pending_window')
        self.assertNotIn('tina_open', self.api.calls)

    def test_reused_handle_wrong_class_blocked(self):
        self.reuse('', cls='TFrmUserDocument')
        self.reject_chart()

    def test_reused_handle_wrong_process_blocked(self):
        self.reuse('', pid=23)
        self.reject_chart()

    def test_unknown_new_title_preserves_first_export_only(self):
        self.api.chart['title'] = 'Untitled user document'
        self.reject_chart()

    def test_reused_diagram_requires_existing_run_log(self):
        self.reuse()
        self.api.sweep_log = None
        self.reject_chart()

    def test_reused_diagram_requires_same_new_title_in_log(self):
        self.reuse()
        self.api.sweep_log = lambda text:text.replace('Ampli9', 'Ampli8')
        self.reject_chart()

    def test_reused_diagram_requires_matching_sweep_document(self):
        self.reuse()
        self.api.sweep_log = lambda text:text.replace('SweepB_', 'SweepA_')
        self.reject_chart()

    def test_reused_diagram_requires_same_export_path_and_row_count(self):
        self.reuse()
        self.api.sweep_log = lambda text:text.replace('current.txt', 'other.txt').replace('3606', '601')
        self.reject_chart()

    def test_log_change_after_second_export_prevents_close(self):
        self.reuse()
        previous = self.api.change
        def change(name, args):
            previous(name, args)
            if name == 'tina_menu':
                next(self.out.glob('run_*/run.log')).write_text('changed')
        self.api.change = change
        result = self.job('ac_b')
        self.assertEqual(result['reason'], 'digest_changed')
        self.assertFalse(self.api.closed)
        self.assertNotIn('tina_invoke', self.api.calls)

    def test_popup_before_close_stops_all_writes(self):
        def change(name, _):
            if name == 'tina_menu':
                self.api.opened.append(window(8, 'TMessageForm', 'Unknown'))
        self.api.change = change
        self.assertFalse(self.job()['verified'])
        self.assertNotIn('tina_invoke', self.api.calls)

    def test_native_close_checks_owner_and_identity(self):
        editor, chart = jobs._identity(self.api.editor), jobs._identity(self.api.chart)
        native = SimpleNamespace(GetWindow=lambda *_: 7, GetForegroundWindow=lambda:5,
                                 IsIconic=lambda _:False, IsWindowEnabled=lambda _:True, IsWindowVisible=lambda _:True)
        ui = SimpleNamespace(u=native, chart=lambda h:h == 5, pid=lambda _:9,
                             caption=lambda h, cls=False: {4:('TSchematicEditor' if cls else editor['title']),
                                                          5:chart['title'], 7:'TApplication'}[h], post=Mock())
        with patch.dict(sys.modules, winui=ui):
            jobs._native_close(editor, chart, self.check)
            ui.post.assert_called_once_with(5, 16)
            self.assertFalse(hasattr(ui, 'process'))
            native.GetWindow = lambda h, _:7 if h==4 else 8
            with self.assertRaises(RuntimeError):
                jobs._native_close(editor, chart, self.check)
            ui.post.assert_called_once_with(5, 16)

    def test_resistor_after_save_reopens_and_rechecks(self):
        answer = self.job('resistor', ohms=1000)
        self.assertTrue(answer['verified'])
        self.assertEqual(answer['evidence']['reopened'], '1k')
        self.assertEqual(self.api.calls.count('tina_open'), 2)
        self.assertEqual(self.api.calls.count('tina_property_read'), 3)
        self.assertEqual(self.api.calls.count('tina_property_apply'), 1)
        self.assertTrue(answer['editor']['title'].startswith('ReadR_'))

    def test_unchanged_resistor_saves_but_does_not_claim_change(self):
        answer = self.job('resistor', ohms=2200)
        self.assertTrue(answer['verified'])
        self.assertFalse(answer['evidence']['changed'])
        self.assertNotIn('tina_property_stage', self.api.calls)

    def test_document_changed_before_edit(self):
        def change(name, _):
            if name == 'tina_property_read':
                self.api.editor['title'] = 'Other'
        self.api.change = change
        self.assertFalse(self.job('resistor', ohms=1200)['verified'])
        self.assertNotIn('tina_property_stage', self.api.calls)

    def test_on_disk_copy_changed_during_stage_stops_before_apply(self):
        def change(name, _):
            if name == 'tina_property_stage':
                next(self.out.glob('ProbeR_*.TSC')).write_bytes(b'unexpected')
        self.api.change = change
        self.assertEqual(self.job('resistor', ohms=1500)['reason'], 'digest_changed')
        self.assertNotIn('tina_property_apply', self.api.calls)

    def test_reopened_wrong_value(self):
        def change(name, args):
            if name == 'tina_open' and args['path'].startswith('ReadR_'):
                self.api.v = '1k'
        self.api.change = change
        self.assertFalse(self.job('resistor', ohms=3400)['verified'])
        self.assertEqual(self.api.calls.count('tina_property_apply'), 1)

    def test_stops_without_retry_or_error_echo(self):
        def change(name, _):
            if name == 'tina_property_apply':
                raise RuntimeError('private dialog contents')
        self.api.change = change
        answer = self.job('resistor', ohms=1200)
        self.assertEqual(answer['status'], 'review')
        self.assertNotIn('private', repr(answer))
        self.assertEqual(self.api.calls.count('tina_property_apply'), 1)
        self.assertNotIn('tina_save_copy', self.api.calls)

    def test_stop_propagates_without_further_commands(self):
        self.api.change = lambda name,_: setattr(self.check, 'side_effect', InterruptedError()) if name=='tina_open' else None
        with self.assertRaises(InterruptedError):
            self.job()
        self.assertEqual(self.api.calls[-1], 'tina_open')

    def test_wrong_fixture_or_nonempty_job(self):
        (self.inputs / 'ac_a.TSC').write_bytes(b'wrong')
        self.assertFalse(self.job()['verified'])
        (self.out / 'original').write_text('untouched')
        self.assertFalse(self.job('ac_b')['verified'])
        self.assertFalse(self.api.calls)

    def test_rejects_foreign_artifact(self):
        answer = dict(file=str(self.root / 'run_12345678' / 'current.txt'), bytes=4)
        with self.assertRaises(RuntimeError):
            jobs._artifact(self.out, answer)


if __name__ == '__main__':
    import unittest
    unittest.main()
