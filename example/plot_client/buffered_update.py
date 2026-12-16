"""
example: python buffered_update.py PORT
Send several changes to an existing figure in one request.
"""

import sys

import numpy as np
from ifigure.interactive import connect


session = connect(int(sys.argv[1]), targeting='fixed')
try:
    viewer = session.get_figure(1)
    x = np.linspace(0, 2 * np.pi, 101)
    with session.buffered():
        viewer.plot(x, np.sin(2 * x), hold=False)
        viewer.oplot(x, np.cos(2 * x))
        viewer.title('Updated together')
finally:
    session.disconnect()
