"""
example: python plot_and_save.py
Save one plot, then close the application started by this script.
"""

import numpy as np
from ifigure.interactive import figure, launch, plot, savefig


session = launch(targeting='fixed')
try:
    figure(1, keep_session=False)
    x = np.linspace(0, 2 * np.pi, 101)
    plot(x, np.sin(x))
    savefig('sine.pdf', current_page=True)
finally:
    # This example owns the application and deliberately discards unsaved work.
    session.quit(force=True)
