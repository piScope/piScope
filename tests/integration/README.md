# Integration Tests

Put LLM/noapp tests here that require a running piScope application or exercise
the client/server interaction, shell execution, or application lifetime.
Use descriptive `test_<topic>.py` names, such as `test_recorded_execution.py`.
Tests must use a test-owned application and clean it up afterward.

Run with `python -m pytest tests/integration`.

`test_application_mode.py` checks backend selection with an unrelated wx
application and during GL/non-GL piScope startup.
Plotting and PDF export regressions remain in the parent plotting suite.
