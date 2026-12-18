---
name: piscope-plotting
description: "Use when the user asks for plotting in piScope (line plot, scatter, histogram, contour, image, 3D surface). Prefer ifigure plotting commands over raw matplotlib."
---

# piScope plotting skill

Use this skill when the user wants to create, update, or save a plot in piScope. 

## Core rules

- Use piScope plotting commands, not `matplotlib.pyplot`.
- Launch a new persistent piScope for each new work session unless the user
  explicitly requests an existing application. Retain its port and PID and reuse
  that application for subsequent requests in the same work session.
- An application discovered through process or port inspection must not be
  assumed to belong to this work session. Connect to another session's application
  only when the user explicitly requests it.
- Select `targeting='fixed'` for LLM work.
- Take responsibility for closing the application launched for this work session
  when the work session is closed.
- Plot commands open or update the figure window. Leave the main window's
  visibility unchanged unless the user requests otherwise. Do not add wx
  `Iconize`, `Show`, or `Raise` calls to make plots visible; ordinary plotting,
  including 3D, needs no main-window restoration workaround.
- Use the following import to visualize data when generating a non-interactive script.
```python
from ifigure.interactive import *
```
- Treat requests as plotting intent and map them to piScope commands.
- Keep snippets short and executable.
- Make sure to use correct Python exectuable. If you are inside virtual environment, use
the environment.

## Quick mapping

- line plot -> `plot(data)` or `plot(x, y)`
- scatter -> `scatter(x, y)`
- histogram -> `hist(values)`
- contour -> `contour(x, y, z)` or `contourf(x, y, z)`
- image -> `image(z)` or `image(x, y, z)`
- 3D surface -> `threed('on')` then `surf(x, y, z)`
- save figure -> `savefig(filename)`

## Choose a client workflow

Reuse the application selected for this work session across plotting requests.
The external Python client can be a short-lived process or a persistent interpreter.
`llmrun` invokes Python from its environment; separate invocations start separate
interpreters. It does not retain Python variables between invocations.

- For a short command from a shell tool, use the `send.py` helper.
- For data loading, calculations, or several plotting steps, write a client
  script and run it with `llmrun`.
- If a Python prompt or kernel persists across requests, keep its Session and
  viewer handles and issue further commands in that same interpreter.

### Send a command with the helper

If you have already launched piScope for this work session, reuse its retained
port. Otherwise, launch it once using the helper below, unless the user explicitly
requested to connect to an existing application:

```bash
llmrun /absolute/path/to/piscope-plotting/scripts/launch.py
```

The helper prints `PORT PID` and disconnects, leaving piScope running. Retain
both values for this work session. Set `PORT` to that application's port, or the
port of the application the user explicitly requested, then send commands:

```bash
llmrun /absolute/path/to/piscope-plotting/scripts/send.py --port "$PORT" "figure(1); showpage(0); isec(0); plot([1,2,3])"
```

Use absolute paths to the installed helper scripts. Each send attaches in
fixed mode, executes the supplied source in piScope's shell, and disconnects.
Variables defined by that source persist in piScope's shell. Each new attachment
initially captures the GUI target, so select figure/page/axes in each send.

### Run a custom client script

For example, save this as `my_plot.py`:

```python
import sys
from ifigure.interactive import connect, figure

session = connect(int(sys.argv[1]), targeting='fixed')
try:
    viewer = figure(1)
    viewer.showpage(0)
    viewer.isec(0)
    viewer.plot([1, 2, 3], hold=False)
finally:
    session.disconnect()
```

Run it against the same application:

```bash
llmrun /absolute/path/to/my_plot.py "$PORT"
```

The script runs in the external client interpreter and sends plotting requests
to piScope. Its local variables disappear when the script exits; the plots and
application remain. `figure(1)` selects or creates book 1. To require an existing
book instead, use `session.get_figure(1)`.

### Keep a persistent Python interpreter

In an existing Python prompt or kernel with piScope installed, connect once:

```python
from ifigure.interactive import *
session = connect(PORT, targeting='fixed')
viewer = figure(1)
viewer.showpage(0)
viewer.isec(0)
```

If a new application is needed, use `session = launch(targeting='fixed')`
instead of `connect`. The Python `launch()` API returns a Session object.
In later requests to the same interpreter, reuse the objects:

```python
with session.buffered():
    viewer.plot([0, 1, 2], [0, 1, 0], hold=False)
    viewer.oplot([0, 1, 2], [1, 0, 1])
    viewer.title('Two curves')
viewer.savefig('result.pdf', current_page=True)
```

Both client variables and the session's fixed target persist between requests.
Call `session.disconnect()` when finished to leave piScope running. Executing
this code as a file does not itself create a persistent interpreter.

### Group plotting updates

Use `session.buffered()` to send several plotting and styling commands together
in one request, as in the example above. Commands execute when the block exits
successfully. Prepare the figure/page/axes beforehand, and export afterward.
This works in both client scripts and persistent interpreters using fixed
targeting. Buffered calls do not return plot-object handles or query results.

### When to use shell execution

Prefer direct client calls for ordinary plotting, optionally grouped with
`session.buffered()`. Use `session.execute(source)` for short synchronous scripts
that need piScope's shell namespace, such as plotting data already loaded there.
The `send.py` helper uses this supported execution path.

- Variables share the human user's shell namespace; avoid overwriting existing
  names unintentionally.
- Scripts run on the GUI thread. Keep heavy calculations in the external client.
- Completion includes synchronous plotting, but does not wait for background
  threads or callbacks.
- Success returns `'ok'`, not script variables or captured printed output.
- Interactive input such as `input()` is unavailable. The first unhandled error
  raises to the client and stops later statements; earlier effects remain.

### Shared API behavior

- Standalone `plot` replaces content unless hold is enabled; `oplot` overlays.
  Viewer methods retain their existing hold default; use `hold=False` to replace.
- `session.figures()` lists numbered books; `session.get_figure(number)` opens
  an existing book without creating one or changing the default viewer.
  Use `aviewer(viewer)` when standalone commands should select that viewer.
- `session.buffered()` is fixed-mode only. Export after the block. A failing
  command preserves its successful prefix and skips the remaining commands.
- PDF defaults to all book pages; `current_page=True` saves the selected page.
  GIF requires an explicit frame duration, e.g. `duration=0.5` seconds.
- `session.disconnect()` leaves piScope running and invalidates local handles.
  `session.quit(force=True)` closes it and discards unsaved work. `session.kill()`
  is a local reset that also works for attached or busy applications.
- Interpreter exit closes owned applications by default in interactive shells
  and notebooks, but scripts retain them by default. `figure(keep_session=True)`
  or `figure(keep_session=False)` sets the policy explicitly. Attached applications
  remain running; notebook cell completion is not interpreter exit.
- Ordinary plotting waits without a default execution deadline. Interrupt a
  blocked request to regain control, then use `kill()` if necessary. A timeout
  or lost reply does not establish whether the command ran; do not retry blindly.

## Plotting command

When a command's arguments or behavior are unclear, consult its documentation
in the installed package; a source checkout is not required:

```python
from ifigure._private import interactive_common
print(interactive_common.DOCS["tricontour"])
```

Replace `tricontour` with the command you need. This dictionary stores the
docstrings used by `ifigure.interactive` commands.

### Figure and axes management
- `figure`, `showpage`, `cla`, `cls`, `clf`, `subplot`, `isec`, `isection`
- `addpage`, `delpage`, `title`, `suptitle`, `xlabel`, `ylabel`, `zlabel`, `clabel`
- `xlog`, `ylog`, `zlog`, `clog`, `xlinear`, `ylinear`, `zlinear`, `clinear`
- `xlim`, `ylim`, `zlim`, `clim`, `xauto`, `yauto`, `zauto`, `cauto`
- `twinx`, `twiny`, `cbar`, `view`, `threed`, `lighting`

### 2D plotting
- `plot`, `oplot`, `loglog`, `semilogx`, `semilogy`, `timetrace`, `plotc`
- `scatter`, `hist`, `errorbar`, `oerrorbar`, `errorbarc`
- `triplot`, `ispline`, `contour`, `contourf`, `quiver`, `quiver3d`
- `image`, `specgram`, `spec`, `tripcolor`, `tricontour`, `tricontourf`
- `axline`, `axlinec`, `axspan`, `axspanc`, `fill`, `fill_between`, `fill_betweenx`
- `text`, `figtext`, `arrow`, `figarrow`, `legend`

### 3D plotting
- `surf`, `surface`, `revolve`, `solid`, `trisurf`

### Output

- `property`, `savefig`, `savedata`

## Natural-language mapping
- "show data in line plot" -> `plot(data)`
- "show x and y in line plot" -> `plot(x, y)`
- "plot this data" -> `plot(data)`
- "show me a scatter of x and y" -> `scatter(x, y)`
- "make a histogram of values" -> `hist(values)`
- "plot with log scaling" -> `loglog(x, y)`, `semilogx(x, y)`, or `semilogy(x, y)`
- "draw a contour plot" -> `contour(x, y, z)` or `contourf(x, y, z)`
- "show an image" -> `image(z)` or `image(x, y, z)`
- "add a label" -> `text(x, y, s)` or `figtext(x, y, s)`
- "surface plot" -> `surf(x, y, z)` or `surface(x, y, z)`
- "3D view" -> `threed('on')`, then `surf(...)` or `quiver3d(...)`
- "save the figure" -> `savefig(filename)`

## Output expectation

Return a minimal Python snippet that uses piScope commands directly. If variables are missing, first create or identify them, then plot.
