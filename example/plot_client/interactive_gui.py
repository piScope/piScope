"""
example: python -i interactive_gui.py
Continue plotting at the Python prompt, following the user's GUI selection.
"""

import numpy as np
from ifigure.interactive import figure, launch, oplot, plot, savefig, title


session = launch(targeting='gui')
figure(1)
x = np.linspace(0, 2 * np.pi, 101)
plot(x, np.sin(x))
