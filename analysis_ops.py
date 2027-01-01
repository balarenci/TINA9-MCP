"""Inventory live Analysis entries and open verified setup forms only.

The English reference snapshot records opening and cancelling settings.
The labels are not evidence of a completed simulation or a tested button.
The command ID always comes from the current window, not the snapshot.
"""
from collections import Counter

import winui as ui


SETUP = {
    'Analysis/AC Analysis/AC Transfer Characteristic...': ('TACTransferDlg', (
        'TCheckBox Group Delay', 'TCheckBox Nyquist', 'TCheckBox Amplitude & Phase',
        'TCheckBox Phase', 'TCheckBox Amplitude', 'TGroupButton Logarithmic',
        'TGroupButton Linear', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Mode...': ('TAnalModeDlg', (
        'TCheckBox Separate cases in diagram', 'TRadioButton Parallel stepping',
        'TRadioButton Combinational stepping', 'TGroupButton Monte Carlo',
        'TGroupButton Worst Case', 'TGroupButton Parameter stepping',
        'TGroupButton Temperature stepping', 'TGroupButton Single', 'TBitBtn Help',
        'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Set Analysis Parameters...': ('TAnalParametersDlg', (
        'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/DC Analysis/DC Transfer Characteristic...': ('TDCTransferDlg', (
        'TCheckBox Enable hysteresis run', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/DC Analysis/Temperature Analysis...': ('TTempAnalDlg', (
        'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/AC Analysis/Time Function...': ('TACTimeFunctionDlg', (
        'TCheckBox Draw excitation', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Transient...': ('TTranAnalDlg', (
        'TGroupButton Zero initial values', 'TGroupButton Use initial conditions',
        'TGroupButton Calculate operating point', 'TCheckBox Draw excitation', 'TBitBtn Help',
        'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Steady State Solver...': ('TSteadyStateAnalDlg', (
        'TBitBtn Options...', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
        'TGroupButton Broyden update Jacobian', 'TGroupButton Finite-difference Jacobian',
        'TGroupButton Transient', 'TCheckBox Draw excitation', 'TGroupButton Gear',
        'TGroupButton Trapezoidal', 'TGroupButton Zero initial values',
        'TGroupButton Use initial conditions', 'TGroupButton Calculate operating point',
    )),
    'Analysis/Fourier Analysis/Fourier Series...': ('THarmonicDistorsionDlg', (
        'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn Calculate',
        'TGroupButton Zero initial values', 'TGroupButton Use initial conditions',
        'TGroupButton Calculate operating point',
    )),
    'Analysis/Fourier Analysis/Fourier Spectrum...': ('TFrequencySpectrumDlg', (
        'TGroupButton Spectrum', 'TGroupButton Spectral density',
        'TGroupButton Zero initial values', 'TGroupButton Use initial conditions',
        'TGroupButton Calculate operating point', 'TCheckBox Amplitude',
        'TCheckBox Energy spectrum', 'TCheckBox Imaginary part', 'TCheckBox Real part',
        'TCheckBox Phase', 'TCheckBox Complex Amplitude', 'TCheckBox Phase correction',
        'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Noise Analysis...': ('TNoiseAnalDlg', (
        'TCheckBox Signal to Noise', 'TCheckBox Total Noise', 'TCheckBox Input Noise',
        'TCheckBox Output Noise', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
    'Analysis/Options...': ('TAnalysisOptionDlg', (
        'TCheckBox Filter enabled', 'TCheckBox Enable instant diagram drawing',
        'TCheckBox Matrix compilation', 'TCheckBox Enable run time statistics',
        'TGroupButton Gear', 'TGroupButton Trapezoidal', 'TButton Advanced...',
        'TCheckBox Enable VHDL mixed mode', 'TCheckBox Enable digital engine 6.x',
        'TCheckBox Compile packages at startup', 'TCheckBox Generate synthetisable code',
        'TCheckBox Enable MCU Code debugger', 'TCheckBox Remember diagram settings',
        'TCheckBox Stress analysis enabled',
        'TCheckBox Disable warnings for large size analysis results',
        'TCheckBox Save all analysis results', 'TCheckBox Enable glitch control',
        'TCheckBox Show warnings', 'TGroupButton Message', 'TGroupButton Percentage Bar',
        'TGroupButton Detailed', 'TBitBtn Help', 'TBitBtn Cancel', 'TBitBtn OK',
    )),
}
NOTICES = {
    'Analysis/AC Analysis/Network Analysis...',
    'Analysis/Optimization/DC Optimization...',
    'Analysis/Optimization/DC Optimization (Transfer)...',
    'Analysis/Optimization/Temperature...',
    'Analysis/Optimization/AC Optimization...',
    'Analysis/Optimization/AC Optimization (Transfer)...',
}


def _ready(w):
    return bool(ui.visible(w) and ui.u.IsWindowEnabled(w) and not ui.u.IsIconic(w))


def _other_forms(w):
    # The editor may have visible helper HWNDs without children.
    return [h for h in ui.top() if h != w and
            (ui.children(h) or ui.caption(h, 1) in ('#32770', 'TMessageForm', 'TDFWindow'))]


def catalog(w):
    """Return one record per live Analysis menu entry. No commands are sent."""
    ui.require(w == ui.editor and ui.pid(w) == ui.process
               and ui.caption(w, 1) == 'TSchematicEditor', 'Expected the session editor')
    actions = list(ui.actions(w))
    paths = Counter(r[0] for r in actions)
    ids = Counter(r[1] for r in actions)
    ready = _ready(w) and not _other_forms(w)
    foreground = ui.u.GetForegroundWindow() == w
    rows = []
    for path, ident, key, enabled, supported in actions:
        if not path.startswith('Analysis/'):
            continue
        cls, buttons = SETUP.get(path, ('', ()))
        evidence = ('setup_open_cancel' if cls else
                    'notice_only' if path in NOTICES else 'unverified')
        reason = (evidence if not cls else
                  'ambiguous' if paths[path] != 1 or ids[ident] != 1 else
                  'unsupported' if not supported or not 0 < ident < 65536 else
                  'disabled' if not enabled else
                  'editor_blocked' if not ready else '')
        rows.append(dict(path=path, id=ident, shortcut=key, enabled=bool(enabled),
                         supported=bool(supported), evidence=evidence, expected_class=cls,
                         reference_buttons=list(buttons), foreground=foreground,
                         can_preview=not reason, can_open=not reason and foreground,
                         blocked_by=reason or ('' if foreground else 'not_foreground')))
    return rows


def _route(w, a):
    ui.require(a['pid'] == ui.process and w == a['window'] and a['title']
               and ui.caption(w) == a['title'], 'Editor, process or title changed')
    rows = [r for r in catalog(w) if r['path'] == a['path']]
    ui.require(len(rows) == 1, 'Expected one exact live Analysis menu path')
    row = rows[0]
    ui.require(row['can_preview'], 'Setup unavailable: ' + row['blocked_by'])
    return row


def open_dialog(w, a, controls):
    """Open a setup form and return visible controls. Never run or dismiss it."""
    row = _route(w, a)
    if not a.get('execute'):
        return dict(preview=True, target=row, posted=False, confirmed=False)
    ui.require(row['can_open'], 'Bring the schematic editor to the foreground')
    before = set(ui.top())
    current = _route(w, a)
    ui.require(current == row and ui.u.GetForegroundWindow() == w and
               ui.caption(w) == a['title'], 'Editor or menu changed')
    ui.post(w, 273, row['id'])

    def detect():
        h = ui.u.GetForegroundWindow()
        if h == w or not h:
            return None
        ui.require(ui.pid(h) == ui.process and h not in before,
                   'Unexpected foreground window after command. Inspect windows before retrying.')
        if not _ready(h):
            return None
        ui.require(ui.caption(h, 1) == row['expected_class'],
                   'Unexpected form or notice. Nothing confirmed or dismissed.')
        others = _other_forms(w)
        ui.require(not any(x != h for x in others), 'Several forms visible. Inspect manually.')
        title = ui.caption(h)
        if not title or h not in others:
            return None
        items = list(controls(h, False))
        active = [k for k in items if k['visible'] and k['enabled']]
        cancel = [k for k in active if k['cls'] == 'TBitBtn' and k['label'] == 'Cancel']
        ui.require(len(cancel) < 2, 'Duplicate Cancel controls on the new setup form')
        if not cancel:
            return None
        ui.require(_ready(h) and ui.pid(h) == ui.process and ui.u.GetForegroundWindow() == h
                   and ui.caption(h) == title and ui.caption(h, 1) == row['expected_class'],
                   'Dialog changed while reading controls')
        buttons = {k['cls'] + ' ' + k['label'] for k in active}
        return dict(window=h, pid=ui.process, title=title, cls=row['expected_class'],
                    controls=items, cancel_control=cancel[0]['control'],
                    missing_reference_buttons=[s for s in row['reference_buttons']
                                               if s not in buttons])

    dialog = ui.wait(detect, 'Command sent. No verified setup form. Inspect windows before retrying.', 6)
    return dict(path=row['path'], posted=True, confirmed=False, dialog=dialog)
