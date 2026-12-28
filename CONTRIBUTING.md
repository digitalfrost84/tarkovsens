# Contributing

Contributions, bug reports, and small focused pull requests are welcome.

## Development setup

1. Enable the repository's pre-push hook once after cloning:

   ```bash
   git config core.hooksPath .githooks
   ```

2. Run the local verification gate before pushing:

   ```bash
   bash scripts/check.sh
   ```

3. On Windows with Python 3.13, install the desktop dependencies to run or package the GUI:

   ```powershell
   python -m pip install -r requirements.txt
   python tarkovsens_gui.py
   python -m PyInstaller --noconfirm tarkovsens_gui.spec
   ```

## Pull request checklist

- Keep changes focused on one fix or improvement.
- Add or update unit tests in `tests/test_tarkovsens.py` for logic and config I/O changes.
- Verify `bash scripts/check.sh` passes cleanly.
