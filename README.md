<div align="center">

<img src="docs/icon-192.png" alt="Tarkov Sensitivity icon" width="76" height="76">

# Tarkov Sensitivity

**Calculate cm/360° mouse sensitivity and sync hip-fire and ADS settings across Escape from Tarkov, EFT Arena, and SPTarkov.**

[![Release](https://img.shields.io/github/v/release/digitalfrost84/tarkovsens?label=Release)](https://github.com/digitalfrost84/tarkovsens/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/digitalfrost84/tarkovsens/ci.yml?branch=main&label=CI)](https://github.com/digitalfrost84/tarkovsens/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64-0078D6?logo=windows&logoColor=white)](#download)

English · [Deutsch](README.de.md)

[Download](#download) · [Quick Start](#quick-start) · [User Guide](docs/guide.md) · [Build](#build-from-source)

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/tarkovsens-preview-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/tarkovsens-preview-light.png">
    <img src="docs/tarkovsens-preview-light.png" alt="Tarkov Sensitivity showing DPI, turn distance, the 180° and 360° mousepad ruler, ADS presets, and Escape from Tarkov, EFT Arena, and SPTarkov configuration targets" width="660">
  </picture>
</p>

## One Sensitivity Across Three Games

Escape from Tarkov, EFT Arena, and SPTarkov store mouse settings in separate `Control.ini` files. Tarkov Sensitivity finds all three configs, writes your chosen values in one click, and offers instant Undo if you want your previous settings back.

## Dial In cm/360° Visually

Raw sensitivity numbers tell you little about real hand movement. Enter your mouse DPI, then drag the mousepad ruler or slider to pick an exact 180° and 360° turn distance while comparing directly against your current config.

## Matched Red-Dot ADS

Tarkov scales aiming sensitivity differently from hip-fire, so identical numbers feel slower through a red dot. Switch between **80% Speed**, **1:1 Red Dot**, **Same Value**, or a custom number to keep aiming consistent whenever your hip-fire distance changes.

## Download

- **Windows x64 executable:** [tarkovsens_gui.exe](https://github.com/digitalfrost84/tarkovsens/releases/latest/download/tarkovsens_gui.exe)
- **Checksums & release notes:** [Latest Release](https://github.com/digitalfrost84/tarkovsens/releases/latest)
- **Requirement:** Microsoft Edge WebView2 Runtime (preinstalled on Windows 11)

## Quick Start

1. Close Escape from Tarkov, EFT Arena, and SPTarkov so the games do not overwrite your changes.
2. Enter your mouse DPI and set your target 360° turn distance.
3. Choose an ADS preset or type a custom ADS value.
4. Select the games you want to update and click **Save to Config**.

For SPTarkov folder setup, the sensitivity formula, keyboard shortcuts, CLI usage, and troubleshooting, read the [User Guide](docs/guide.md).

## Build from Source

On Windows with Python 3.13:

```powershell
python -m pip install -r requirements.txt
python tarkovsens_gui.py
python -m PyInstaller --noconfirm tarkovsens_gui.spec
```

PyInstaller writes the standalone executable to `dist\tarkovsens_gui.exe`.

---

Released under the [MIT License](LICENSE). See [CHANGELOG.md](CHANGELOG.md) for release history.
