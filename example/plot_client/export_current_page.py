"""
example: python export_current_page.py PORT
Export one selected page or the whole book from an existing application.
"""

import sys
from ifigure.interactive import connect


session = connect(int(sys.argv[1]), targeting='fixed')
try:
    viewer = session.get_figure(1)
    viewer.showpage(0)
    viewer.savefig('first_page.pdf', current_page=True)
    viewer.savefig('whole_book.pdf')
finally:
    session.disconnect()
