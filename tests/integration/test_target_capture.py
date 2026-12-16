"""
Background capture timing and cancellation against a busy GUI thread.
"""


def test_capture_waits_for_gui_without_blocking_attachment(run_isolated_python):
    run_isolated_python('''
import subprocess
import sys
import threading
import time
from pathlib import Path
from ifigure import interactive as api
s = api.launch(targeting='gui')
child = None
errors = []
def busy():
    try:
        source = "from pathlib import Path; import time; Path('busy').touch()\\nwhile not Path('release').exists():\\n    time.sleep(.01)\\nifigure.interactive.figure(2)"
        s._request(('h', 'exec(' + repr(source) + ', globals())'))
    except BaseException as error:
        errors.append(error)
try:
    api.figure(1)
    worker = threading.Thread(target=busy)
    worker.start()
    deadline = time.monotonic() + 5
    while not Path('busy').exists():
        assert time.monotonic() < deadline
        time.sleep(.01)
    source = """
import sys
from ifigure import interactive as api
s = api.connect(int(sys.argv[1]))
assert s.targeting == 'fixed'
print('connected', flush=True)
obj = api.plot([11, 22])
print(obj.get_figbook().get_full_path(), flush=True)
s.disconnect()
"""
    child = subprocess.Popen([sys.executable, '-c', source, str(s.port)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert child.stdout.readline().strip() == 'connected'
    assert worker.is_alive(), 'connect waited for the GUI'
    Path('release').touch()
    output, error = child.communicate(timeout=8)
    assert child.returncode == 0, error
    assert output.strip() == 'proj.book2'
    worker.join(5)
    assert not errors
finally:
    if child is not None and child.poll() is None:
        child.kill()
        child.wait()
    s.kill()
''')


def test_cancel_capture_on_mode_change_and_disconnect(run_isolated_python):
    run_isolated_python('''
import threading
import time
from pathlib import Path
from ifigure import interactive as api
s = api.launch(targeting='gui')
errors = []
def busy():
    try:
        s._request(('h', "exec(\\"import time; open('busy', 'w').close(); time.sleep(1.5)\\", globals())"))
    except BaseException as error:
        errors.append(error)
try:
    a = api.figure(1)
    worker = threading.Thread(target=busy)
    worker.start()
    deadline = time.monotonic() + 5
    while not Path('busy').exists():
        assert time.monotonic() < deadline
        time.sleep(.01)
    api.connect(s.port, targeting='fixed')
    capture = s._capture
    api.connect(s.port, targeting='gui')
    capture.thread.join(3)
    assert not capture.thread.is_alive()
    assert s.targeting == 'gui' and s._target_state is None
    worker.join(5)
    assert not errors
    assert api.aviewer()._reference['id'] == a._reference['id']
    api.connect(s.port, targeting='fixed')
    capture = s._capture
    port = s.port
    s.disconnect()
    capture.thread.join(3)
    assert not capture.thread.is_alive()
    s = api.connect(port, targeting='gui')
    # No viewer: capture does not invent a figure.
    s._request(('h', "exec('wx.GetApp().TopWindow.close_figurebook(); wx.GetApp().TopWindow.aviewer=None', globals())"))
    count = s.figures()
    api.connect(port, targeting='fixed')
    assert api.aviewer() is None
    assert s.figures() == count
finally:
    s.kill()
''')
