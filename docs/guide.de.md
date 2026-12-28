# Benutzeranleitung

[Zurück zur README](../README.de.md) · [English Guide](guide.md)

Diese Anleitung beschreibt Konfigurationspfade, Berechnungsformel, Tastenkürzel, die Kommandozeilen-Nutzung und typische Fehlerbehebung für **Tarkov Sensitivity**.

## Konfigurationsdateien & Erkennung

Tarkov Sensitivity liest und schreibt ausschließlich `MouseSensitivity` und `MouseAimingSensitivity` in der jeweiligen `Control.ini` (JSON-Format) und lässt alle übrigen Tastenbelegungen unverändert. Schreibvorgänge laufen atomar über eine temporäre Datei im selben Ordner, damit keine halb geschriebenen Dateien entstehen.

| Spiel | Standardpfad |
| --- | --- |
| Escape from Tarkov | `%APPDATA%\Battlestate Games\Escape from Tarkov\Settings\Control.ini` |
| EFT Arena | `%APPDATA%\Battlestate Games\Escape from Tarkov Arena\Settings\Control.ini` |
| SPTarkov | Automatisch über laufende `SPT`/`Aki`-Prozesse und Windows-Verknüpfungen (`.lnk`) oder manuell |

### SPTarkov-Ordner manuell wählen

Falls SPTarkov nicht automatisch gefunden wird oder mehrere Installationen vorhanden sind:

1. Klicke im Bereich **Configuration files** auf **Choose SPT Folder…**.
2. Wähle deinen SPT-Hauptordner (mit `user\sptsettings\Control.ini` oder `SPT\user\sptsettings\Control.ini`) oder direkt den Ordner `user\sptsettings`.
3. Prüfe, ob die SPTarkov-Karte ein grünes Häkchen und deine aktuellen Werte zeigt.

Die App speichert SPT-Pfad, DPI, ADS-Modus, ausgewählte Spiele, Farbschema und Fensterposition in `%APPDATA%\tarkovsens\gui_prefs.json`.

## Formel & ADS-Voreinstellungen

Escape from Tarkov nutzt eine Yaw-Konstante von `0,125°` pro Count:

```text
Sensitivity = 7315.2 / (DPI × cm_pro_360)
cm_pro_360  = 7315.2 / (DPI × Sensitivity)
```

Da `Control.ini` Sensitivitäten auf drei Nachkommastellen rundet, zeigt die **Hipfire Sens**-Karte den exakt resultierenden Drehweg für den gerundeten Wert an.

### ADS-Modi

- **80% Speed (Standard):** `Hipfire × 1,3667 × 0,8` — 80 % der Hipfire-Drehgeschwindigkeit im 1×-Red-Dot für ruhigere Feinkorrekturen.
- **1:1 Red Dot:** `Hipfire × 1,3667` — gleiche Drehgeschwindigkeit im 1×-Red-Dot wie bei Hipfire.
- **Same Value:** schreibt denselben Zahlenwert für Hipfire und `MouseAimingSensitivity`.
- **Manuell:** Eine direkte Eingabe in **ADS Sens** übernimmt deinen Wunschwert, ohne Hipfire zu verändern.

## Tastenkürzel, Dark Mode & Undo

- **`Strg+S`:** Schreibt die Werte in alle markierten Konfigurationsdateien.
- **`Strg+Z` (oder Undo-Button):** Stellt die vorherigen `Control.ini`-Werte aus dem letzten Speichervorgang wieder her (außerhalb von Textfeldern, damit normales Text-Rückgängig dort erhalten bleibt).
- **`Esc`:** Bricht eine laufende Eingabe im Zahlenfeld oder das Ziehen auf der Mauspad-Skala ab und stellt den vorherigen Wert wieder her.
- **Pfeiltasten:** Wechseln im fokussierten Bereich zwischen **System / Light / Dark** oder den drei **ADS**-Modi.
- **Farbschema:** Folgt standardmäßig Windows (`System`) oder lässt sich oben rechts fest auf **Light** oder **Dark** stellen.

## Kommandozeile (`tarkovsens.py`)

Für die Nutzung ohne grafische Oberfläche reicht Python 3.11+:

```powershell
python tarkovsens.py
```

Das Skript berechnet Hipfire- und ADS-Werte aus DPI und `cm/360°`, zeigt die aktuellen Werte an und fragt vor dem Schreiben nach Bestätigung.

## Fehlerbehebung

### „Tarkov is running — restart after saving“

Escape from Tarkov und EFT Arena halten ihre Einstellungen im Arbeitsspeicher und überschreiben `Control.ini` beim Beenden oft wieder. Schließe das Spiel zuerst, speichere in Tarkov Sensitivity und starte das Spiel danach neu.

### „Multiple SPT configs found“

Im ausgewählten Ordner liegen sowohl das ältere Layout (`user\sptsettings\Control.ini`) als auch das verschachtelte Layout (`SPT\user\sptsettings\Control.ini`). Wähle direkt den konkreten `user\sptsettings`-Ordner deiner aktiven Installation.

### „Read error“ auf einer Spielkarte

Die `Control.ini` existiert, enthält aber kein gültiges JSON. Starte das Spiel einmal, damit eine saubere `Control.ini` erzeugt wird, oder behebe den Syntaxfehler im Editor.

### App startet unter Windows 10 nicht

Installiere die [Microsoft Edge WebView2 Evergreen Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/). Unter Windows 11 ist sie bereits vorinstalliert.
