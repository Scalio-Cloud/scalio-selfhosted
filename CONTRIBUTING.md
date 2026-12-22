# Contributing

- Everything in this repository is English: code, comments, documentation, commit and pull request texts.
  User-facing texts in other languages live only in the translation files.
- Before a pull request run `ruff check .` and `python -m pytest -q`; all must be green.
- Bug fixes start with a failing test that shows the bug, then the fix.
- No secrets, keys, certificates or customer data, ever. Use `.env.example` for settings; tests use throwaway values.
- Small pull requests; never push to `main`.
