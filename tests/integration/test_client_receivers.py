"""
Interactive receiver ownership and internal-shell export after receiver failure.
"""


def test_receiver_replacement_script_attach_and_dead_export(run_isolated_python):
    run_isolated_python("""
import json
import signal
import subprocess
import sys
from ifigure._private.client_process import LocalProcess
from ifigure._private import client_protocol as protocol
sys.ps1 = '>>> '
from ifigure import interactive as api

session = api.launch()
process = LocalProcess(session.pid, session._identity.identity)
port = session.port
identity = session.application_id
child = None
def call(command):
    return protocol.exchange('localhost', port, command, application_id=identity)
def receiver():
    return call(('h', 'Server.server.receiver'))
try:
    import time
    # Client exports must complete without a modal notification.
    setup = '''
from unittest.mock import patch
from ifigure._private.client_execution import remote_errors
def export_for_test(obj, data):
    with patch('ifigure.widgets.dialog.message',
               side_effect=AssertionError('Client export opened a dialog')):
        obj._export_shell(data, 'probe', '')
def gui_export_for_test(obj):
    with patch('ifigure.widgets.dialog.message', return_value='ok') as notification:
        token = remote_errors.set(False)
        try:
            obj._export_shell({'gui_probe': 43}, 'probe', '')
        finally:
            remote_errors.reset(token)
        notification.assert_called_once()
        assert notification.call_args.args[2:] == ('Export', 0)
'''
    call(('h', 'exec(' + repr(setup) + ', globals())'))
    obj = api.plot([1, 2, 3])
    call(('h', "export_for_test(" + obj.object_path + ", {'external_probe': 17})"))
    deadline = time.monotonic() + 2
    while 'external_probe' not in globals() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert external_probe == 17
    original = receiver()
    assert original[2] == session._receiver.token
    script = subprocess.run([sys.executable, '-c', '''
import sys
from ifigure.interactive import connect
session = connect(int(sys.argv[1]))
assert session._receiver is None
session.disconnect()
''', str(port)], capture_output=True, text=True, timeout=5)
    assert script.returncode == 0, script.stderr
    assert receiver() == original
    child = subprocess.Popen([sys.executable, '-c', '''
import json
import sys
sys.ps1 = '>>> '
from ifigure.interactive import connect
session = connect(int(sys.argv[1]))
print(json.dumps(session._receiver.token), flush=True)
input()
''', str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True)
    new_token = json.loads(child.stdout.readline())
    assert receiver()[2] == new_token
    session.disconnect()
    assert receiver()[2] == new_token
    child.kill()
    child.wait()
    # A dead receiver must not prevent the normal internal-shell export.
    del sys.ps1
    viewer = api.connect(port)
    plot = api.plot([1, 2, 3])
    api.execute("from ifigure.server import export_for_test; export_for_test(" +
                plot.object_path + ", {'receiver_probe': 42})")
    assert call(('h', 'receiver_probe')) == 42
    assert receiver() is None
    call(('h', 'gui_export_for_test(' + plot.object_path + ')'))
    assert call(('h', 'gui_probe')) == 43
finally:
    if child is not None and child.poll() is None:
        child.kill()
        child.wait()
    if process.is_alive():
        process.send_signal(signal.SIGKILL)
    process.close()
    api.detach()
""")
