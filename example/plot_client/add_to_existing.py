"""
example: python add_to_existing.py PORT
Add a curve to figure 1 in the application started by start_persistent.py.
"""

import sys

import numpy as np
from ifigure.interactive import connect


session = connect(int(sys.argv[1]), targeting='fixed')
try:
    viewer = session.get_figure(1)
    x = np.linspace(0, 2 * np.pi, 101)
    viewer.oplot(x, np.cos(x))
finally:
    session.disconnect()
