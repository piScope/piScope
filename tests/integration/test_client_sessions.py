"""
Session ownership, lifecycle, and interrupted requests against disposable apps.
"""

import pytest


def test_session_selection_and_stale_handles(run_isolated_python):
    run_isolated_python("""
import socket
from unittest.mock import patch
from ifigure import interactive as api
from ifigure._private import interactive_noapp as client
from ifigure._private.client_process import LocalProcess

a = api.launch()
a_process = LocalProcess(a.pid, a._identity.identity)
b = None
try:
    assert a.owned and a.is_alive()
    assert a._receiver is None
    assert api.connect(a.port) is a and a.owned
    viewer = api.figure()
    assert viewer.session is a
    assert a.status()['pid'] == a.pid
    with socket.socket() as refused:
        refused.bind(('localhost', 0))
        port = refused.getsockname()[1]
    try:
        api.connect(port)
    except OSError:
        pass
    else:
        raise AssertionError('failed connect accepted')
    assert api.connect(a.port) is a
    b = api.launch()
    assert not a.owned and not a.is_alive()
    assert a_process.is_alive()
    for operation in [lambda: viewer.plot([1, 2]), lambda: a.status(),
                      lambda: api.property(viewer)]:
        try:
            operation()
        except RuntimeError:
            pass
        else:
            raise AssertionError('invalidated handle used')
    b.kill()
    with patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')):
        try:
            api.plot([1, 2])
        except RuntimeError:
            pass
        else:
            raise AssertionError('plot after disconnect accepted')
    attached = api.connect(a.port)
    assert not attached.owned
    attached.disconnect()
    assert a_process.is_alive()
finally:
    if b is not None and b._valid:
        b.kill()
    if a_process.is_alive():
        import signal
        a_process.send_signal(signal.SIGKILL)
    a_process.close()
""")


def test_quit_rules_and_nonterminating_signal(run_isolated_python):
    run_isolated_python("""
import signal
from ifigure import interactive as api
from ifigure._private import client_protocol as protocol

session = api.launch()
try:
    session.kill(signal=0)
    assert session.is_alive() and session.owned
    session._request(('h', 'wx.GetApp().TopWindow.set_proj_saved(False)'))
    assert session.status()['modified']
    try:
        session.quit()
    except protocol.RemoteError as error:
        assert 'unsaved' in str(error)
    else:
        raise AssertionError('unsaved quit accepted')
    port = session.port
    session.disconnect()
    session = api.connect(port)
    try:
        session.quit()
    except RuntimeError as error:
        assert 'Attached' in str(error)
    else:
        raise AssertionError('attached quit accepted')
    session.quit(force=True)
    assert not session.is_alive()
finally:
    if session._valid:
        session.kill()

session = api.launch()
try:
    session._request(('h', 'wx.GetApp().TopWindow.set_proj_saved(True)'))
    session.quit()
    assert not session.is_alive()
finally:
    if session._valid:
        session.kill()
""")


def test_interrupt_then_attached_kill_while_gui_busy(run_isolated_python):
    run_isolated_python("""
import os
import signal
import threading
import time
from pathlib import Path
from ifigure import interactive as api
from ifigure._private import client_protocol as protocol

owner = api.launch()
port = owner.port
owner.disconnect()
session = api.connect(port)
errors = []
def interrupt_after_execution_starts():
    try:
        deadline = time.monotonic() + 5
        while not Path('busy').exists():
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert session.is_alive()
    except BaseException as error:
        errors.append(error)
    finally:
        os.kill(os.getpid(), signal.SIGINT)
worker = threading.Thread(target=interrupt_after_execution_starts)
worker.start()
try:
    try:
        session._request(('h', "(open('busy', 'w').close(), __import__('time').sleep(30))"))
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError('wait was not interrupted')
    worker.join(6)
    assert not errors, errors
    assert session.is_alive()
    session.kill()
    assert not session.is_alive()
finally:
    worker.join(6)
    if session._valid:
        session.kill()
""")


@pytest.mark.parametrize('context,policy,disconnect,retained', [
    ('script', None, False, True),
    ('interactive', None, False, False),
    ('script', False, False, False),
    ('interactive', True, False, True),
    ('script', False, True, True),
    ('interactive', False, True, True),
])
def test_owner_exit_policy(run_isolated_python, context, policy, disconnect, retained):
    run_isolated_python(f"""
import json
import signal
import subprocess
import sys
import time
from ifigure._private.client_process import LocalProcess
source = '''
import json
import sys
if {context!r} == 'interactive':
    sys.ps1 = '>>> '
from ifigure import interactive as api
session = api.launch()
api.figure(keep_session={policy!r}) if {policy!r} is not None else api.figure()
session._request(('h', 'wx.GetApp().TopWindow.set_proj_saved(False)'))
print(json.dumps(dict(pid=session.pid, identity=session._identity.identity, port=session.port)), flush=True)
if {disconnect!r}:
    session.disconnect()
'''
# Hold the launcher open until we have acquired the child's stable process handle.
source = source + '\\ninput()'
launcher = subprocess.Popen([sys.executable, '-c', source], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
process = None
try:
    info = json.loads(launcher.stdout.readline())
    process = LocalProcess(info['pid'], info['identity'])
    output, errors = launcher.communicate('\\n', timeout=12)
    assert launcher.returncode == 0, output + errors
    assert process.is_alive() is {retained!r}
finally:
    if launcher.poll() is None:
        launcher.kill()
        launcher.wait()
    if process is not None:
        if process.is_alive():
            process.send_signal(signal.SIGKILL)
        process.close()
""")


def test_execution_timeout_retains_identity_and_separate_client_can_kill(run_isolated_python):
    run_isolated_python("""
import subprocess
import sys
from ifigure import interactive as api
from ifigure._private import client_protocol as protocol

session = api.launch()
try:
    session.execution_timeout = 0.1
    try:
        session._request(('h', "__import__('time').sleep(30)"))
    except protocol.OutcomeUnknown:
        pass
    else:
        raise AssertionError('execution timeout did not return control')
    assert session.is_alive() and session.owned
    # A separate script can attach and reset the process while GUI work continues.
    result = subprocess.run([sys.executable, '-c', '''
import sys
from ifigure.interactive import connect
session = connect(int(sys.argv[1]))
assert not session.owned
session.kill()
''', str(session.port)], capture_output=True, text=True, timeout=6)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not session.is_alive()
finally:
    if session._valid:
        session.kill()
""")
