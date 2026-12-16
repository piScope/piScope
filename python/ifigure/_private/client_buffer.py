"""
Collect operations on resolved plotting targets without contacting the GUI.
"""

from copy import deepcopy
from operator import index as integer_index


PLOTS = frozenset('''plot oplot loglog semilogx semilogy timetrace plotc scatter
hist errorbar oerrorbar errorbarc triplot ispline contour contourf quiver quiver3d
image specgram spec tripcolor tricontour tricontourf axline axlinec axspan axspanc
fill fill_between fill_betweenx fill_between_3d text figtext arrow figarrow legend surf surface
revolve solid trisurf annotate'''.split())
EDITS = frozenset('''cla cls clf title suptitle xlog ylog zlog clog
xlinear ylinear zlinear clinear xsymlog ysymlog zsymlog csymlog
xauto yauto zauto cauto'''.split())


def eligible(name, args, kwargs):
    if name in PLOTS or name in EDITS:
        return True
    if name in ('xlabel', 'ylabel', 'zlabel', 'clabel',
                'xtitle', 'ytitle', 'ztitle', 'ctitle'):
        text = args[0] if args else kwargs.get('txt')
        size = args[2] if len(args) > 2 else kwargs.get('size')
        return text is not None or size is not None
    if name in ('isec', 'isection', 'showpage', 'hold', 'update', 'aviewer'):
        keyword = dict(isec='i', isection='i', showpage='ipage',
                       hold='value', update='value', aviewer='viewer')[name]
        return (args[0] if args else kwargs.get(keyword, kwargs.get('val'))) is not None
    if name in ('xlim', 'ylim', 'zlim', 'clim'):
        return bool(args) and (len(args) > 1 or args[0] is not None)
    if name in ('view', 'lighting'):
        return bool(args or (set(kwargs) - {'hold', 'update'}))
    if name == 'property':
        return len(args) >= 3 and 'list' not in kwargs
    return False


class Buffer:
    def __init__(self, session):
        self.session = session
        self.commands = []

    def __enter__(self):
        session = self.session
        session._check_selected()
        session._check_not_buffering()
        if session.targeting != 'fixed':
            raise RuntimeError('buffered() requires fixed targeting')
        session._finish_capture()
        self.original = deepcopy(session._target_state)
        session._buffer = self
        return self

    def collect(self, name, args, kwargs, reference):
        from ifigure._private.interactive_noapp import _wire_value, FigureProxy
        session = self.session
        if not eligible(name, args, kwargs):
            raise ValueError('Command is unavailable in buffered(): ' + name)
        # Validate handles now, retaining the original mutable argument objects.
        _wire_value(args, session)
        _wire_value(kwargs, session)
        state = deepcopy(session._target_state)
        if name == 'aviewer':
            viewer = args[0] if args else kwargs['viewer']
            if not isinstance(viewer, FigureProxy):
                raise ValueError('Buffered selection requires a resolved viewer handle')
            ref = viewer._reference
        else:
            ref = reference or state['default']
        if ref is None or ref['kind'] != 'viewer' or ref['id'] not in state['targets']:
            raise ValueError('Buffered command requires a resolved viewer target')
        if (ref['application_id'] != session.application_id or
                ref['generation'] != state['generation']):
            raise ValueError('Buffered target belongs to a replaced project')
        target = state['targets'][ref['id']]
        if name == 'aviewer':
            state['default'] = ref
        elif name in ('isec', 'isection', 'showpage'):
            keyword = 'ipage' if name == 'showpage' else 'i'
            index = integer_index(args[0] if args else kwargs[keyword])
            layout = target['layout']
            if name == 'showpage':
                if not 0 <= index < len(layout):
                    raise ValueError('Page is not resolved in this buffer')
                page, axes = layout[index]
                target.update(page=page, axes=axes[0] if axes else None)
            else:
                axes = next((axes for page, axes in layout
                             if target['page'] is not None and
                             page['id'] == target['page']['id']), [])
                if not 0 <= index < len(axes):
                    raise ValueError('Axes is not resolved in this buffer')
                target['axes'] = axes[index]
        elif target['page'] is None or target['axes'] is None:
            raise ValueError('Prepare the page and axes before buffering')

        # Every command carries identities, including selection destinations.
        captured = {key: deepcopy(target[key]) for key in ('book', 'page', 'axes')}
        self.commands.append(dict(name=name, args=args, kwargs=kwargs,
                                  reference=reference, target=captured,
                                  default=deepcopy(state['default'])))
        session._target_state = state
        return None

    def __exit__(self, exc_type, exc, tb):
        from ifigure._private.interactive_noapp import _wire_value
        session = self.session
        session._buffer = None
        session._target_state = self.original
        if exc_type is not None or not self.commands:
            return
        commands = _wire_value(self.commands, session)
        result = session._request(('batch', commands, self.original))
        session._target_state = result
