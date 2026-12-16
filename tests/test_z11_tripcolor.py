"""
Tripcolor retains explicit connectivity and vertex values for both input forms.
"""

import numpy as np
import pytest

import ifigure.interactive as interactive
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


def _data(layout):
    if layout == 'xyz':
        x = np.array([0., 2., 2., 0., 1.])
        y = np.array([0., 0., 2., 2., 1.])
        z = np.array([0., 1., 2., 1., 0.5])
        tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4]])
        args = (x, y, z)
    else:
        x, y = np.meshgrid(np.arange(3), np.arange(2))
        z = np.array([[0., 1., 0.], [1., 2., 1.]])
        tri = np.array([[0, 1, 3], [1, 4, 3], [1, 2, 5]])
        args = (z,)
    return x, y, z, tri, args


@pytest.mark.parametrize('layout', ['xyz', 'grid'])
@pytest.mark.parametrize('as_list', [False, True])
@pytest.mark.parametrize('shading', ['flat', 'gouraud'])
def test_tripcolor_explicit_connectivity(piscope_session, layout, as_list, shading):
    x, y, z, tri, args = _data(layout)
    viewer = interactive.figure()
    obj = viewer.tripcolor(tri.tolist() if as_list else tri, *args,
                          shading=shading)
    assert not obj.isempty()
    np.testing.assert_array_equal(obj.getvar('tri'), tri)
    np.testing.assert_array_equal(obj.get_tri(), tri)
    assert obj.get_xrange([None, None]) == [np.min(x), np.max(x)]
    assert obj.get_yrange([None, None]) == [np.min(y), np.max(y)]

    # The explicit mesh omits a face that automatic triangulation would add.
    expected = np.column_stack((x.ravel(), y.ravel()))[tri]
    values = z.ravel()[tri].mean(axis=1) if shading == 'flat' else z.ravel()
    for regenerate in (False, True):
        if regenerate:
            obj.del_artist(delall=True)
            obj.generate_artist()
        artist = obj.object_path + '._artists[0]'
        paths = obj.session._request(
            ('h', '[p.vertices[:3] for p in ' + artist + '.get_paths()]'))
        np.testing.assert_allclose(paths, expected)
        actual_values = obj.session._request(('h', artist + '.get_array()'))
        np.testing.assert_allclose(actual_values, values)


@pytest.mark.parametrize('layout', ['xyz', 'grid'])
def test_tripcolor_automatic_connectivity(piscope_session, layout):
    x, y, z, _, args = _data(layout)
    viewer = interactive.figure()
    obj = viewer.tripcolor(*args)
    assert not obj.isempty()
    assert np.shape(obj.get_tri()) == (4, 3)
    assert obj.get_xrange([None, None]) == [np.min(x), np.max(x)]
    assert obj.get_yrange([None, None]) == [np.min(y), np.max(y)]
