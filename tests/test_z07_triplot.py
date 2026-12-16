"""
Regression checks for triplot on logarithmic axes.
"""

import pytest

import ifigure.interactive as interactive
from tests.test_utils import piscope_session


pytestmark = [pytest.mark.full]


@pytest.mark.parametrize('log_x,log_y', [(True, False), (False, True), (True, True)])
def test_triplot_logarithmic_ranges(piscope_session, log_x, log_y):
    viewer = interactive.figure()
    viewer.xlog(log_x)
    viewer.ylog(log_y)
    obj = viewer.triplot([1., 2., 1., 3.], [1., 1., 3., 2.])

    assert obj is not None
    assert not obj.isempty()
    assert obj.get_xrange([None, None], scale='log' if log_x else 'linear') == [1., 3.]
    assert obj.get_yrange([None, None], [1., 3.],
                         scale='log' if log_y else 'linear') == [1., 3.]
