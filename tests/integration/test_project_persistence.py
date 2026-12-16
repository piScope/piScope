"""
Normal project saving retains numerical data after the original client exits.
"""


def test_normal_save_reopen_in_independent_application(run_isolated_python):
    writer = '''
import json
import time
from pathlib import Path
import numpy as np
from ifigure import interactive as p
s = p.launch(targeting='fixed')
try:
    Path('writer.json').write_text(json.dumps([s.pid, s._identity.identity]))
    v = p.figure(1)
    x = np.linspace(-2., 3., 17)
    line = v.plot(x, x**3 - 2*x)
    line.rename('saved_line')
    v.addpage()
    v.showpage(1)
    image = v.image(np.arange(12.).reshape(3, 4))
    image.rename('saved_image')
    v.set_keep_data_in_tree(True)
    v.close()
    path = str(Path('normal.pfz').resolve())
    # Exercise the ordinary GUI Save As callback, supplying only its filename.
    s.execute("import wx; from unittest.mock import patch; from ifigure.utils.mp_tarzip import MPTarzip")
    s.execute("with patch('ifigure.widgets.dialog.write', return_value=%r):\\n    wx.GetApp().TopWindow.onSaveAs(None)" % path)
    deadline = time.monotonic() + 10
    while s._request(('h', 'MPTarzip.worker is not None')):
        assert time.monotonic() < deadline, 'save worker did not finish'
        time.sleep(0.05)
    assert Path(path).is_file()
finally:
    s.quit(force=True)
'''
    run_isolated_python(f'''
import json
import subprocess
import sys
from pathlib import Path
import numpy as np
from ifigure import interactive as p
from ifigure._private.client_process import LocalProcess
result = subprocess.run([sys.executable, '-c', {writer!r}],
                        capture_output=True, text=True, timeout=25)
assert result.returncode == 0, result.stdout + result.stderr
pid, birth = json.loads(Path('writer.json').read_text())
try:
    process = LocalProcess(pid, birth)
except ProcessLookupError:
    pass
else:
    try:
        assert not process.is_alive(), 'original application is still running'
    finally:
        process.close()
s = p.launch(filename=str(Path('normal.pfz').resolve()), targeting='fixed')
try:
    v = s.get_figure(1)
    assert v.num_page() == 2
    line = v.get_page(0).get_axes(0).get_child(name='saved_line')
    expected_x = np.linspace(-2., 3., 17)
    np.testing.assert_array_equal(line.getvar('x'), expected_x)
    np.testing.assert_array_equal(line.getvar('y'), expected_x**3 - 2*expected_x)
    image = v.get_page(1).get_axes(0).get_child(name='saved_image')
    np.testing.assert_array_equal(image.getvar('z'), np.arange(12.).reshape(3, 4))
    v.showpage(0)
    assert not line.isempty()
    v.showpage(1)
    assert not image.isempty()
    v.savefig(str(Path('reopened.pdf').resolve()))
    assert Path('reopened.pdf').is_file()
finally:
    s.quit(force=True)
''')
