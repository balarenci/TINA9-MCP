r"""Offline, stdlib-only MCP checks. No TINA session or UI interaction required.

    python smoke.py python server.py
    python smoke.py .\dist\TINA9-MCP.exe

Both modes are tested against the supplied command. The only successful tool
calls are static reference queries and reads of an empty temporary workspace.
"""

import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread


READ = set("""
tina_sessions tina_windows tina_menu tina_controls tina_surfaces tina_dialogs
tina_category_profile tina_category tina_toolbar_list tina_icon_map
tina_param_profiles tina_param_results
tina_compatibility tina_analysis_list tina_dialog_values tina_property_read
tina_tools_list tina_tools_inspect
""".split())
CONTROL = set("""
tina_param_verify tina_pick tina_batch tina_lab tina_toolbar tina_select_category
tina_hover tina_invoke tina_click tina_set_number tina_open tina_ac tina_export
tina_analysis_open tina_dialog_select tina_dialog_check tina_property_open
tina_property_focus tina_property_stage tina_property_apply tina_save_copy tina_export_diagram
tina_tools_close tina_tools_renew tina_inside_map tina_inside_action tina_inside_child
tina_tools_diagram_window tina_tools_equation_editor tina_tools_interpreter
tina_tools_netlist_editor tina_tools_logic_design tina_tools_filter_design
tina_tools_flowchart_editor tina_tools_component_explorer tina_tools_component_bar_editor
tina_tools_find_component tina_tools_reread_symbol_database tina_tools_recompile_library
tina_tools_rebuild_library tina_tools_new_macro_wizard tina_tools_edit_macro_properties
tina_tools_export_macro tina_tools_design_tool tina_tools_pcb_component_wizard
tina_tools_footprint_name_editor tina_tools_renumber_components tina_tools_pcb_design
tina_tools_backannotate tina_tools_lock_schematic_editor tina_tools_dock_netlist_editor
tina_tools_protect_circuit tina_tools_unprotect_circuit
""".split())
PROTOCOL = '2025-06-18'
TOOLS_TOGGLE = {'tina_tools_lock_schematic_editor', 'tina_tools_dock_netlist_editor'}
TOOLS_CONFIRM = set("""
tina_tools_reread_symbol_database tina_tools_recompile_library tina_tools_rebuild_library
tina_tools_renumber_components tina_tools_backannotate tina_tools_protect_circuit
tina_tools_unprotect_circuit
""".split())


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def resolve_command(argv):
    if not argv or '--allow-control' in argv:
        raise SystemExit('Usage: python smoke.py <server.exe | python server.py>')
    exe = shutil.which(argv[0])
    check(exe, 'Server executable not found')
    # The server starts in a different directory to test bundled CSV resolution.
    args = [str(Path(a).resolve()) if Path(a).is_file() else a for a in argv[1:]]
    return [str(Path(exe).resolve()), *args]


def exercise(proc, control):
    inbox = Queue()

    def read():
        try:
            for line in proc.stdout:
                inbox.put(line)
        finally:
            inbox.put(None)

    reader = Thread(target=read, daemon=True)
    reader.start()
    seq = 0

    def rpc(method, params=None, *, notify=False, reject=False):
        nonlocal seq
        req = dict(jsonrpc='2.0', method=method, params=params or {})
        if not notify:
            seq += 1
            req['id'] = seq
        proc.stdin.write((json.dumps(req) + '\n').encode('utf-8'))
        proc.stdin.flush()
        if notify:
            return
        try:
            line = inbox.get(timeout=60 if seq == 1 else 15)
        except Empty:
            raise RuntimeError(f'Timeout waiting for {method} #{seq}') from None
        check(line, f'Server stopped before replying to {method} #{seq}')
        response = json.loads(line.decode('utf-8'))
        check(response.get('jsonrpc') == '2.0' and response.get('id') == seq,
              f'Unexpected stdout or response ID after {method}')
        check(('result' in response) != ('error' in response), 'Invalid JSON-RPC reply')
        if 'error' in response:
            check(reject and response['error']['code'] in (-32601, -32602),
                  f'Unexpected RPC error for {method}')
            return
        result = response['result']
        if method != 'tools/call':
            return result
        check(result.get('isError', False) is reject,
              f'Unexpected tool status for {params["name"]} #{seq}')
        content = result['content'][0]
        check(content['type'] == 'text' and content['text'], 'Missing MCP text payload')
        if not reject:
            return json.loads(content['text'])

    def call(name, *, reject=False, **kwargs):
        return rpc('tools/call', dict(name=name, arguments=kwargs), reject=reject)

    init = rpc('initialize', dict(protocolVersion=PROTOCOL, capabilities={},
                                  clientInfo=dict(name='tina9-smoke', version='1.0')))
    check(init['protocolVersion'] == PROTOCOL and 'tools' in init['capabilities'],
          'Initialization negotiation failed')
    info = init['serverInfo']
    check(info['name']=='tina9-local' and info['version']=='0.2.12-alpha.3',
          'Missing or unexpected server identity: '+str(info))
    rpc('notifications/initialized', notify=True)
    tools = rpc('tools/list')['tools']
    expected = READ | CONTROL if control else READ
    actual = {t['name'] for t in tools}
    check(len(tools) == len(actual) == (71 if control else 18) and actual == expected,
          f'Unexpected tool list: {len(tools)} entries, missing {sorted(expected-actual)}, '
          f'extra {sorted(actual-expected)}')
    for tool in tools:
        schema = tool['inputSchema']
        check(schema['type'] == 'object' and schema.get('additionalProperties') is False,
              f'Loose input schema for {tool["name"]}')
        name = tool['name']
        if name.startswith('tina_inside_'):
            needed={'pid','window','title','ticket'}
            if name=='tina_inside_action':needed.add('feature')
            if name=='tina_inside_child':needed.add('control')
            check(set(schema['required'])==needed,'Missing ticket or target in '+name)
            call(name,reject=True)
            call(name,reject=True,pid=1,window=2,title='Test',ticket=False)
        if not name.startswith('tina_tools_'):
            continue
        fields = schema['properties']
        required = set(schema['required'])
        target = {'pid': 'integer'}
        options = {}
        if name == 'tina_tools_list':
            options.update(query='string', offset='integer', limit='integer')
        else:
            target.update(window='integer', title='string')
        if name in ('tina_tools_renew','tina_tools_close'):
            target.update(ticket='string')
        if name == 'tina_tools_close':
            options.update(confirm='string')
        if name in CONTROL:
            options.update(execute='boolean')
        if name in TOOLS_TOGGLE:
            options.update(index='integer', expected='integer')
        if name in TOOLS_CONFIRM:
            options.update(confirm='string')
        check(required==set(target) and {k:v['type'] for k,v in fields.items()} == {**target,**options},
              f'Unexpected Tools schema for {name}: {schema}')
        # Only malformed requests. The server must reject each before session lookup.
        args = {k: {'integer':1, 'string':'sample', 'boolean':False}[fields[k]['type']]
                for k in required}
        call(name, reject=True)
        call(name, reject=True, **dict(args, pid=True))
        call(name, reject=True, **dict(args, unexpected='bad'))
        call(name, reject=True, **dict(args, execute='false'))
        if name == 'tina_tools_close':
            call(name, reject=True, **dict(args, ticket=42))
            call(name, reject=True, **dict(args, confirm=True))
        if name in TOOLS_TOGGLE:
            call(name, reject=True, **dict(args, index=True, expected=1))
        if name in TOOLS_CONFIRM:
            call(name, reject=True, **dict(args, confirm=True))
    categories = call('tina_category_profile')
    check(len(categories) == 14 and sum(int(c['visible_icons']) for c in categories) == 234,
          'Category count mismatch')
    icons = call('tina_icon_map', limit=300)
    profiles = call('tina_param_profiles', limit=300)
    keys = {r['icon_id'] for r in icons['items']}
    check(icons['total'] == profiles['total'] == len(keys) == 234 and
          keys == {r['icon_id'] for r in profiles['items']}, 'Incomplete profile mapping')
    check(sum(bool(r['model']) for r in profiles['items']) == 80, 'Picker count mismatch')
    result = call('tina_param_profiles', query='00-06')
    check(result['total'] == 1 and result['items'][0]['hint'] == 'Resistor',
          'Failed to find the resistor profile')
    status = call('tina_param_results', limit=1)
    check(status['total'] == status['summary']['pending'] == 234 and
          len(status['items']) == 1, 'Unexpected empty-workspace report')
    for name in ('tina_property_stage','tina_dialog_check','tina_save_copy','tina_analysis_open'):
        call(name,reject=True,pid=1)
    call('tina_missing_smoke_tool', reject=True)
    call('tina_param_profiles', reject=True, limit='1')
    call('tina_param_profiles', reject=True, limit=True)
    call('tina_param_profiles', reject=True, offset=-1)
    call('tina_icon_map', reject=True, unexpected=True)
    if not control:
        # No PID, title or execute flag. This cannot trigger a UI operation.
        call('tina_param_verify', reject=True)
    check(rpc('ping') == {}, 'Server did not recover after invalid arguments')
    proc.stdin.close()
    check(proc.wait(timeout=15) == 0, 'Server did not exit cleanly on stdin EOF')
    reader.join(timeout=3)
    check(not reader.is_alive() and inbox.get_nowait() is None, 'Extra output after EOF')
    return f"{info['name']} {info['version']}, {len(tools)} tools, {seq} replies"


def run(command, control):
    mode = 'control enabled' if control else 'read only'
    with TemporaryDirectory(prefix='tina9 smoke ') as tmp:
        work = Path(tmp) / 'empty'
        work.mkdir()
        env = dict(os.environ, TINA9_WORKSPACE=str(work), PYTHONDONTWRITEBYTECODE='1',
                   PYTHONIOENCODING='utf-8', TEMP=tmp, TMP=tmp, TMPDIR=tmp)
        env.pop('PYTHONPATH', None)
        argv = command + (['--allow-control'] if control else [])
        with (Path(tmp) / 'stderr.log').open('wb') as err:
            with subprocess.Popen(argv, cwd=tmp, env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=err) as proc:
                try:
                    detail = exercise(proc, control)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait(timeout=10)
        check(not any(work.iterdir()), 'A static query wrote to the workspace')
        print(f'PASS {mode}: {detail}')


if __name__ == '__main__':
    command = resolve_command(sys.argv[1:])
    for control in (False, True):
        run(command, control)
