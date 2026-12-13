<div align="center">

<img src="docs/icon-192.png" alt="Tarkov Sensitivity" width="76" height="76">

# Tarkov Sensitivity

**Windows-Rechner für die Maussensitivität in Escape from Tarkov, EFT Arena und SPTarkov — Hipfire- und ADS-Werte mit einem Klick in alle drei Spielkonfigurationen schreiben.**

[![Release](https://img.shields.io/github/v/release/digitalfrost84/tarkovsens?label=Release)](https://github.com/digitalfrost84/tarkovsens/releases/latest)
[![Plattform](https://img.shields.io/badge/Plattform-Windows%20x64-0078D6?logo=windows&logoColor=white)](#download)
[![Python](https://img.shields.io/badge/Python-3.13%20%2F%20WebView2-3776AB?logo=python&logoColor=white)](#aus-dem-quellcode-starten-und-bauen)

[English](README.md) · Deutsch

[Vorschau](#vorschau) · [Download](#download) · [Bedienung](#bedienung) · [Selbst bauen](#aus-dem-quellcode-starten-und-bauen)

</div>

---

## Vorschau

<p align="center">
  <img src="docs/tarkovsens-preview.png" alt="Tarkov Sensitivity mit Mausweg für 180° und 360°, drei ADS-Voreinstellungen und allen drei ausgewählten Spielkonfigurationen" width="720">
</p>

---

## Download

Lade [tarkovsens_gui.exe für Windows x64](https://github.com/digitalfrost84/tarkovsens/releases/latest/download/tarkovsens_gui.exe) herunter. Die App benötigt die Microsoft Edge WebView2 Runtime.

## Bedienung

1. Gib deine Maus-DPI und den gewünschten Mausweg für eine volle Drehung ein. Die Skala zeigt den Mausweg für 180° und 360°.
2. Wähle für ADS **80% Speed** für langsameres Drehen mit Red Dot, **1:1 Red Dot** für dieselbe Drehgeschwindigkeit wie bei Hipfire oder **Same Value** für denselben Zahlenwert. Du kannst den ADS-Wert auch direkt eingeben.
3. Schließe die Spiele, wähle die gewünschten Konfigurationsdateien und klicke auf **Save to Config**.

Die App sucht die Konfigurationen für Tarkov und Arena unter `%APPDATA%\Battlestate Games`. Für SPTarkov prüft sie laufende SPT-Prozesse und Windows-Verknüpfungen. Wenn sie keine oder mehrere Installationen findet, klicke auf **Choose SPT Folder** und wähle deinen SPT-Ordner. Die App merkt sich die ausgewählte Konfiguration.

## Aus dem Quellcode starten und bauen

Unter Windows mit Python 3.13:

```powershell
python -m pip install pywebview==6.2.1 pythonnet==3.2.1 clr-loader==0.3.1 pyinstaller==6.22.3
python tarkovsens_gui.py
python -m PyInstaller --noconfirm tarkovsens_gui.spec
```

PyInstaller schreibt die EXE nach `dist\tarkovsens_gui.exe`.
