# Tarkov Sensitivity

English · [Deutsch](README.de.md)

Tarkov Sensitivity is a Windows mouse sensitivity calculator for **Escape from Tarkov, EFT Arena, and SPTarkov**. Select any combination of the three games to save the same hip-fire and ADS values to their configuration files in one click.

<img src="docs/tarkovsens-preview.png" alt="Tarkov Sensitivity showing the 180° and 360° mouse travel ruler, three ADS presets, and all three game configurations selected" width="680">

## Download

Download [tarkovsens_gui.exe for Windows x64](https://github.com/digitalfrost84/tarkovsens/releases/latest/download/tarkovsens_gui.exe). The app requires the Microsoft Edge WebView2 Runtime.

## How to use

1. Enter your mouse DPI and the distance you want to move your mouse for a full 360° turn. The ruler shows the mouse travel for both 180° and 360°.
2. Choose **80% Speed** for slower red-dot rotation, **1:1 Red Dot** to match hip-fire rotation speed using the app's red-dot factor, or **Same Value** to use the same numeric value for hip-fire and ADS. You can also type an ADS value directly.
3. Close the games, select the configuration files you want to update, and click **Save to Config**.

The app looks for the Tarkov and Arena settings under `%APPDATA%\Battlestate Games`. For SPTarkov, it checks running SPT processes and Windows shortcuts. If it finds no installation or finds more than one, click **Choose SPT Folder** and select your SPT folder. The app remembers the selected configuration.

## Run from source and build

On Windows with Python 3.13:

```powershell
python -m pip install pywebview==6.2.1 pythonnet==3.2.1 clr-loader==0.3.1 pyinstaller==6.22.3
python tarkovsens_gui.py
python -m PyInstaller --noconfirm tarkovsens_gui.spec
```

PyInstaller writes the executable to `dist\tarkovsens_gui.exe`.
