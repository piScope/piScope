"""
PDF export regressions using a test-owned piScope application.
"""

from PyPDF2 import PdfReader
import pytest

import ifigure.client as client


pytestmark = [pytest.mark.full]


@pytest.fixture(scope='module')
def pdf_session():
    client.launch()
    try:
        yield
    finally:
        client.shutdown()


def _run_in_shell(source):
    """
    Return assertion failures despite the legacy execute reply hiding errors.
    """
    wrapped = (
        "import traceback as _pdf_traceback\n"
        "_pdf_test_result = {'ok': False, 'error': 'execution incomplete'}\n"
        "try:\n"
        f"    exec({source!r}, {{}})\n"
        "except BaseException:\n"
        "    _pdf_test_result = {'ok': False, 'error': _pdf_traceback.format_exc()}\n"
        "else:\n"
        "    _pdf_test_result = {'ok': True}\n"
    )
    client.execute('exec(' + repr(wrapped) + ')')
    result = client.get('_pdf_test_result')
    assert result == {'ok': True}, result


def _book_source(pages):
    """
    Create distinguishable pages through piScope's plotting API.
    """
    return f"""
from ifigure.interactive import figure
viewer = figure()
for i in range({pages}):
    if i:
        viewer.addpage()
        viewer.show_page(i)
    viewer.plot([0, 1, 2], [i, i + 1, i])
    viewer.title('PDF page ' + str(i + 1))
"""


@pytest.mark.parametrize('cancel', [False, True])
def test_save_image_menu_stays_in_figure_window(pdf_session, tmp_path, cancel):
    path = tmp_path / 'menu.pdf'
    dialog_result = ('', '') if cancel else (str(path), 1)
    _run_in_shell(_book_source(1) + f"""
import wx
from unittest.mock import patch
from ifigure.widgets.book_viewer import BookViewerFrame
main = wx.GetApp().TopWindow
event = wx.CommandEvent(wx.EVT_MENU.typeId, int(BookViewerFrame.ID_SAVEIMAGE))
event.SetEventObject(viewer)
with patch.object(viewer.canvas, 'save_pic', wraps=viewer.canvas.save_pic) as save_figure:
    with patch.object(main.canvas, 'save_pic') as save_main:
        with patch('ifigure.widgets.dialog.write', return_value={dialog_result!r}) as save_dialog:
            viewer.GetEventHandler().ProcessEvent(event)
            assert save_dialog.call_count == 1
        assert save_figure.call_count == 1
        assert save_main.call_count == 0, 'Save Image propagated to the main window'
""")
    if cancel:
        assert not path.exists()
    else:
        pdf = PdfReader(str(path))
        assert len(pdf.pages) == 1
        assert 'PDF page 1' in pdf.pages[0].extract_text()


@pytest.mark.parametrize('pages', [1, 2])
def test_pdf_pages(pdf_session, tmp_path, pages):
    path = tmp_path / 'book.pdf'
    sibling = tmp_path / 'book_0.pdf'
    sibling.write_bytes(b'pre-existing user file')
    _run_in_shell(_book_source(pages) + f"\nviewer.savefig({str(path)!r})\n")

    pdf = PdfReader(str(path))
    assert len(pdf.pages) == pages
    for i, page in enumerate(pdf.pages):
        assert 'PDF page ' + str(i + 1) in page.extract_text()
    assert sibling.read_bytes() == b'pre-existing user file'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['book.pdf', 'book_0.pdf']


@pytest.mark.parametrize('pages', [1, 2])
def test_pdf_invalid_destination_raises(pdf_session, tmp_path, pages):
    path = tmp_path / 'missing' / 'book.pdf'
    _run_in_shell(_book_source(pages) + f"""
import tempfile
from pathlib import Path
before = set(Path(tempfile.gettempdir()).glob('piscope-pdf-*'))
try:
    viewer.savefig({str(path)!r})
except FileNotFoundError:
    pass
else:
    raise AssertionError('PDF export failure was suppressed')
assert set(Path(tempfile.gettempdir()).glob('piscope-pdf-*')) == before
""")
    assert not path.exists()


@pytest.mark.parametrize('wc', [1, 3, 5, 7])
def test_export_failure_restores_render_settings(pdf_session, tmp_path, wc):
    path = tmp_path / ('failed' + {1: '.pdf', 3: '.png', 5: '.gif', 7: '.pdf'}[wc])
    _run_in_shell(_book_source(1) + f"""
import matplotlib
import wx
from unittest.mock import patch
settings = wx.GetApp().TopWindow.aconfig.setting
original_setting = settings['keep_text_as_text']
keys = ('text.usetex', 'ps.usedistiller', 'font.family')
original_rc = {{key: matplotlib.rcParams[key] for key in keys}}
settings['keep_text_as_text'] = True
if {wc} == 7:
    failing_export = patch.object(viewer, 'save_multipdf', side_effect=OSError('test export failure'))
elif {wc} == 5:
    failing_export = patch.object(viewer, 'save_animgif', side_effect=OSError('test export failure'))
else:
    failing_export = patch('ifigure.matplotlib_mod.mpl_utils.call_savefig_method',
                           side_effect=OSError('test export failure'))
try:
    with failing_export:
        try:
            viewer.canvas.save_pic(ret={str(path)!r}, wc={wc})
        except OSError as exc:
            assert str(exc) == 'test export failure'
        else:
            raise AssertionError('Export failure was suppressed')
    assert {{key: matplotlib.rcParams[key] for key in keys}} == original_rc
finally:
    settings['keep_text_as_text'] = original_setting
    for key, value in original_rc.items():
        matplotlib.rcParams[key] = value
""")
    assert not path.exists()
