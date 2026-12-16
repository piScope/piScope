"""
example: python animated_gif.py
Export two book pages as GIF frames with an explicit frame duration.
"""

from ifigure.interactive import figure, launch


session = launch(targeting='fixed')
try:
    viewer = figure(1)
    viewer.plot([0, 1], [0, 1])
    viewer.addpage()
    viewer.showpage(1)
    viewer.plot([0, 1], [1, 0])
    viewer.savefig('animation.gif', duration=0.5)
finally:
    session.quit(force=True)
