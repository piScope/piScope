"""
Client exports select the intended page and include completed model changes.
"""

import pytest


@pytest.mark.parametrize('targeting', ['fixed', 'gui'])
@pytest.mark.parametrize('viewer_call', [False, True])
def test_selected_page_and_default_pdf(run_isolated_python, targeting, viewer_call):
    run_isolated_python(f'''
from pathlib import Path
from PyPDF2 import PdfReader
from ifigure import interactive as p
s = p.launch(targeting={targeting!r})
try:
    v = p.figure(1)
    v.plot([0, 1], [0, 1])
    v.title('First page')
    v.addpage()
    v.showpage(1)
    v.plot([0, 1], [2, 3])
    v.title('Second page')
    selected_page = v.get_page()._reference['id']
    # The client selected page 1; the human then selects page 0.
    s._request(('h', 'wx.GetApp().TopWindow.aviewer.show_page(0)'))
    save = v.savefig if {viewer_call!r} else p.savefig
    save(str(Path('selected.pdf').resolve()), current_page=True)
    pdf = PdfReader('selected.pdf')
    assert len(pdf.pages) == 1
    expected = 'Second page' if {targeting!r} == 'fixed' else 'First page'
    assert expected in pdf.pages[0].extract_text()
    save(str(Path('book.pdf').resolve()))
    pdf = PdfReader('book.pdf')
    assert len(pdf.pages) == 2
    assert 'First page' in pdf.pages[0].extract_text()
    assert 'Second page' in pdf.pages[1].extract_text()
    if {targeting!r} == 'fixed':
        assert v.get_page()._reference['id'] == selected_page
finally:
    s.kill()
''')


def test_export_flushes_deferred_plot_and_histogram(run_isolated_python):
    run_isolated_python('''
from pathlib import Path
import numpy as np
from PIL import Image
from PyPDF2 import PdfReader
from ifigure import interactive as p
s = p.launch(targeting='fixed')
try:
    v = p.figure(1)
    v.savefig(str(Path('empty.png').resolve()))
    v.update(False)
    obj = v.plot([0, 1, 2], [0, 1, 0])
    assert obj.isempty()
    v.savefig(str(Path('deferred.png').resolve()))
    assert not obj.isempty(), 'export left a queued object unrealized'
    assert s._target_state['targets'][v._reference['id']]['update'] is False
    v.update(True)
    v.savefig(str(Path('complete.png').resolve()))
    actual = np.asarray(Image.open('deferred.png'))
    np.testing.assert_array_equal(actual, np.asarray(Image.open('complete.png')))
    assert np.count_nonzero(actual != np.asarray(Image.open('empty.png'))) > 100
    # No client round trip or GUI idle cycle between creation and export.
    s.execute("from ifigure.interactive import *; figure(2); hist([0]*30+[1]*10, bins=2); title('Immediate histogram'); savefig(%r, current_page=True)" % str(Path('hist.pdf').resolve()))
    assert 'Immediate histogram' in PdfReader('hist.pdf').pages[0].extract_text()
    assert p.ylim()[1] >= 30
finally:
    s.kill()
''')


@pytest.mark.parametrize('extension', ['pdf', 'png', 'svg', 'jpeg', 'eps'])
def test_export_failure_reaches_client(run_isolated_python, extension):
    run_isolated_python(f'''
from pathlib import Path
from ifigure import interactive as p
from ifigure._private.client_protocol import RemoteError
s = p.launch(targeting='fixed')
try:
    v = p.figure(1)
    obj = v.plot([1, 2, 3])
    try:
        v.savefig(str(Path('missing/result.{extension}').resolve()))
    except RemoteError as error:
        assert 'FileNotFoundError' in str(error), str(error)
    else:
        raise AssertionError('export failure was suppressed')
    assert obj.get_full_path()
    v.savefig(str(Path('recovered.pdf').resolve()), current_page=True)
    assert Path('recovered.pdf').is_file()
finally:
    s.kill()
''')


def test_gif_duration_and_failures(run_isolated_python):
    run_isolated_python('''
from pathlib import Path
from PIL import Image
from ifigure import interactive as p
from ifigure._private.client_protocol import RemoteError
s = p.launch(targeting='fixed')
try:
    v = p.figure(1)
    v.plot([0, 1], [0, 1])
    v.title('Frame one')
    v.addpage()
    v.showpage(1)
    v.plot([0, 1], [1, 0])
    v.title('Frame two')
    s.execute("from unittest.mock import patch; dialog_guard = patch('ifigure.utils.edit_list.DialogEditList', side_effect=AssertionError('unexpected GIF dialog')); dialog_guard.start()")
    try:
        v.savefig(str(Path('missing-duration.gif').resolve()))
    except RemoteError as error:
        assert 'duration' in str(error)
    else:
        raise AssertionError('GIF export accepted a missing duration')
    p.savefig(str(Path('movie.gif').resolve()), duration=0.2)
    with Image.open('movie.gif') as image:
        assert image.n_frames == 2
        for index in range(2):
            image.seek(index)
            assert image.info['duration'] == 200
    try:
        v.savefig(str(Path('missing/movie.gif').resolve()), duration=0.2)
    except RemoteError as error:
        assert 'FileNotFoundError' in str(error)
    else:
        raise AssertionError('GIF failure was suppressed')
finally:
    s.kill()
''')


@pytest.mark.parametrize('extension', ['png', 'pdf', 'gif'])
def test_render_failure_reaches_client_and_restores_state(run_isolated_python, extension):
    run_isolated_python(f'''
from pathlib import Path
from ifigure import interactive as p
from ifigure._private.client_protocol import RemoteError
s = p.launch(targeting='fixed')
try:
    s.execute("from ifigure.interactive import *; from unittest.mock import patch; v=figure(1); line=plot([1,2,3])")
    filename = str(Path('failed.{extension}').resolve())
    source = "line.set_bmp_update(False)\\nwith patch.object(line._artists[0], 'draw', side_effect=RuntimeError('render-failure')):\\n    v.savefig(%r, duration=0.2)" % filename
    try:
        s.execute(source)
    except RemoteError as error:
        assert 'render-failure' in str(error), str(error)
    else:
        raise AssertionError('render failure was suppressed')
    assert s._request(('h', '(v.canvas.canvas.is_saving(), v.canvas._drawing)')) == (False, False)
    p.savefig(str(Path('recovered.png').resolve()))
    assert Path('recovered.png').is_file()
finally:
    s.kill()
''')
