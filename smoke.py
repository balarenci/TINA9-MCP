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
""".split())
CONTROL = set("""
tina_param_verify tina_pick tina_batch tina_lab tina_toolbar tina_select_category
tina_hover tina_invoke tina_click tina_set_number tina_open tina_ac tina_export
""".split())
PROTOCOL = '2025-06-18'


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
    check(info['name'] and info['version'], 'Missing server identity')
    rpc('notifications/initialized', notify=True)
    tools = rpc('tools/list')['tools']
    expected = READ | CONTROL if control else READ
    check(len(tools) == len(expected) and {t['name'] for t in tools} == expected,
          'Unexpected tools for this mode')
    for tool in tools:
        schema = tool['inputSchema']
        check(schema['type'] == 'object' and schema.get('additionalProperties') is False,
              f'Loose input schema for {tool["name"]}')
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
