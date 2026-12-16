# Unit Tests

Put focused tests here that run without a GUI or a running piScope application,
including isolated LLM/noapp client logic. Use descriptive `test_<topic>.py`
names, such as `test_client_session.py` or `test_targeting.py`.

Run with `python -m pytest tests/units`.

`test_external_import.py` checks external imports in fresh interpreters without
launching an application or registering a receiver.
