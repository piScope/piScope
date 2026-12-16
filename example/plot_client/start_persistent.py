"""
example: python start_persistent.py
Leave a plot open for subsequent clients and print its connection port.
"""

import numpy as np
from ifigure.interactive import figure, launch, plot


session = launch(targeting='fixed')
figure(1, keep_session=True)
x = np.linspace(0, 2 * np.pi, 101)
plot(x, np.sin(x))
print('Port:', session.port)
print('PID:', session.pid)
