"""
External clients create wave viewers and retain complex data for animation.
"""
import pytest


@pytest.mark.parametrize('targeting', ['fixed', 'gui'])
def test_waveviewer_creation_and_complex_animation(run_isolated_python, targeting):
    run_isolated_python('''
import numpy as np
from ifigure import interactive as api
s = api.launch(targeting=%r)
try:
    ordinary = api.figure(1)
    untouched = ordinary.plot([1., 2.])
    wave = api.waveviewer(nframe=12, sign=-1)
    assert wave._reference['kind'] == 'viewer'
    assert wave._reference['id'] != ordinary._reference['id']
    assert api.aviewer()._reference['id'] == wave._reference['id']
    assert wave.num_page() == 12
    x = np.linspace(-1., 1., 5)
    xx, yy = np.meshgrid(x, x)
    z = xx+1j*yy
    image = api.image(x, x, z)
    quiver = wave.quiver(xx, yy, z, 1j*z, hold=True)
    assert image.get_figbook()._reference['id'] == wave._reference['id']
    np.testing.assert_array_equal(image.getvar('complex_z'), z)
    np.testing.assert_array_equal(quiver.getvar('complex_u'), z)
    np.testing.assert_array_equal(quiver.getvar('complex_v'), 1j*z)
    wave.goto_frame(3)  # exp(-i*pi/2): both pixels and arrows use the phasor.
    np.testing.assert_allclose(image.getvar('z'), z.imag, atol=1e-15)
    np.testing.assert_allclose(quiver.getvar('u'), z.imag, atol=1e-15)
    np.testing.assert_allclose(quiver.getvar('v'), z.real, atol=1e-15)
    np.testing.assert_array_equal(image.getvar('complex_z'), z)
    assert list(untouched.getvar('y')) == [1., 2.]
    api.aviewer(ordinary)
    # An explicit waveviewer handle still targets its own book.
    another = wave.image(x, x, 2*z, hold=True)
    assert another.get_figbook()._reference['id'] == wave._reference['id']
    if s.targeting == 'fixed':
        assert api.aviewer()._reference['id'] == ordinary._reference['id']
        # Explicit creation recovers a client carrying a previous project generation.
        s._target_state['generation'] -= 1
        fresh = api.waveviewer(nframe=8, sign=1)
        assert fresh.num_page() == 8
        assert api.aviewer()._reference['id'] == fresh._reference['id']
finally:
    s.kill()
''' % targeting)
