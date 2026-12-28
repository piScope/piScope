"""
WaveViewer preserves original vector phasors across argument conversion.
"""
import pytest


@pytest.mark.parametrize('targeting', ['fixed', 'gui'])
def test_quiver_original_phasors_and_argument_forms(run_isolated_python, targeting):
    run_isolated_python('''
import numpy as np
from ifigure import interactive as api
s = api.launch(targeting=%r)
try:
    wave = api.waveviewer(nframe=12, sign=-1)
    x, y = np.meshgrid(np.arange(2.), np.arange(2.))
    one = np.ones((2, 2))
    cases = [(one.astype(complex), (2*one).astype(complex)),
             (np.zeros_like(one), 1j*one),
             (1j*one, np.zeros_like(one)),
             (one+1j*one, 2*one-1j*one)]
    for u, v in cases:
        for form in (2, 4):
            # Include complex nested lists as well as NumPy arrays.
            vector_args = (u.tolist(), v.tolist()) if form == 2 else (u, v)
            args = vector_args if form == 2 else (x, y)+vector_args
            quiver = wave.quiver(*args, hold=False)
            np.testing.assert_array_equal(quiver.getvar('complex_u'), u)
            np.testing.assert_array_equal(quiver.getvar('complex_v'), v)
            for frame in (0, 3, 6):
                wave.goto_frame(frame)
                phase = np.exp(-2j*np.pi*frame/12)
                np.testing.assert_allclose(quiver.getvar('u'), (u*phase).real,
                                           atol=1e-14)
                np.testing.assert_allclose(quiver.getvar('v'), (v*phase).real,
                                           atol=1e-14)
            # Animation must not overwrite the saved phasors or input arrays.
            np.testing.assert_array_equal(quiver.getvar('complex_u'), u)
            np.testing.assert_array_equal(quiver.getvar('complex_v'), v)
    # Ordinary real quivers keep their existing static behavior.
    static = wave.quiver(x, y, one, 2*one, hold=False)
    assert static.getvar('complex_u') is None
    wave.goto_frame(6)
    np.testing.assert_array_equal(static.getvar('u'), one)
    np.testing.assert_array_equal(static.getvar('v'), 2*one)
finally:
    s.kill()
''' % targeting)
