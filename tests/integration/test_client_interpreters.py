"""
External interpreter import, notification, interrupt, and lifetime checks.
"""

import os
from pathlib import Path
import signal
import time

import pytest


@pytest.mark.parametrize('interpreter', ['cpython', 'ipython', 'ipython_wx'])
def test_terminal_interrupt_and_kill(run_isolated_python, interpreter):
    pytest.importorskip('pexpect')
    if interpreter.startswith('ipython'):
        pytest.importorskip('IPython')
    output = run_isolated_python(f"""
import json
import os
import signal
import sys
import time
from pathlib import Path
import pexpect
from ifigure._private.client_process import LocalProcess
from ifigure._private import client_protocol as protocol

args = ['-q'] if {interpreter!r} == 'cpython' else ['-m', 'IPython', '--no-banner', '--simple-prompt']
if {interpreter!r} == 'cpython':
    # Exercise the default console, including PyREPL on Python 3.13+.
    os.environ.pop('PYTHON_BASIC_REPL', None)
    os.environ['TERM'] = 'xterm-256color'
if {interpreter!r} == 'ipython_wx':
    args = ['-m', 'IPython', '--no-banner', '--colors=NoColor',
            '--TerminalInteractiveShell.simple_prompt=False']
    os.environ['PROMPT_TOOLKIT_NO_CPR'] = '1'
    os.environ['TERM'] = 'xterm-256color'
child = pexpect.spawn(sys.executable, args, encoding='utf-8', timeout=15)
process = None
prompt = r'>>> ' if {interpreter!r} == 'cpython' else r'In \\[\\d+\\]: '
prompt_number = 1
command_number = 0
def expect_prompt():
    global prompt_number
    if {interpreter!r} == 'ipython_wx':
        child.expect_exact('In [' + str(prompt_number) + ']:')
        prompt_number += 1
    else:
        child.expect(prompt)
def execute(source):
    global command_number
    if {interpreter!r} == 'cpython':
        command_number += 1
        suffix = 'done-' + str(command_number)
        # Split the marker so terminal echo cannot acknowledge execution.
        child.sendline(source + "; print('piscope-test-' + " + repr(suffix) + ", flush=True)")
        # PyREPL can redraw prompts before the submitted command finishes.
        # Match both together to retain command output in child.before.
        child.expect('piscope-test-' + suffix + r'[\\s\\S]*?' + prompt)
        return
    child.sendline(source)
    expect_prompt()
try:
    expect_prompt()
    if {interpreter!r} == 'cpython':
        execute("import time; from pathlib import Path; print('>>> ', flush=True); time.sleep(0.2); Path('command-finished').touch()")
        assert Path('command-finished').exists(), 'prompt matched before command completion'
    if {interpreter!r} == 'ipython_wx':
        execute('%gui wx')
        execute("import wx; external_app = wx.App(False); assert get_ipython().active_eventloop == 'wx'; print('wx-integration-ok')")
        assert 'wx-integration-ok' in child.before and 'Traceback' not in child.before, child.before
        # Let the input hook actually run before issuing another command.
        execute("from pathlib import Path; external_frame = wx.Frame(None); external_frame.Show(); wx.CallAfter(Path('wx-idle').touch)")
        deadline = time.monotonic() + 5
        while not Path('wx-idle').exists():
            assert time.monotonic() < deadline, 'wx input hook did not run'
            time.sleep(0.02)
    execute("from ifigure.interactive import launch; from ifigure._private import interactive_noapp as client; assert client._selected_session is None")
    execute("session = launch(); import json; from pathlib import Path; Path('identity.json').write_text(json.dumps([session.port, session.pid, session.application_id, session._identity.identity])); assert client._keep_session is False")
    port, pid, identity, birth = json.loads(Path('identity.json').read_text())
    process = LocalProcess(pid, birth)
    execute("from ifigure.interactive import figure, plot, savefig; figure(1); plot([1, 2, 3]); savefig('terminal.pdf', current_page=True)")
    execute("from PyPDF2 import PdfReader; assert len(PdfReader('terminal.pdf').pages) == 1; print('plot-export-ok')")
    assert 'plot-export-ok' in child.before and 'Traceback' not in child.before
    def call(command):
        return protocol.exchange('localhost', port, command, application_id=identity)
    call(('h', "Server().export_data(({{'exported_value': 91}}, 'probe', ''))"))
    child.expect('exported_value received from piScope')
    if {interpreter!r} == 'cpython':
        child.expect(prompt)
    execute("assert exported_value == 91; print('namespace-ok')")
    assert 'namespace-ok' in child.before and 'Traceback' not in child.before
    child.sendline("session._request(('h', \\"(open('busy-repl', 'w').close(), __import__('time').sleep(30))\\"))")
    deadline = time.monotonic() + 5
    while not Path('busy-repl').exists():
        assert time.monotonic() < deadline
        time.sleep(0.02)
    child.sendcontrol('c')
    try:
        child.expect('KeyboardInterrupt')
    except pexpect.EOF:
        child.close()
        if {interpreter!r} == 'ipython_wx' and child.signalstatus == signal.SIGINT:
            print('KNOWN_IPYTHON_WX_SIGINT_EXIT')
            sys.exit(0)
        raise
    expect_prompt()
    execute("session.kill(); print('kill-finished')")
    assert not process.is_alive()
    child.sendline('exit()')
    child.expect(pexpect.EOF)
finally:
    child.close(force=True)
    if process is not None:
        if process.is_alive():
            process.send_signal(signal.SIGKILL)
        process.close()
""")
    if 'KNOWN_IPYTHON_WX_SIGINT_EXIT' in output:
        pytest.xfail('IPython with a live wx event loop exits on SIGINT; '
                     'also reproduced without importing piScope')


def test_jupyter_namespace_interrupt_and_kernel_lifetime(tmp_path):
    jupyter = pytest.importorskip('jupyter_client')
    pytest.importorskip('ipykernel')
    from ifigure._private.client_process import LocalProcess
    from ifigure._private import client_protocol as protocol

    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, PYTHONPATH=str(root / 'python') + os.pathsep + os.environ.get('PYTHONPATH', ''),
               PISCOPERC=str(tmp_path / 'rc'), TMPDIR=str(tmp_path), PYTHONSTARTUP='')
    manager = jupyter.KernelManager()
    manager.start_kernel(cwd=tmp_path, env=env)
    client = manager.client()
    client.start_channels()
    process = None

    def execute(source):
        msg_id = client.execute(source)
        messages = []
        while True:
            message = client.get_iopub_msg(timeout=15)
            if message['parent_header'].get('msg_id') != msg_id:
                continue
            messages.append(message)
            assert message['msg_type'] != 'error', message['content']
            if message['msg_type'] == 'status' and message['content']['execution_state'] == 'idle':
                return messages

    try:
        client.wait_for_ready(timeout=20)
        execute("from ifigure.interactive import launch; from ifigure._private import interactive_noapp as backend; assert backend._selected_session is None")
        execute("session = launch(); import json; from pathlib import Path; Path('kernel-app.json').write_text(json.dumps([session.port, session.pid, session.application_id, session._identity.identity])); assert backend._keep_session is False")
        import json
        port, pid, identity, birth = json.loads((tmp_path / 'kernel-app.json').read_text())
        process = LocalProcess(pid, birth)
        assert process.is_alive()  # cell completion does not end ownership
        def call(command):
            return protocol.exchange('localhost', port, command, application_id=identity)
        call(('h', "Server().export_data(({'notebook_value': 73}, 'probe', ''))"))
        while True:
            notification = client.get_iopub_msg(timeout=10)
            text = notification['content'].get('text', '')
            if 'notebook_value received from piScope' in text:
                assert '\x1b' not in text and '>>> ' not in text
                break
        messages = execute("assert notebook_value == 73; print('namespace-ok')")
        text = ''.join(m['content'].get('text', '') for m in messages)
        assert 'namespace-ok' in text
        assert '\x1b' not in text and '>>> ' not in text
        # A notification arriving during cell execution also updates user_ns.
        running_id = client.execute("Path('cell-running').touch(); import time; time.sleep(0.5)")
        deadline = time.monotonic() + 5
        while not (tmp_path / 'cell-running').exists():
            assert time.monotonic() < deadline
            time.sleep(0.01)
        call(('h', "Server().export_data(({'during_cell': 74}, 'probe', ''))"))
        while True:
            message = client.get_iopub_msg(timeout=10)
            if (message['parent_header'].get('msg_id') == running_id and
                    message['msg_type'] == 'status' and
                    message['content']['execution_state'] == 'idle'):
                break
        execute("assert during_cell == 74")
        client.execute("session._request(('h', \"(open('busy-kernel', 'w').close(), __import__('time').sleep(30))\"))")
        deadline = time.monotonic() + 5
        while not (tmp_path / 'busy-kernel').exists():
            assert time.monotonic() < deadline
            time.sleep(0.02)
        manager.interrupt_kernel()
        while True:
            message = client.get_iopub_msg(timeout=10)
            if message['msg_type'] == 'error' and message['content']['ename'] == 'KeyboardInterrupt':
                break
        while True:
            message = client.get_iopub_msg(timeout=10)
            if message['msg_type'] == 'status' and message['content']['execution_state'] == 'idle':
                break
        execute("session.kill()")
        assert not process.is_alive()
        process.close()
        process = None
        execute("session = launch(); Path('kernel-app.json').write_text(json.dumps([session.port, session.pid, session.application_id, session._identity.identity]))")
        port, pid, identity, birth = json.loads((tmp_path / 'kernel-app.json').read_text())
        process = LocalProcess(pid, birth)
        manager.restart_kernel(now=False)
        client.wait_for_ready(timeout=20)
        assert not process.is_alive(), 'normal kernel restart retained owned piScope'
        process.close()
        process = None
        execute("from ifigure.interactive import launch; import json; from pathlib import Path; session = launch(); Path('kernel-app.json').write_text(json.dumps([session.port, session.pid, session.application_id, session._identity.identity]))")
        port, pid, identity, birth = json.loads((tmp_path / 'kernel-app.json').read_text())
        process = LocalProcess(pid, birth)
        manager.shutdown_kernel(now=False)
        deadline = time.monotonic() + 5
        while process.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not process.is_alive(), 'normal kernel shutdown retained owned piScope'
    finally:
        client.stop_channels()
        if manager.has_kernel:
            manager.shutdown_kernel(now=True)
        if process is not None:
            if process.is_alive():
                process.send_signal(signal.SIGKILL)
            process.close()
