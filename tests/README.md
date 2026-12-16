# Test Suite Notes

This directory contains the piScope test suites:

- Plotting and export regressions remain directly under `tests/`, with the
  existing `test_zNN_<command>.py` and `test_zzNN_<command>.py` naming conventions.
- `units/` holds GUI-independent unit tests, including isolated LLM/noapp logic.
- `integration/` holds LLM/noapp tests requiring a running piScope application
  or client/server interaction.

Unit and integration modules use descriptive `test_<topic>.py` names.

## Test Modes

By default, `pytest` discovers all suites recursively.

- Full run:

  ```bash
  python -m pytest
  ```

- Quick plotting run (skips unit and integration tests):

  ```bash
  python -m pytest --quick
  ```

- Select unit or integration tests:

  ```bash
  python -m pytest tests/units
  python -m pytest tests/integration
  ```

- Full run + generate/open PNG comparison report:

  ```bash
  python -m pytest --compare-png
  ```
  This runs the full test suite, cleans `tests/generated_images`, generates
  the side-by-side visual comparison HTML report, and tries to open it in the
  system default web browser.
  
- Test specific plot command:

  ```bash
  python -m pytest tests/test_z01_plot.py
  ```  

## PNG Reference Generation

```bash
python tests/generate_reference_png.py
```
This script generates or updates baseline PNGs for all command modules that
enable PNG visual metadata.

Notes:

- Current reference PNGs were generated using Matplotlib 3.10.9.
- The generator cleans `tests/reference_images` first, then rebuilds all
  reference PNGs and metadata.

## Side-By-Side Visual Report Generation

```bash
python tests/generate_comparison_html.py
```

The output file is:

- `tests/generated_images/reference_vs_generated.html`

