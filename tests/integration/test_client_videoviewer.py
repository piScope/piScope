"""
External clients create video viewers and display frames from 3D image data.
"""
import pytest


@pytest.mark.parametrize('targeting', ['fixed', 'gui'])
def test_videoviewer_creation_and_frames(run_isolated_python, targeting):
    run_isolated_python('''
import numpy as np
from ifigure import interactive as api
s = api.launch(targeting=%r)
try:
    ordinary = api.figure(1)
    untouched = ordinary.plot([1., 2.])
    video = api.videoviewer()
    assert video._reference['kind'] == 'viewer'
    assert video._reference['id'] != ordinary._reference['id']
    assert api.aviewer()._reference['id'] == video._reference['id']
    x = np.linspace(-1., 1., 5)
    xx, yy = np.meshgrid(x, x)
    frames = np.stack([xx, yy, xx+yy])
    image = api.image(x, x, frames)
    assert image.get_figbook()._reference['id'] == video._reference['id']
    assert video.num_page() == len(frames)
    for index in (0, 2, 1):
        video.goto_frame(index)
        np.testing.assert_array_equal(image.getp('z'), frames[index])
    assert list(untouched.getvar('y')) == [1., 2.]
    api.aviewer(ordinary)
    another = video.image(frames, hold=True)
    assert another.get_figbook()._reference['id'] == video._reference['id']
    if s.targeting == 'fixed':
        assert api.aviewer()._reference['id'] == ordinary._reference['id']
        s._target_state['generation'] -= 1
        fresh = api.videoviewer()
        assert api.aviewer()._reference['id'] == fresh._reference['id']
        fresh_image = api.image(frames)
        fresh.goto_frame(2)
        np.testing.assert_array_equal(fresh_image.getp('z'), frames[2])
finally:
    s.kill()
''' % targeting)
