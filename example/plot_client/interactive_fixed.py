"""
example: python -i interactive_fixed.py PORT
Continue plotting at the prompt with a fixed target in an existing application.
"""

import sys

import numpy as np
from ifigure.interactive import aviewer, connect, oplot, plot, savefig, title


session = connect(int(sys.argv[1]), targeting='fixed')
viewer = session.get_figure(1)
aviewer(viewer)
x = np.linspace(0, 2 * np.pi, 101)
