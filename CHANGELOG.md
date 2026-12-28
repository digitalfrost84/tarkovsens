# Changelog

All notable changes to this project are documented in this file.

## [0.3.0] - 2026-12-28

### Added

- Light and Dark mode support following the Windows color scheme by default, with a `System | Light | Dark` selector in the header and matching native Windows title bar theming.
- One-click **Undo** (`Ctrl+Z`) after saving to restore the previous `Control.ini` sensitivity values per updated game.
- Keyboard shortcuts (`Ctrl+S` to save, `Esc` to cancel field edits or ruler drags, arrow-key navigation on segmented controls) and inline numeric validation.
- Persistence for selected game targets, theme preference, DPI/ADS edits, and monitor-clamped window geometry.
- Unit test suite (`tests/test_tarkovsens.py`), local verification script (`scripts/check.sh`), and automated CI and Windows release workflows.
- MIT License, bilingual user guides (`docs/guide.md`, `docs/guide.de.md`), and contributor templates.

### Changed

- Improved text, button, border, and ruler contrast across Light, Dark, high-contrast, and forced-colors modes, adding non-color status indicators alongside target and footer states.
- Updated footer button order to Windows convention (`Save to Config`, `Reset`) and disabled `Reset` when values already match the saved config.
- Rewrote `README.md` and `README.de.md` with adaptive Light/Dark previews and moved detailed reference material into `docs/`.

### Fixed

- Atomic JSON writes (`os.replace`) and UTF-8 BOM tolerance when reading and updating `Control.ini` and `gui_prefs.json`.
- Safe `APPDATA` fallback in `tarkovsens.py` when running outside a standard Windows environment.
- Preserved active ADS presets cleanly when saving or undoing configuration changes.

## [0.2.0] - 2026-11-28

### Added

- Initial public release of Tarkov Sensitivity (`tarkovsens_gui.exe` and `tarkovsens.py`).
- Visual 180° / 360° mousepad travel ruler with live comparison against current settings.
- Automatic detection of Escape from Tarkov, EFT Arena, and SPTarkov `Control.ini` files plus manual SPT folder selection.
- `80% Speed`, `1:1 Red Dot`, and `Same Value` ADS presets alongside custom ADS input.
