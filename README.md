## &pi;Scope
&pi;Scope is a Python-based workbench for data analysis and modeling.

Goals of piScope include:
* Data browsing (scope) application for MDSplus data system (www.mdsplus.org)
* Lego blocks for gluing up large simulation codes using Python
* User frontend platform for Petra-M (MFEM based finite element simulation).

For the above purposes, &pi;Scope is equipped with:
* a data analysis environment (= Python shell, editor, data structure browser, and Matplotlib figure)
* various GUI components to work with matplotlib-based figures, which allow users to:
 * save/load a figure as a figure file.
 * edit artists using GUI palette for plot, contour, image, triplots and so on.
 * change panel layout via an interactive layout editor.
 * cut/paste of plot, axes, or an entire page.
 * export data from plot to Python shell with one click.
 * interactively annotate figure using text, arrow, lines, etc.
 * draw 3D (OpenGL) in a Matplotlib canvas.

&pi;Scope is also used for Petra-M finite element analysis platform built on MFEM.

### Install

```
 pip install piScope

 or

 git clone git@github.com:piScope/piScope.git; cd piScope
 pip install .
```

### Plotting commands

The following plotting commands are available. These commands are preloaded in the Python shell
inside piScope GUI. From a script, users need to load them:

* Inside a live piScope GUI process, plotting calls use the GUI interactive backend.
* Outside piScope GUI, plotting calls use the no-GUI client backend. The backend
launches piScope automatically if it is in an interactive session. Otherwise, it needs
to be launched by calling launch().

#### Figure and axes management

- `figure`, `showpage`, `cla`, `cls`, `clf`, `subplot`, `isec`, `isection`
- `addpage`, `delpage`, `title`, `suptitle`, `xlabel`, `ylabel`, `zlabel`,
  `clabel`
- `xlog`, `ylog`, `zlog`, `clog`, `xlinear`, `ylinear`, `zlinear`, `clinear`
- `xlim`, `ylim`, `zlim`, `clim`, `xauto`, `yauto`, `zauto`, `cauto`
- `twinx`, `twiny`, `cbar`, `view`, `threed`, `lighting`

#### 2D plotting

- `plot`, `oplot`, `loglog`, `semilogx`, `semilogy`, `timetrace`, `plotc`
- `scatter`, `hist`, `errorbar`, `oerrorbar`, `errorbarc`
- `triplot`, `ispline`, `contour`, `contourf`, `quiver`
- `image`, `specgram`, `spec`, `tripcolor`, `tricontour`, `tricontourf`
- `axline`, `axlinec`, `axspan`, `axspanc`, `fill`, `fill_between`,
  `fill_betweenx`
- `text`, `figtext`, `arrow`, `figarrow`, `legend`

#### 3D plotting

- `surf`, `surface`, `revolve`, `solid`, `trisurf`, `quiver3d`, `fill_between_3d`

#### Annotation and output

- `property`, `savefig`, `savedata`

#### Example
<table>
<tr>
<td valign="top" width="58%">
<pre><code>from ifigure.interactive import figure
import numpy as np

x = np.linspace(0, 10, 100); y = np.sin(x)
v = figure(size=(500, 400))  # Create viewer
v.plot(x, y)
v.title("Sine Wave")
v.xlabel("x-axis");v.ylabel("y-axis")
v.legend('curve1')
v.savefig("sine_wave.pdf") # Save the plot as a PDF
</code></pre>
</td>
<td valign="top" width="42%">
<img src="https://raw.githubusercontent.com/piScope/piScope/master/example/images/demo_sinewave.png" alt="piScope output for one full sine cycle" width="100%" />
</td>
</tr>
</table>

### Plotting from an external interpreter or notebook

Use piScope from a Python shell, script, or Jupyter notebook through
`ifigure.interactive`. Plots appear in separate piScope GUI windows on the
computer running Python.

```python
from ifigure.interactive import launch, figure

session = launch(targeting='fixed')  # Run once; reuse across commands or cells
viewer = figure(1)
viewer.plot([0, 1, 2], [0, 1, 0], hold=False)
```

Fixed targeting keeps the client's selected figure/page/axes independent of GUI
selection changes. Use `targeting='gui'` to follow GUI selections instead.
To reuse a running application, use `connect(PORT, targeting='fixed')` in place
of `launch()`, importing `connect` from `ifigure.interactive`.

Call `session.disconnect()` to leave piScope running, or
`session.quit(force=True)` to close it and discard unsaved work. See the
[client examples](example/plot_client/) and
[Jupyter notebook](example/plot_client/notebook_fixed.ipynb) for complete workflows.

```shell
jupyter lab example/plot_client/notebook_fixed.ipynb
```
### LLM sessions (experimental)

After installing the updated piScope package, install the plotting skill to let
an LLM agent control a persistent piScope session:

```bash
piscope-install-skill
```

By default, this installs into the following personal skill directories:

- `~/.agents/skills/piscope-plotting` (Codex and other compatible agents), always.
- `~/.claude/skills/piscope-plotting` (Claude Code), if `~/.claude` exists.
- `~/.copilot/skills/piscope-plotting` (GitHub Copilot), if `~/.copilot` exists.

The command reports updated and skipped destinations. Use
`piscope-install-skill --target DIRECTORY` to install only into the specified
parent skills directory, creating it if needed. For example, to install for
Copilot even when `~/.copilot` does not yet exist:

```bash
piscope-install-skill --target ~/.copilot/skills
```

Run the same command to update an existing skill. Bundled files are replaced
when they differ. The skill includes its instructions and scripts for launching
piScope and sending commands to its server.


### Directories

* ../python/ifigure             core program
* ../python/ifigure/example     examples
* ../bin/                       scripts to run &pi;Scope
* ../tests/                     plotting test routines.
* ../example/                   example data to look in &pi;Scope

### Reference

(S Shiraiwa, T Fredian, J Hillairet, J Stillerman, "&pi;Scope: Python-based scientific workbench with MDSplus data visualization tool", Fusion Engineering and Design 112, 835 (2016) https://doi.org/10.1016/j.fusengdes.2016.06.050)
