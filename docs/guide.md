# User Guide

[Back to README](../README.md) · [Deutsche Anleitung](guide.de.md)

This guide covers configuration paths, sensitivity math, keyboard shortcuts, the command-line tool, and troubleshooting for **Tarkov Sensitivity**.

## Configuration File Detection

Tarkov Sensitivity reads and updates `MouseSensitivity` and `MouseAimingSensitivity` inside each game's `Control.ini` JSON file while keeping all other key bindings and settings untouched. Writes use a temporary file and atomic replace to avoid partial files on interruption.

| Game | Default location |
| --- | --- |
| Escape from Tarkov | `%APPDATA%\Battlestate Games\Escape from Tarkov\Settings\Control.ini` |
| EFT Arena | `%APPDATA%\Battlestate Games\Escape from Tarkov Arena\Settings\Control.ini` |
| SPTarkov | Auto-detected from running `SPT`/`Aki` processes or Windows `.lnk` shortcuts, or selected manually |

### Selecting an SPTarkov folder manually

If SPTarkov is not detected or multiple installations exist:

1. Click **Choose SPT Folder…** in the **Configuration files** section.
2. Select your SPT root directory (containing `user\sptsettings\Control.ini` or `SPT\user\sptsettings\Control.ini`) or the `user\sptsettings` folder directly.
3. Confirm the SPTarkov card shows a green checkmark and your current values.

Tarkov Sensitivity remembers your chosen SPT config path, DPI, ADS mode, selected games, color theme, and window position in `%APPDATA%\tarkovsens\gui_prefs.json`.

## Formula & ADS Presets

Escape from Tarkov uses a yaw constant of `0.125°` per count:

```text
Sensitivity = 7315.2 / (DPI × cm_per_360)
cm_per_360  = 7315.2 / (DPI × Sensitivity)
```

Because `Control.ini` stores sensitivity values rounded to three decimal places, the **Hipfire Sens** card displays the exact resulting turn distance for the rounded number.

### ADS modes

- **80% Speed (default):** `hipfire × 1.3667 × 0.8` — aims at 80% of hip-fire angular speed through 1× red dots for steadier micro-corrections.
- **1:1 Red Dot:** `hipfire × 1.3667` — matches 1× red-dot angular speed to hip-fire.
- **Same Value:** writes the exact hip-fire sensitivity number to `MouseAimingSensitivity`.
- **Manual:** typing directly into **ADS Sens** switches to a custom value without changing hip-fire sensitivity.

## Keyboard Shortcuts, Theme & Undo

- **`Ctrl+S`:** Save to the selected configuration files.
- **`Ctrl+Z` (or Undo button):** Restore the previous `Control.ini` values written before the last save (active outside text fields so standard text undo keeps working inside inputs).
- **`Esc`:** Cancel an active edit in a number field or cancel a drag on the mousepad ruler, restoring the prior value.
- **Arrow keys:** Switch between **System / Light / Dark** theme options or **ADS** presets when focused.
- **Theme:** Follows your Windows color scheme by default (`System`), or switch explicitly to **Light** or **Dark** in the top-right header.

## Command-Line Interface (`tarkovsens.py`)

If you prefer a terminal prompt over the desktop GUI, run the script directly with Python 3.11+:

```powershell
python tarkovsens.py
```

The CLI calculates hip-fire and ADS values from your DPI and `cm/360°`, prints your current configs, and asks before writing updates.

## Troubleshooting

### "Tarkov is running — restart after saving"

Escape from Tarkov and EFT Arena keep settings loaded in memory and can overwrite `Control.ini` when you close them. Exit the game first, save your values in Tarkov Sensitivity, and start the game again.

### "Multiple SPT configs found"

The selected folder contains both legacy (`user\sptsettings\Control.ini`) and nested (`SPT\user\sptsettings\Control.ini`) configs. Pick the specific `user\sptsettings` directory you actively play from.

### "Read error" on a target card

The `Control.ini` file exists but does not contain valid JSON. Launch the game once so it regenerates a clean `Control.ini`, or fix the syntax error in a text editor.

### App does not start on Windows 10

Install the [Microsoft Edge WebView2 Evergreen Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/). Windows 11 includes it out of the box.
