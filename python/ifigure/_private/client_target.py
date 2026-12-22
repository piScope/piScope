"""
GUI-thread identity resolution and per-request external plotting targets.
"""

import re
from copy import deepcopy

from ifigure.mto.treedict import TreeDict
from ifigure.mto.fig_book import FigBook
from ifigure.mto.fig_page import FigPage
from ifigure.mto.fig_axes import FigAxes


PROXY_MARKER = '__ifigure_proxy__'


class Targets:
    def __init__(self, app, application_id):
        self.app = app
        self.application_id = application_id

    @property
    def generation(self):
        return self.app._client_project_generation

    def reference(self, obj, kind='object'):
        if obj is None:
            return None
        if self.app.proj is None or self.app.proj.find_by_id(obj.id) is not obj:
            raise RuntimeError('The referenced object is outside the current project')
        return dict(application_id=self.application_id, generation=self.generation,
                    id=obj.id, kind=kind, path=obj.get_full_path())

    def resolve(self, ref, expected=TreeDict):
        if (ref['application_id'] != self.application_id or
                ref['generation'] != self.generation):
            raise RuntimeError('The referenced object belongs to a replaced project or application')
        obj = None if self.app.proj is None else self.app.proj.find_by_id(ref['id'])
        if obj is None:
            raise RuntimeError('The referenced plotting object no longer exists: ' + ref['path'])
        if not isinstance(obj, expected):
            raise TypeError('Invalid plotting target type: ' + ref['path'])
        return obj

    def viewer(self, book):
        if not isinstance(book, FigBook):
            raise TypeError('A figure target must be a book')
        viewer = self.app.find_bookviewer(book)
        if viewer is None:
            from ifigure._private.interactive_wxapp import figure
            viewer = figure(book=book)
        return viewer

    def encode(self, value):
        from ifigure.widgets.book_viewer import BookViewerFrame
        if isinstance(value, BookViewerFrame):
            if value.book is None:
                return None
            return {PROXY_MARKER: self.reference(value.book, 'viewer')}
        if isinstance(value, TreeDict):
            return {PROXY_MARKER: self.reference(value)}
        if isinstance(value, list):
            return [self.encode(v) for v in value]
        if isinstance(value, tuple):
            return tuple(self.encode(v) for v in value)
        if isinstance(value, dict):
            return {k: self.encode(v) for k, v in value.items()}
        return value

    def decode(self, value):
        if isinstance(value, dict):
            if PROXY_MARKER in value and len(value) == 1:
                ref = value[PROXY_MARKER]
                obj = self.resolve(ref)
                return self.viewer(obj) if ref['kind'] == 'viewer' else obj
            return {k: self.decode(v) for k, v in value.items()}
        if isinstance(value, tuple):
            return tuple(self.decode(v) for v in value)
        if isinstance(value, list):
            return [self.decode(v) for v in value]
        return value

    def selection(self, viewer):
        page = viewer.get_page()
        axes = None if page is None else page.get_axes(viewer.isec())
        return dict(book=self.reference(viewer.book, 'viewer'),
                    page=self.reference(page), axes=self.reference(axes))

    def empty_state(self):
        return dict(generation=self.generation, default=None, targets={},
                    hold=False, update=True)

    def capture(self):
        state = self.empty_state()
        viewer = self.app.aviewer
        if viewer is not None and viewer.book is not None:
            self.select(state, viewer)
        return self.layout(state)

    def layout(self, state):
        # Snapshot identities for local buffered selection; the server still
        # validates live membership when the batch executes.
        for target in state['targets'].values():
            try:
                book = self.resolve(target['book'], FigBook)
            except RuntimeError:
                target['layout'] = []
                continue
            target['layout'] = [
                (self.reference(page), [self.reference(page.get_axes(i))
                                        for i in range(page.num_axes())])
                for page in book.walk_page()]
        return state

    def select(self, state, viewer, default=True, refresh=False):
        key = viewer.book.id
        if key not in state['targets']:
            target = self.selection(viewer)
            target.update(hold=True, update=True, pending=([], []), z_base=1)
            state['targets'][key] = target
        elif refresh:
            state['targets'][key].update(self.selection(viewer))
        if default:
            state['default'] = self.reference(viewer.book, 'viewer')
        return state['targets'][key]

    def figures(self):
        return tuple(sorted(int(name[4:]) for name, obj in self.app.proj.get_children()
                            if isinstance(obj, FigBook) and re.fullmatch(r'book[0-9]+', name)))

    def get_figure(self, number):
        book = self.app.proj.get_child(name='book' + str(number))
        if not isinstance(book, FigBook):
            raise ValueError('No existing numbered figure: ' + str(number))
        return self.viewer(book)

    def open(self, filename):
        from ifigure.utils.mp_tarzip import local_lc
        if not self.app.proj.get_saved():
            raise RuntimeError('Project has unsaved changes')
        if not local_lc.acquire(False):
            raise RuntimeError('A project save is still running')
        local_lc.release()
        if self.app.proj.getvar('filename') == filename:
            # Match the GUI's existing same-file no-op; no generation change.
            return None
        if not self.app.open_file(filename, call_close=True):
            raise RuntimeError('Project loading failed: ' + filename)
        self.app.deffered_force_layout()
        self.app.set_proj_saved(True)
        return self.empty_state()


class PlotContext:
    """
    Apply validated selections and isolate fixed-session hold/update state.
    """
    def __init__(self, targets, state, viewer, select_page=False, select_axes=False,
                 select_current=False):
        self.targets = targets
        self.viewer = viewer
        self.capture_selection = select_page or select_axes or select_current
        # The main application window also delegates through app.aviewer.
        targets.app.aviewer = viewer
        self.target = targets.select(state, viewer, default=False)
        if select_page:
            self.target['page'] = None
        if select_page or select_axes:
            self.target['axes'] = None
        self.saved = None

    def prepare(self, viewer):
        book = self.targets.resolve(self.target['book'], FigBook)
        if viewer.book is not book:
            raise RuntimeError('The figure window no longer displays the target book')
        self.targets.app.aviewer = viewer
        page_ref, axes_ref = self.target['page'], self.target['axes']
        page = None if page_ref is None else self.targets.resolve(page_ref, FigPage)
        axes = None if axes_ref is None else self.targets.resolve(axes_ref, FigAxes)
        if page is not None:
            if page.get_figbook() is not book:
                raise RuntimeError('The target page moved to another book')
            ipage = book.i_page(page)
            if viewer.get_page() is not page or viewer.ipage != ipage:
                viewer.show_page(ipage)
        if axes is not None:
            if axes.get_figpage() is not page:
                raise RuntimeError('The target axes moved to another page')
            if axes.isempty():
                axes.realize()
            viewer.isec(page.i_axes(axes))
            viewer.set_axes(axes)
        viewer.canvas.hold_once(False)

    def __enter__(self):
        viewer = self.viewer
        self.saved = (viewer._interactive_hold, viewer._interactive_update,
                      viewer._interactive_update_request, viewer.canvas.hold_once(),
                      getattr(viewer, '_z_base', None))
        # Resolve before replacing any viewer state so failed entry is harmless.
        pending = tuple([self.targets.resolve(ref) for ref in refs]
                        for refs in self.target['pending'])
        self.prepare(viewer)
        viewer._interactive_hold = self.target['hold']
        viewer._interactive_update = self.target['update']
        viewer._interactive_update_request = pending
        viewer._z_base = self.target['z_base']
        return self

    def __exit__(self, exc_type, exc, tb):
        viewer = self.viewer
        def live_refs(objects):
            proj = self.targets.app.proj
            return [self.targets.reference(obj) for obj in objects
                    if proj is not None and proj.find_by_id(obj.id) is obj]
        try:
            if viewer.book is not None:
                if exc_type is None and (self.capture_selection or self.target['page'] is None or
                        self.target['axes'] is None):
                    self.target.update(self.targets.selection(viewer))
                self.target.update(hold=viewer._interactive_hold,
                                   update=viewer._interactive_update,
                                   z_base=viewer._z_base,
                                   pending=tuple(live_refs(objs)
                                                 for objs in viewer._interactive_update_request))
        finally:
            (viewer._interactive_hold, viewer._interactive_update,
             viewer._interactive_update_request, hold_once, z_base) = self.saved
            viewer.canvas.hold_once(hold_once)
            if z_base is None:
                del viewer._z_base
            else:
                viewer._z_base = z_base


def dispatch(targets, name, args, kwargs, mode, state, reference=None):
    from ifigure import interactive
    from ifigure._private import interactive_wxapp as backend
    from ifigure.utils.cbook import on_off_args

    fixed = mode == 'fixed'
    if state is None:
        state = targets.empty_state()
    if state['generation'] != targets.generation:
        if fixed and name not in ('figure', 'waveviewer', 'videoviewer',
                                  'figures', 'get_figure', 'aviewer'):
            raise RuntimeError('Project was replaced; select a figure before plotting')
        state = targets.empty_state()
    args, kwargs = targets.decode(args), targets.decode(kwargs)
    app = targets.app

    if name == 'figures' and reference is None:
        return targets.figures(), state
    if name == 'get_figure' and reference is None:
        viewer = targets.get_figure(*args, **kwargs)
        targets.select(state, viewer, default=False)
        return viewer, state
    if name in ('figure', 'waveviewer', 'videoviewer') and reference is None:
        viewer = getattr(backend, name)(*args, **kwargs)
        if viewer is None:
            raise RuntimeError('Could not select the requested figure')
        targets.select(state, viewer, refresh=True)
        if fixed:
            with PlotContext(targets, state, viewer):
                pass
        return viewer, state
    if name == 'aviewer' and reference is None:
        if args:
            viewer = args[0]
            from ifigure.widgets.book_viewer import BookViewerFrame
            if not isinstance(viewer, BookViewerFrame) or viewer.book is None:
                raise TypeError('aviewer requires a live figure handle')
            targets.select(state, viewer)
            if not fixed:
                app.aviewer = viewer
        else:
            ref = state['default']
            viewer = app.aviewer
            if fixed:
                viewer = None if ref is None else targets.viewer(targets.resolve(ref, FigBook))
        return viewer, state
    if fixed and reference is None and name in ('hold', 'update'):
        value = args[0] if args else kwargs.get('val')
        if value is None:
            return state[name], state
        state[name] = on_off_args(value)
        return None, state

    obj = None if reference is None else targets.resolve(reference)
    viewer = None
    if obj is not None:
        if reference['kind'] != 'viewer':
            # Tree operations address their object without consulting a plotting target.
            return getattr(obj, name)(*args, **kwargs), state
        viewer = targets.viewer(obj)
        method = getattr(viewer, name, None)
        if method is None:
            return getattr(obj, name)(*args, **kwargs), state
    else:
        method = getattr(interactive, name)
        if name == 'property' and args:
            viewer = targets.viewer(args[0].get_figbook())
        elif fixed and name not in ('get_shellvar', 'put_shellvar'):
            ref = state['default']
            if ref is None:
                viewer = backend.figure()
                targets.select(state, viewer)
            else:
                viewer = targets.viewer(targets.resolve(ref, FigBook))

    if not fixed:
        previous = app.aviewer
        try:
            if viewer is not None:
                app.aviewer = viewer
            return method(*args, **kwargs), state
        finally:
            if viewer is not None:
                app.aviewer = previous
    if viewer is None:
        return method(*args, **kwargs), state

    select_page = name == 'showpage' and (bool(args) or 'ipage' in kwargs)
    select_axes = (name in ('isec', 'isection') and
                   ((bool(args) and args[0] is not None) or kwargs.get('i') is not None))
    if name in ('subplot', 'nsec', 'nsection') and args:
        select_axes = True
    if select_page:
        ipage = args[0] if args else kwargs['ipage']
        if viewer.book.get_page(ipage) is None:
            raise ValueError('No page at index ' + str(ipage))
    with PlotContext(targets, state, viewer, select_page, select_axes,
                     select_current=name in ('addpage', 'delpage')) as context:
        if obj is None:
            policy = getattr(method, '_client_forward', None)
            if policy is not None:
                kwargs['hold'] = True if policy == 'hold' else state['hold']
                kwargs['update'] = state['update']
                if policy == '3d':
                    viewer.threed('on')
            method = getattr(viewer, name)
        if getattr(method, '_client_context', False) or name in ('oplot', 'oerrorbar', 'surface'):
            kwargs['_client_context'] = context
        result = method(*args, **kwargs)
        # addpage queues a GUI show event; establish selection before replying.
        if name == 'addpage' and isinstance(result, FigPage):
            viewer.show_page(viewer.book.i_page(result))
        if name in ('isec', 'isection', 'subplot', 'nsec', 'nsection'):
            axes = result if isinstance(result, FigAxes) else viewer.get_page().get_axes(viewer.isec())
            if axes is not None:
                viewer.isec(viewer.get_page().i_axes(axes))
                viewer.set_axes(axes)
        return result, state


def dispatch_batch(targets, commands, state):
    from ifigure._private.client_protocol import ExecutionFailure, error_details
    from ifigure._private.client_buffer import eligible
    for index, command in enumerate(commands):
        name = command['name']
        candidate = deepcopy(state)
        try:
            if not eligible(name, command['args'], command['kwargs']):
                raise ValueError('Command is unavailable in buffered(): ' + name)
            captured = command['target']
            book = targets.resolve(captured['book'], FigBook)
            candidate['default'] = command['default']
            target = candidate['targets'][book.id]
            target.update(page=captured['page'], axes=captured['axes'])
            args, kwargs = command['args'], dict(command['kwargs'])
            # Resolve selection identities at execution, never re-interpret a
            # captured index against a layout reordered by another client.
            if name in ('showpage', 'isec', 'isection'):
                page = targets.resolve(target['page'], FigPage)
                if name == 'showpage':
                    args, kwargs = (book.i_page(page),), {}
                else:
                    axes = targets.resolve(target['axes'], FigAxes)
                    args, kwargs = (page.i_axes(axes),), {}
            _, candidate = dispatch(targets, name, args, kwargs, 'fixed',
                                    candidate, command['reference'])
            state = candidate
        except Exception as error:
            reconcile_pending(state, candidate)
            raise ExecutionFailure(error_details(error, name, index), state) from error
    return targets.layout(state)


def reconcile_pending(state, candidate):
    # Realization may consume/destroy queued objects before failing. Preserve
    # that progress, without adopting selection changes from a failed command.
    for key, target in state['targets'].items():
        if key in candidate['targets']:
            target['pending'] = candidate['targets'][key]['pending']
