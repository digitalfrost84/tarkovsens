<div align="center">

<img src="docs/icon-192.png" alt="Tarkov Sensitivity Symbol" width="76" height="76">

# Tarkov Sensitivity

**Berechnet deine cm/360°-Maussensitivität und synchronisiert Hipfire- und ADS-Werte für Escape from Tarkov, EFT Arena und SPTarkov.**

[![Release](https://img.shields.io/github/v/release/digitalfrost84/tarkovsens?label=Release)](https://github.com/digitalfrost84/tarkovsens/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/digitalfrost84/tarkovsens/ci.yml?branch=main&label=CI)](https://github.com/digitalfrost84/tarkovsens/actions/workflows/ci.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-blue.svg)](LICENSE)
[![Plattform](https://img.shields.io/badge/Plattform-Windows%20x64-0078D6?logo=windows&logoColor=white)](#download)

[English](README.md) · Deutsch

[Download](#download) · [Schnellstart](#schnellstart) · [Anleitung](docs/guide.de.md) · [Selbst bauen](#aus-dem-quellcode-bauen)

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/tarkovsens-preview-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/tarkovsens-preview-light.png">
    <img src="docs/tarkovsens-preview-light.png" alt="Tarkov Sensitivity mit DPI, Drehweg, Mauspad-Skala für 180° und 360°, ADS-Voreinstellungen und den drei Spielkonfigurationen für EFT, EFT Arena und SPTarkov" width="660">
  </picture>
</p>

## Eine Sensitivität für alle drei Spiele

Escape from Tarkov, EFT Arena und SPTarkov speichern Mauseinstellungen in getrennten `Control.ini`-Dateien. Tarkov Sensitivity erkennt alle drei Konfigurationen, schreibt deine Werte mit einem Klick und bietet direktes **Undo**, falls du zum vorherigen Stand zurückwillst.

## cm/360° visuell abstimmen

Nackte Spielwerte sagen wenig über den echten Weg auf dem Mauspad. Gib deine Maus-DPI ein und ziehe an der Skala oder am Regler, um 180°- und 360°-Mausweg direkt mit deiner aktuellen Konfiguration zu vergleichen.

## Passende Red-Dot-ADS

Tarkov skaliert die Zielsensitivität anders als Hipfire, weshalb derselbe Zahlenwert im Red Dot spürbar träger wirkt. Wähle **80% Speed**, **1:1 Red Dot**, **Same Value** oder einen eigenen Wert, damit das Zielen konsistent bleibt.

## Download

- **Windows-x64-Programm:** [tarkovsens_gui.exe](https://github.com/digitalfrost84/tarkovsens/releases/latest/download/tarkovsens_gui.exe)
- **Prüfsummen & Release Notes:** [Aktuelles Release](https://github.com/digitalfrost84/tarkovsens/releases/latest)
- **Voraussetzung:** Microsoft Edge WebView2 Runtime (unter Windows 11 vorinstalliert)

## Schnellstart

1. Schließe Escape from Tarkov, EFT Arena und SPTarkov, damit laufende Spiele deine Änderungen nicht überschreiben.
2. Gib deine Maus-DPI ein und stelle deinen gewünschten 360°-Mausweg ein.
3. Wähle eine ADS-Voreinstellung oder trage einen eigenen ADS-Wert ein.
4. Markiere die gewünschten Spiele und klicke auf **Save to Config**.

Details zur SPTarkov-Ordnererkennung, Formel, Tastenkürzeln, CLI-Nutzung und Fehlerbehebung stehen in der [Anleitung](docs/guide.de.md).

## Aus dem Quellcode bauen

Unter Windows mit Python 3.13:

```powershell
python -m pip install -r requirements.txt
python tarkovsens_gui.py
python -m PyInstaller --noconfirm tarkovsens_gui.spec
```

PyInstaller erstellt die ausführbare Datei unter `dist\tarkovsens_gui.exe`.

---

Veröffentlicht unter der [MIT-Lizenz](LICENSE). Änderungen pro Version stehen in [CHANGELOG.md](CHANGELOG.md).
