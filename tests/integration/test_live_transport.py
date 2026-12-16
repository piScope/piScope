"""
Transport checks against a test-owned piScope application.
"""

import os

import pytest


def test_live_transport(run_isolated_python):
    run_isolated_python("""
import os
import pickle
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from ifigure._private import interactive_noapp as client
from ifigure._private import client_protocol as protocol

session = client.launch()
port, pid = session.port, session.pid
try:
    identity = session.application_id
    info = client._probe('localhost', port)
    assert info['application_id'] == identity
    assert info['pid'] == pid and info['ready']
    assert session._process.stdout is None

    def call(command):
        return protocol.exchange('localhost', port, command, application_id=identity)

    assert call(('h', 'None')) is None
    for command in [('h', '1 / 0'), ('g', 'missing_command', (), {}),
                    ('f', 'missing_command', (), {}), ('unknown',),
                    ('h', 'lambda: None')]:
        try:
            call(command)
        except protocol.RemoteError as error:
            assert error.details['type']
            assert error.details['message']
        else:
            raise AssertionError('remote failure was hidden: ' + repr(command))
        assert call(('h', '6 * 7')) == 42

    # A refused attachment must preserve the selected application.
    with socket.socket() as closed_port:
        closed_port.bind(('127.0.0.1', 0))
        other_port = closed_port.getsockname()[1]
    try:
        client.connect(other_port)
    except OSError:
        pass
    else:
        raise AssertionError('connect accepted a closed port')
    assert client._selected_session is session
    assert session.application_id == identity
    assert session._process.pid == pid
    assert client.get('None') is None
    bad_exe = Path('failed-launch').resolve()
    bad_exe.write_text('#!/bin/sh\\nexit 7\\n')
    bad_exe.chmod(0o700)
    try:
        client.launch(exe=str(bad_exe))
    except RuntimeError:
        pass
    else:
        raise AssertionError('launch accepted an exited process')
    assert client._selected_session is session
    assert session.application_id == identity
    assert session._process.pid == pid
    assert call(('h', '6 * 7')) == 42
    call(('t', '_transport_value = 42'))

    # An attached interpreter can send ordinary commands without launching.
    attached = subprocess.run([sys.executable, '-c', '''
from unittest.mock import patch
from ifigure._private import interactive_noapp as client
import sys
with patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')):
    session = client.connect(int(sys.argv[1]))
    assert session._process is None
    assert client.get('_transport_value') == 42
''', str(port)], capture_output=True, text=True, timeout=8)
    assert attached.returncode == 0, attached.stdout + attached.stderr

    # Enter a known busy interval on the GUI thread, then probe over the socket.
    errors = []
    busy_path = str(Path.cwd() / 'busy-started')
    def busy():
        try:
            call(('t', f"import time; open({busy_path!r}, 'w').close(); time.sleep(2.5)"))
        except BaseException as error:
            errors.append(error)
    worker = threading.Thread(target=busy)
    worker.start()
    deadline = time.monotonic() + 5
    while not Path('busy-started').exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert Path('busy-started').exists()
    assert worker.is_alive()
    assert client._probe('localhost', port)['application_id'] == identity
    assert worker.is_alive(), 'probe waited for GUI execution'
    worker.join(5)
    assert not errors
    assert call(('h', '6 * 7')) == 42
finally:
    client.shutdown()
""")


@pytest.mark.skipif(not hasattr(os, 'pidfd_open'), reason='Linux pidfd cleanup')
def test_retained_application_can_write_after_launcher_exit(run_isolated_python):
    run_isolated_python("""
import json
import os
import signal
import subprocess
import sys
from ifigure._private import client_protocol as protocol

launcher = subprocess.run([sys.executable, '-c', '''
import atexit
import json
from ifigure._private import interactive_noapp as client
session = client.launch()
port, pid = session.port, session.pid
print(json.dumps(dict(port=port, pid=pid, identity=session.application_id)))
'''], capture_output=True, text=True, timeout=35)
assert launcher.returncode == 0, launcher.stdout + launcher.stderr
info = json.loads(launcher.stdout)
pidfd = os.pidfd_open(info['pid'])
try:
    result = protocol.exchange('localhost', info['port'], ('c',),
                               application_id=info['identity'], timeout=2)
    assert result['pid'] == info['pid']
    # Exceed normal pipe capacity after the interpreter that launched it exits.
    written = protocol.exchange('localhost', info['port'],
        ('h', "__import__('os').write(1, b'x' * 131072)"),
        application_id=info['identity'], timeout=2)
    assert written == 131072
finally:
    signal.pidfd_send_signal(pidfd, signal.SIGKILL)
    os.close(pidfd)
""")
