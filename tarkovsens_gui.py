import json
import os
import subprocess
import sys
import webview

from tarkovsens import (
    PREFS_PATH,
    TARKOV_SENS_CONSTANT,
    calculate_cm_per_360,
    find_spt_configs,
    load_prefs,
    spt_configs_in_folder,
)

REDDOT_RATIO = 1.3666666666666667
RECOMMENDED_ADS_FACTOR = 0.8

CONFIG_TARGETS = [
    {
        "id": "eft",
        "name": "Escape from Tarkov",
        "short": "EFT",
        "path": os.path.join(
            os.getenv("APPDATA", ""),
            "Battlestate Games",
            "Escape from Tarkov",
            "Settings",
            "Control.ini",
        ),
    },
    {
        "id": "arena",
        "name": "EFT Arena",
        "short": "Arena",
        "path": os.path.join(
            os.getenv("APPDATA", ""),
            "Battlestate Games",
            "Escape from Tarkov Arena",
            "Settings",
            "Control.ini",
        ),
    },
    {
        "id": "spt",
        "name": "SPTarkov",
        "short": "SPT",
        "path": None,
    },
]

def save_prefs(prefs):
    try:
        os.makedirs(os.path.dirname(PREFS_PATH), exist_ok=True)
        with open(PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=2)
    except OSError:
        return False
    return True


def read_config_target(target):
    path = target["path"]
    exists = bool(path) and os.path.isfile(path)
    sens = None
    ads_sens = None
    optic_sens = None
    error = None

    if exists:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            sens = data.get("MouseSensitivity")
            ads_sens = data.get("MouseAimingSensitivity")
            optic_sens = data.get("OpticSensitivity")
        except Exception as exc:
            error = str(exc)

    return {
        "id": target["id"],
        "name": target["name"],
        "short": target["short"],
        "path": path,
        "exists": exists,
        "sens": sens,
        "adsSens": ads_sens,
        "opticSens": optic_sens,
        "error": error,
    }


def is_tarkov_running():
    if sys.platform != "win32":
        return False
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.check_output(
            ["tasklist", "/NH", "/FO", "CSV"],
            text=True,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        ).lower()
        return (
            "escapefromtarkov.exe" in out
            or "escapefromtarkovarena.exe" in out
        )
    except Exception:
        return False


class TarkovSensAPI:
    def __init__(self):
        self._window = None
        self._spt_path = None

    def _config_targets(self):
        return [
            {**target, "path": self._spt_path} if target["id"] == "spt" else target
            for target in CONFIG_TARGETS
        ]

    def choose_spt_folder(self):
        if not self._window:
            return {}

        directory = os.path.dirname(self._spt_path) if self._spt_path else ""
        selection = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=directory)
        if not selection:
            return {}

        paths = spt_configs_in_folder(selection[0])
        if not paths:
            return {
                "error": "No SPT Control.ini found. Start SPT once or select the correct folder."
            }
        if len(paths) != 1:
            return {
                "error": "Multiple SPT configurations found. Select the sptsettings folder you want to use."
            }

        self._spt_path = next(iter(paths))
        prefs = load_prefs()
        prefs["spt_config_path"] = self._spt_path
        saved = save_prefs(prefs)
        return {
            "targets": [read_config_target(target) for target in self._config_targets()],
            "message": "SPT folder selected." if saved else "SPT folder selected. The app could not remember its location.",
        }

    def attach_window(self, window):
        self._window = window

    def fit_window(self, content_height, inner_height):
        """Ensure the window is tall enough to show all content without a scrollbar."""
        if not self._window:
            return
        try:
            content_h = int(round(float(content_height)))
            inner_h = int(round(float(inner_height)))
            chrome_h = max(32, self._window.height - inner_h)
            target_h = content_h + chrome_h + 4
            # Cap safely to ~90% of available logical screen height
            max_h = 900
            if webview.screens:
                scr = webview.screens[0]
                max_h = int(scr.height * 0.90)
            target_h = min(target_h, max_h)
            if abs(self._window.height - target_h) >= 4:
                self._window.resize(self._window.width, target_h)
        except Exception:
            pass

    def get_initial_state(self):
        prefs = load_prefs()
        spt_configs = find_spt_configs(prefs)
        self._spt_path = next(iter(spt_configs)) if len(spt_configs) == 1 else None
        if self._spt_path and self._spt_path != prefs.get("spt_config_path"):
            prefs["spt_config_path"] = self._spt_path
            save_prefs(prefs)
        targets = [read_config_target(t) for t in self._config_targets()]
        dpi = float(prefs.get("dpi", 800) or 800)

        primary = next(
            (t for t in targets if t["exists"] and isinstance(t["sens"], (int, float))),
            None,
        )
        ads_mode = prefs.get("ads_mode", "recommended")
        current_sens = primary["sens"] if primary else 0.200
        if primary:
            current_ads = primary["adsSens"]
        elif ads_mode == "hipfire":
            current_ads = current_sens
        else:
            current_ads = round(current_sens * REDDOT_RATIO * RECOMMENDED_ADS_FACTOR, 3)
        current_cm360 = (
            calculate_cm_per_360(current_sens, dpi)
            if current_sens and current_sens > 0
            else 45.0
        )

        # Detect the preset from the saved sensitivity values.
        if primary and isinstance(current_ads, (int, float)) and current_sens:
            rec = round(current_sens * REDDOT_RATIO * RECOMMENDED_ADS_FACTOR, 3)
            red = round(current_sens * REDDOT_RATIO, 3)
            if current_ads == current_sens:
                ads_mode = "hipfire"
            elif abs(current_ads - rec) <= 0.002:
                ads_mode = "recommended"
            elif abs(current_ads - red) <= 0.002:
                ads_mode = "reddot"
            else:
                ads_mode = "manual"

        return {
            "constant": TARKOV_SENS_CONSTANT,
            "reddotRatio": REDDOT_RATIO,
            "recommendedAdsFactor": RECOMMENDED_ADS_FACTOR,
            "dpi": dpi,
            "currentSens": current_sens,
            "currentAds": current_ads,
            "currentCm360": round(current_cm360, 2),
            "adsMode": ads_mode,
            "targets": targets,
            "sptAmbiguous": len(spt_configs) > 1,
            "gameRunning": is_tarkov_running(),
        }

    def save_settings(self, mouse_sens, ads_sens, selected_ids, dpi, ads_mode):
        try:
            sens_val = round(float(mouse_sens), 3)
            ads_val = round(float(ads_sens), 3)
            dpi_val = float(dpi)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Enter valid numbers."}

        if sens_val <= 0 or ads_val <= 0 or dpi_val <= 0:
            return {"ok": False, "message": "Values must be greater than zero."}

        selected_set = set(selected_ids or [])
        updated = []
        errors = []

        config_targets = self._config_targets()
        for target in config_targets:
            if target["id"] not in selected_set:
                continue
            path = target["path"]
            if not path or not os.path.isfile(path):
                errors.append(f"{target['short']}: File not found")
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                data["MouseSensitivity"] = sens_val
                data["MouseAimingSensitivity"] = ads_val
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=4)
                updated.append(target["short"])
            except Exception as exc:
                errors.append(f"{target['short']}: {exc}")

        prefs = load_prefs()
        prefs.update(dpi=dpi_val, ads_mode=ads_mode)
        if self._spt_path:
            prefs["spt_config_path"] = self._spt_path
        save_prefs(prefs)

        targets = [read_config_target(t) for t in config_targets]
        game_running = is_tarkov_running()

        if updated and not errors:
            msg = f"Saved to {', '.join(updated)}"
            if game_running:
                msg += ". Restart Tarkov to load the changes."
            return {
                "ok": True,
                "message": msg,
                "targets": targets,
                "savedSens": sens_val,
                "savedAds": ads_val,
                "gameRunning": game_running,
            }
        elif updated and errors:
            return {
                "ok": True,
                "message": f"Partially saved ({', '.join(updated)}). Errors: {'; '.join(errors)}",
                "targets": targets,
                "savedSens": sens_val,
                "savedAds": ads_val,
                "gameRunning": game_running,
            }
        else:
            return {
                "ok": False,
                "message": "; ".join(errors) if errors else "Select at least one config file.",
                "targets": targets,
                "gameRunning": game_running,
            }


HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Tarkov Sensitivity</title>
<style>
  /* Dieter Rams / Braun-inspired functional minimalism */
  :root {
    --bg: #F2F1EC;
    --surface: #FFFFFF;
    --surface-subtle: #F8F7F4;
    --ink: #1A1A19;
    --ink-muted: #6C6B65;
    --ink-faint: #9B9990;
    --line: #DFDDD5;
    --line-strong: #C9C6BC;
    --accent: #E25822;
    --accent-hover: #C94A18;
    --accent-soft: rgba(226, 88, 34, 0.11);
    --ok: #2E7D4F;
    --ok-soft: rgba(46, 125, 79, 0.10);
    --radius: 8px;
    --radius-sm: 5px;
  }

  * {
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }

  html, body {
    height: 100%;
    background: var(--bg);
    color: var(--ink);
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    line-height: 1.35;
    -webkit-font-smoothing: antialiased;
    user-select: none;
    overflow-x: hidden;
  }

  .app {
    max-width: 680px;
    margin: 0 auto;
    padding: 14px 20px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  /* Header */
  .header {
    padding-bottom: 8px;
    border-bottom: 1px solid var(--line);
  }

  h1 {
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  /* Card */
  .card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 12px 16px;
  }

  .section-label {
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--ink-muted);
    margin-bottom: 7px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .num {
    font-variant-numeric: tabular-nums;
  }

  /* Input Grid */
  .inputs-grid {
    display: grid;
    grid-template-columns: 1fr 1.25fr;
    gap: 18px;
    align-items: start;
  }

  .field {
    display: flex;
    flex-direction: column;
    gap: 7px;
  }

  .field-header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
  }

  .field-title {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--ink-muted);
  }

  .field-hint {
    font-size: 11px;
    color: var(--ink-faint);
  }

  .input-row {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .input-wrap {
    position: relative;
    flex: 1;
    display: flex;
    align-items: center;
  }

  input[type="text"].num-input {
    width: 100%;
    height: 36px;
    padding: 0 38px 0 11px;
    font-family: inherit;
    font-size: 16px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: var(--ink);
    background: var(--surface-subtle);
    border: 1px solid var(--line);
    border-radius: var(--radius-sm);
    outline: none;
    transition: border-color 0.12s ease, background 0.12s ease;
  }

  input[type="text"].num-input:focus {
    background: var(--surface);
    border-color: var(--ink);
  }

  .unit {
    position: absolute;
    right: 10px;
    font-size: 11px;
    color: var(--ink-muted);
    pointer-events: none;
  }

  /* Preset & Nudge buttons */
  .pill-row {
    display: flex;
    gap: 5px;
  }

  .pill-btn {
    flex: 1;
    height: 24px;
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--ink-muted);
    border-radius: var(--radius-sm);
    font-family: inherit;
    font-size: 11px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: all 0.12s ease;
  }

  .pill-btn:hover {
    border-color: var(--ink-muted);
    color: var(--ink);
  }

  .pill-btn.active {
    background: var(--ink);
    border-color: var(--ink);
    color: #FFFFFF;
  }

  .nudge-btn {
    height: 36px;
    padding: 0 9px;
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--ink);
    border-radius: var(--radius-sm);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: all 0.12s ease;
    white-space: nowrap;
  }

  .nudge-btn:hover {
    background: var(--surface-subtle);
    border-color: var(--ink-muted);
  }

  .nudge-btn:active {
    transform: translateY(1px);
  }

  /* Range slider */
  .slider-wrap {
    margin-top: 9px;
    padding-top: 8px;
    border-top: 1px solid #EFECE5;
  }

  .slider-labels {
    display: flex;
    justify-content: space-between;
    font-size: 10px;
    color: var(--ink-faint);
    margin-bottom: 3px;
    letter-spacing: 0.03em;
  }

  input[type="range"] {
    -webkit-appearance: none;
    appearance: none;
    width: 100%;
    height: 4px;
    border-radius: 2px;
    background: var(--line);
    outline: none;
    cursor: pointer;
  }

  input[type="range"]::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: var(--accent);
    border: 2px solid #FFFFFF;
    box-shadow: 0 0 0 1px rgba(26, 26, 25, 0.22);
    cursor: grab;
    transition: transform 0.1s ease;
  }

  input[type="range"]::-webkit-slider-thumb:active {
    cursor: grabbing;
    transform: scale(1.1);
  }

  /* SVG Visual Ruler */
  .visual-card {
    padding: 11px 16px 10px;
  }

  .delta-badge {
    font-size: 11px;
    font-weight: 500;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--surface-subtle);
    color: var(--ink-muted);
    border: 1px solid var(--line);
    text-transform: none;
    letter-spacing: 0;
  }

  .delta-badge.changed {
    background: var(--accent-soft);
    color: var(--accent-hover);
    border-color: rgba(226, 88, 34, 0.25);
  }

  .ruler-box {
    width: 100%;
    cursor: ew-resize;
  }

  .ruler-box svg {
    display: block;
    width: 100%;
    height: auto;
    overflow: visible;
  }

  .ruler-legend {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 5px;
    padding-top: 6px;
    border-top: 1px solid #EFECE5;
    font-size: 11px;
    color: var(--ink-muted);
  }

  .legend-items {
    display: flex;
    gap: 14px;
    align-items: center;
  }

  .legend-item {
    display: flex;
    align-items: center;
    gap: 5px;
  }

  .swatch {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
  }

  .swatch-360 { background: var(--accent); }
  .swatch-180 { background: var(--ink); }
  .swatch-cur {
    width: 10px;
    height: 0;
    border-top: 2px dashed var(--ink-faint);
    border-radius: 0;
  }

  /* Output Readout Grid */
  .output-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }

  .readout-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 10px 14px;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  .readout-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
  }

  .readout-input {
    width: 100%;
    font-family: inherit;
    font-size: 24px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    letter-spacing: -0.02em;
    color: var(--ink);
    background: transparent;
    border: none;
    border-bottom: 1px solid transparent;
    outline: none;
    padding: 1px 0;
    transition: border-color 0.12s ease;
  }

  .readout-input:hover {
    border-bottom-color: var(--line);
  }

  .readout-input:focus {
    border-bottom-color: var(--accent);
  }

  .readout-sub {
    font-size: 11px;
    color: var(--ink-muted);
    display: flex;
    justify-content: space-between;
    align-items: center;
    min-height: 16px;
  }

  /* Segmented ADS switch */
  .seg-control {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    background: var(--bg);
    border: 1px solid var(--line);
    border-radius: var(--radius-sm);
    padding: 2px;
    gap: 2px;
  }

  .seg-btn {
    border: none;
    background: transparent;
    color: var(--ink-muted);
    font-family: inherit;
    font-size: 10.5px;
    font-weight: 500;
    padding: 4px 4px;
    border-radius: 3px;
    cursor: pointer;
    transition: all 0.12s ease;
    white-space: nowrap;
  }

  .seg-btn:hover {
    color: var(--ink);
  }

  .seg-btn.active {
    background: var(--surface);
    color: var(--ink);
    font-weight: 600;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
  }

  /* Config targets - 3-column horizontal grid */
  .config-header-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }

  .config-header-actions .pill-btn {
    padding-inline: 8px;
  }

  .targets-list {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
  }

  .target-row {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 8px 10px;
    border: 1px solid var(--line);
    border-radius: var(--radius-sm);
    background: var(--surface-subtle);
    cursor: pointer;
    transition: border-color 0.12s ease, background 0.12s ease;
  }

  .target-row:hover:not(.disabled) {
    border-color: var(--line-strong);
    background: var(--surface);
  }

  .target-row.disabled {
    opacity: 0.5;
    cursor: default;
  }

  .target-left {
    display: flex;
    align-items: center;
    gap: 7px;
  }

  .target-left input[type="checkbox"] {
    width: 14px;
    height: 14px;
    accent-color: var(--ink);
    cursor: pointer;
    flex-shrink: 0;
  }

  .status-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--line-strong);
    flex-shrink: 0;
  }

  .status-dot.found {
    background: var(--ok);
  }

  .target-name {
    font-size: 12px;
    font-weight: 600;
    color: var(--ink);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .target-vals {
    font-size: 11px;
    color: var(--ink-muted);
    font-variant-numeric: tabular-nums;
    padding-left: 21px;
  }

  /* Footer actions */
  .footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding-top: 2px;
  }

  .status-msg {
    font-size: 11.5px;
    color: var(--ink-muted);
    flex: 1;
    min-height: 18px;
  }

  .status-msg.ok {
    color: var(--ok);
    font-weight: 500;
  }

  .status-msg.err {
    color: #B42318;
    font-weight: 500;
  }

  .btn-group {
    display: flex;
    gap: 8px;
    flex-shrink: 0;
  }

  .btn {
    height: 36px;
    padding: 0 15px;
    border-radius: var(--radius-sm);
    font-family: inherit;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.12s ease;
    border: 1px solid var(--line);
  }

  .btn-secondary {
    background: var(--surface);
    color: var(--ink);
  }

  .btn-secondary:hover {
    background: var(--surface-subtle);
    border-color: var(--ink-muted);
  }

  .btn-primary {
    background: var(--accent);
    border-color: var(--accent);
    color: #FFFFFF;
    padding: 0 18px;
  }

  .btn-primary:hover {
    background: var(--accent-hover);
    border-color: var(--accent-hover);
  }

  .btn-primary:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }
</style>
</head>
<body>
<div class="app">

  <header class="header">
    <h1>Tarkov Sensitivity</h1>
  </header>

  <!-- Primary Controls -->
  <section class="card">
    <div class="inputs-grid">
      <div class="field">
        <div class="field-header">
          <span class="field-title">Mouse DPI</span>
          <span class="field-hint">Sensor</span>
        </div>
        <div class="input-row">
          <div class="input-wrap">
            <input id="dpiInput" type="text" class="num-input" value="800" inputmode="decimal" />
            <span class="unit">DPI</span>
          </div>
        </div>
        <div class="pill-row" id="dpiPresets">
          <button type="button" class="pill-btn" data-dpi="400">400</button>
          <button type="button" class="pill-btn active" data-dpi="800">800</button>
          <button type="button" class="pill-btn" data-dpi="1600">1600</button>
          <button type="button" class="pill-btn" data-dpi="3200">3200</button>
        </div>
      </div>

      <div class="field">
        <div class="field-header">
          <span class="field-title">Turn distance</span>
          <span class="field-hint">higher = slower</span>
        </div>
        <div class="input-row">
          <button type="button" class="nudge-btn" id="btnMinus" title="Decrease turn distance by 0.5 cm">−0.5</button>
          <div class="input-wrap">
            <input id="cmInput" type="text" class="num-input" value="45.49" inputmode="decimal" />
            <span class="unit">cm</span>
          </div>
          <button type="button" class="nudge-btn" id="btnPlus" title="Increase turn distance by 0.5 cm">+0.5</button>
        </div>
        <div class="pill-row">
          <button type="button" class="pill-btn" data-nudge="-2">−2 cm</button>
          <button type="button" class="pill-btn" data-nudge="-1">−1 cm</button>
          <button type="button" class="pill-btn" data-nudge="1">+1 cm</button>
          <button type="button" class="pill-btn" data-nudge="2">+2 cm</button>
        </div>
      </div>
    </div>

    <div class="slider-wrap">
      <div class="slider-labels">
        <span>15 cm · fast</span>
        <span>cm / 360°</span>
        <span>75 cm · slow</span>
      </div>
      <input id="cmSlider" type="range" min="15" max="75" step="0.1" value="45.5" />
    </div>
  </section>

  <!-- Visual Mousepad Ruler -->
  <section class="card visual-card">
    <div class="section-label">
      <span>Mousepad travel</span>
      <span id="deltaBadge" class="delta-badge num">No change</span>
    </div>
    <div class="ruler-box" id="rulerBox" title="Drag to adjust cm/360°">
      <svg id="rulerSvg" viewBox="0 0 560 94" xmlns="http://www.w3.org/2000/svg"></svg>
    </div>
    <div class="ruler-legend">
      <div class="legend-items">
        <span class="legend-item"><span class="swatch swatch-180"></span><span id="legend180" class="num">180°: 22.7 cm</span></span>
        <span class="legend-item"><span class="swatch swatch-360"></span><span id="legend360" class="num">360°: 45.5 cm</span></span>
        <span class="legend-item" id="legendCurWrap"><span class="swatch swatch-cur"></span><span id="legendCur" class="num">Current: 45.5 cm</span></span>
      </div>
      <span id="inchReadout" class="num">17.9 in/360°</span>
    </div>
  </section>

  <!-- Output Readouts -->
  <section class="output-grid">
    <div class="readout-card">
      <div class="readout-top">
        <span class="field-title">Hipfire Sens</span>
        <span class="field-hint">Control.ini</span>
      </div>
      <input id="sensInput" type="text" class="readout-input" value="0.201" inputmode="decimal" />
      <div class="readout-sub">
        <span id="hipCompare" class="num">Current: 0.201</span>
        <span id="actualCmSub" class="num">45.49 cm</span>
      </div>
    </div>

    <div class="readout-card">
      <div class="readout-top">
        <span class="field-title">ADS Sens</span>
        <span class="field-hint num" id="adsHint">1× speed: 80 %</span>
      </div>
      <input id="adsInput" type="text" class="readout-input" value="0.220" inputmode="decimal" />
      <div class="seg-control" id="adsModeControl">
        <button type="button" class="seg-btn active" data-mode="recommended">80% Speed</button>
        <button type="button" class="seg-btn" data-mode="reddot">1:1 Red Dot</button>
        <button type="button" class="seg-btn" data-mode="hipfire" title="Use the same sensitivity value as hipfire">Same Value</button>
      </div>
    </div>
  </section>

  <!-- Config Targets -->
  <section class="card" style="padding: 13px 16px;">
    <div class="section-label" style="margin-bottom: 8px;">
      <span>Configuration files</span>
      <div class="config-header-actions">
        <span id="gameNotice" style="font-weight: 500; text-transform: none; letter-spacing: 0;"></span>
        <button type="button" class="pill-btn" id="sptChooseBtn" disabled>Choose SPT Folder</button>
      </div>
    </div>
    <div class="targets-list" id="targetsList"></div>
  </section>

  <!-- Footer -->
  <footer class="footer">
    <div id="statusMsg" class="status-msg"></div>
    <div class="btn-group">
      <button type="button" class="btn btn-secondary" id="resetBtn">Reset</button>
      <button type="button" class="btn btn-primary" id="saveBtn" disabled>Save to Config</button>
    </div>
  </footer>

</div>

<script>
  const state = {
    constant: 7315.2,
    reddotRatio: 1.3666666666666667,
    recommendedAdsFactor: 0.8,
    dpi: 800,
    cm360: 45.49,
    sens: 0.201,
    ads: 0.220,
    adsMode: "recommended",
    savedSens: 0.201,
    savedAds: 0.220,
    savedAdsMode: "recommended",
    targets: [],
    selectedIds: new Set(["eft", "arena", "spt"]),
    gameRunning: false,
    sptAmbiguous: false,
    busy: false,
  };

  const els = {
    dpiInput: document.getElementById("dpiInput"),
    cmInput: document.getElementById("cmInput"),
    cmSlider: document.getElementById("cmSlider"),
    sensInput: document.getElementById("sensInput"),
    adsInput: document.getElementById("adsInput"),
    adsHint: document.getElementById("adsHint"),
    adsModeControl: document.getElementById("adsModeControl"),
    dpiPresets: document.getElementById("dpiPresets"),
    rulerSvg: document.getElementById("rulerSvg"),
    rulerBox: document.getElementById("rulerBox"),
    deltaBadge: document.getElementById("deltaBadge"),
    legend180: document.getElementById("legend180"),
    legend360: document.getElementById("legend360"),
    legendCur: document.getElementById("legendCur"),
    legendCurWrap: document.getElementById("legendCurWrap"),
    inchReadout: document.getElementById("inchReadout"),
    hipCompare: document.getElementById("hipCompare"),
    actualCmSub: document.getElementById("actualCmSub"),
    targetsList: document.getElementById("targetsList"),
    sptChooseBtn: document.getElementById("sptChooseBtn"),
    gameNotice: document.getElementById("gameNotice"),
    statusMsg: document.getElementById("statusMsg"),
    resetBtn: document.getElementById("resetBtn"),
    saveBtn: document.getElementById("saveBtn"),
    btnMinus: document.getElementById("btnMinus"),
    btnPlus: document.getElementById("btnPlus"),
  };

  function parseNum(str) {
    if (typeof str === "number") return str;
    const cleaned = String(str).trim().replace(",", ".");
    const v = parseFloat(cleaned);
    return Number.isFinite(v) ? v : NaN;
  }

  function calcSens(dpi, cm) {
    return state.constant / (dpi * cm);
  }

  function calcCm(dpi, sens) {
    return state.constant / (dpi * sens);
  }

  function computeAds(sens, mode) {
    if (mode === "recommended") return sens * state.reddotRatio * state.recommendedAdsFactor;
    if (mode === "reddot") return sens * state.reddotRatio;
    if (mode === "hipfire") return sens;
    return state.ads;
  }

  function setStatus(text, kind = "") {
    els.statusMsg.textContent = text;
    els.statusMsg.className = "status-msg" + (kind ? " " + kind : "");
  }

  function getScaleMax() {
    const curCm = state.savedSens > 0 ? calcCm(state.dpi, state.savedSens) : state.cm360;
    const needed = Math.max(state.cm360, curCm, 50);
    if (needed <= 58) return 60;
    if (needed <= 76) return 80;
    return Math.ceil((needed + 10) / 10) * 10;
  }

  function renderRuler() {
    const W = 560;
    const padL = 14;
    const padR = 14;
    const trackW = W - padL - padR;
    const maxCm = getScaleMax();
    const toX = (cm) => padL + Math.max(0, Math.min(1, cm / maxCm)) * trackW;

    const roundedSens = Math.max(0.001, Math.round(state.sens * 1000) / 1000);
    const actualCm360 = calcCm(state.dpi, roundedSens);
    const actualCm180 = actualCm360 / 2;
    const savedCm360 = state.savedSens > 0 ? calcCm(state.dpi, state.savedSens) : null;

    const x0 = toX(0);
    const x180 = toX(actualCm180);
    const x360 = toX(actualCm360);
    const xSaved = savedCm360 !== null ? toX(savedCm360) : null;

    const stepMajor = maxCm <= 60 ? 5 : 10;
    const stepMinor = maxCm <= 60 ? 1 : 2;

    let ticks = "";
    for (let cm = 0; cm <= maxCm; cm += stepMinor) {
      const x = toX(cm);
      const isMajor = cm % stepMajor === 0;
      const y1 = 56;
      const y2 = isMajor ? 68 : 62;
      const stroke = isMajor ? "#B4B1A6" : "#DBD8CF";
      ticks += `<line x1="${x.toFixed(1)}" y1="${y1}" x2="${x.toFixed(1)}" y2="${y2}" stroke="${stroke}" stroke-width="1" />`;
      if (isMajor) {
        ticks += `<text x="${x.toFixed(1)}" y="82" text-anchor="middle" font-size="9.5" fill="#7D7B74" font-variant-numeric="tabular-nums">${cm}</text>`;
      }
    }

    // Ghost saved line if different
    let savedMarkup = "";
    const diffCm = savedCm360 !== null ? actualCm360 - savedCm360 : 0;
    const showSaved = xSaved !== null && Math.abs(diffCm) >= 0.05;
    if (showSaved) {
      const lblAnchor = xSaved > W - 55 ? "end" : "start";
      const lblDx = lblAnchor === "end" ? -4 : 4;
      savedMarkup = `
        <line x1="${xSaved.toFixed(1)}" y1="18" x2="${xSaved.toFixed(1)}" y2="56"
              stroke="#9B9990" stroke-width="1.5" stroke-dasharray="3 2.5" />
        <text x="${(xSaved + lblDx).toFixed(1)}" y="14" text-anchor="${lblAnchor}"
              font-size="9.5" fill="#8A8880">Current</text>
      `;
    }

    // Labels for 180 and 360 markers
    const x360Clamped = Math.min(W - 38, Math.max(38, x360));
    const x180Clamped = Math.min(x360Clamped - 48, Math.max(32, x180));

    els.rulerSvg.innerHTML = `
      <!-- Track background -->
      <rect x="${padL}" y="38" width="${trackW}" height="12" rx="3" fill="#EFECE5" />
      <!-- 360 fill -->
      <rect x="${x0}" y="38" width="${Math.max(0, x360 - x0).toFixed(1)}" height="12" rx="3" fill="rgba(226, 88, 34, 0.22)" />
      <!-- 180 fill -->
      <rect x="${x0}" y="38" width="${Math.max(0, x180 - x0).toFixed(1)}" height="12" rx="3" fill="rgba(26, 26, 25, 0.14)" />

      <!-- Baseline -->
      <line x1="${padL}" y1="56" x2="${W - padR}" y2="56" stroke="#D1CFC7" stroke-width="1" />
      ${ticks}
      <text x="${W - padR}" y="92" text-anchor="end" font-size="9" fill="#9B9990">cm</text>

      ${savedMarkup}

      <!-- 180° Marker -->
      <line x1="${x180.toFixed(1)}" y1="28" x2="${x180.toFixed(1)}" y2="54" stroke="#1A1A19" stroke-width="1.5" />
      <circle cx="${x180.toFixed(1)}" cy="44" r="3.5" fill="#1A1A19" />
      <text x="${x180Clamped.toFixed(1)}" y="24" text-anchor="middle" font-size="10" font-weight="600" fill="#1A1A19">180°</text>

      <!-- 360° Marker (Braun Signal Orange) -->
      <line x1="${x360.toFixed(1)}" y1="26" x2="${x360.toFixed(1)}" y2="56" stroke="#E25822" stroke-width="2" />
      <circle cx="${x360.toFixed(1)}" cy="44" r="5.5" fill="#E25822" stroke="#FFFFFF" stroke-width="2" />
      <text x="${x360Clamped.toFixed(1)}" y="22" text-anchor="middle" font-size="10.5" font-weight="700" fill="#E25822">360°</text>
    `;

    // Legend & delta
    els.legend180.textContent = `180°: ${actualCm180.toFixed(1)} cm`;
    els.legend360.textContent = `360°: ${actualCm360.toFixed(2)} cm`;
    els.inchReadout.textContent = `${(actualCm360 / 2.54).toFixed(2)} in/360°`;

    if (savedCm360 !== null) {
      els.legendCurWrap.style.display = "flex";
      els.legendCur.textContent = `Current: ${savedCm360.toFixed(2)} cm`;
      if (Math.abs(diffCm) < 0.05) {
        els.deltaBadge.textContent = "Matches current value";
        els.deltaBadge.className = "delta-badge num";
      } else {
        const sign = diffCm > 0 ? "+" : "";
        const dir = diffCm > 0 ? "slower" : "faster";
        els.deltaBadge.textContent = `${sign}${diffCm.toFixed(2)} cm · ${dir}`;
        els.deltaBadge.className = "delta-badge changed num";
      }
    } else {
      els.legendCurWrap.style.display = "none";
      els.deltaBadge.textContent = `${actualCm360.toFixed(2)} cm / 360°`;
      els.deltaBadge.className = "delta-badge num";
    }
  }

  function renderTargets() {
    els.targetsList.innerHTML = "";
    let foundCount = 0;

    for (const t of state.targets) {
      if (t.exists) foundCount++;
      const row = document.createElement("label");
      row.className = "target-row" + (t.exists ? "" : " disabled");

      const checked = t.exists && state.selectedIds.has(t.id);
      const valText = t.exists
        ? (typeof t.sens === "number"
            ? `${t.sens.toFixed(3)} / ${(t.adsSens ?? 0).toFixed(3)}`
            : "Read error")
        : (t.id === "spt" && state.sptAmbiguous ? "Multiple found" : "Not found");
      if (t.id === "spt" && t.path) row.title = t.path;

      row.innerHTML = `
        <span class="target-left">
          <input type="checkbox" data-id="${t.id}" ${checked ? "checked" : ""} ${t.exists ? "" : "disabled"} />
          <span class="status-dot ${t.exists ? "found" : ""}"></span>
          <span class="target-name" title="${t.name}">${t.short === "EFT" ? "EFT" : t.name}</span>
        </span>
        <span class="target-vals">${valText}</span>
      `;

      const cb = row.querySelector("input");
      cb.addEventListener("change", () => {
        if (cb.checked) state.selectedIds.add(t.id);
        else state.selectedIds.delete(t.id);
        updateSaveBtnState();
      });

      els.targetsList.appendChild(row);
    }

    els.gameNotice.textContent = state.gameRunning
      ? "Tarkov is running. Restart after saving."
      : `${foundCount} of ${state.targets.length} found`;

    updateSaveBtnState();
  }

  function updateSaveBtnState() {
    const anySelected = state.targets.some(
      (t) => t.exists && state.selectedIds.has(t.id)
    );
    els.saveBtn.disabled = state.busy || !anySelected;
    els.sptChooseBtn.disabled = state.busy;
  }

  function syncUI(skipField = null) {
    const roundedSens = Math.max(0.001, Math.round(state.sens * 1000) / 1000);
    const roundedAds = Math.max(0.001, Math.round(state.ads * 1000) / 1000);
    const exactCmForRounded = calcCm(state.dpi, roundedSens);

    if (skipField !== "dpi") {
      els.dpiInput.value = Number.isInteger(state.dpi) ? String(state.dpi) : state.dpi.toFixed(0);
    }
    if (skipField !== "cm") {
      els.cmInput.value = state.cm360.toFixed(2);
    }
    if (skipField !== "slider") {
      const clamped = Math.min(75, Math.max(15, state.cm360));
      els.cmSlider.value = clamped.toFixed(1);
    }
    if (skipField !== "sens") {
      els.sensInput.value = roundedSens.toFixed(3);
    }
    if (skipField !== "ads") {
      els.adsInput.value = roundedAds.toFixed(3);
    }

    // DPI preset active state
    els.dpiPresets.querySelectorAll(".pill-btn").forEach((btn) => {
      btn.classList.toggle("active", Number(btn.dataset.dpi) === Math.round(state.dpi));
    });

    // ADS mode and relative speed readout
    els.adsModeControl.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === state.adsMode);
    });
    const reddotEqualSens = roundedSens * state.reddotRatio;
    const adsSpeedPct = reddotEqualSens > 0 ? (roundedAds / reddotEqualSens) * 100 : 0;
    els.adsHint.textContent = `1× speed: ${Math.round(adsSpeedPct)} %`;

    // Compare line
    if (typeof state.savedSens === "number" && state.savedSens > 0) {
      if (Math.abs(roundedSens - state.savedSens) >= 0.0005) {
        els.hipCompare.textContent = `${state.savedSens.toFixed(3)} → ${roundedSens.toFixed(3)}`;
      } else {
        els.hipCompare.textContent = `Current: ${state.savedSens.toFixed(3)}`;
      }
    }
    els.actualCmSub.textContent = `exactly ${exactCmForRounded.toFixed(2)} cm`;

    renderRuler();
  }

  function updateFromCm(newCm, skipField = null) {
    if (!Number.isFinite(newCm) || newCm <= 1) return;
    state.cm360 = newCm;
    state.sens = calcSens(state.dpi, state.cm360);
    if (state.adsMode !== "manual") {
      state.ads = computeAds(state.sens, state.adsMode);
    }
    syncUI(skipField);
  }

  function updateFromDpi(newDpi, skipField = null) {
    if (!Number.isFinite(newDpi) || newDpi < 50) return;
    state.dpi = newDpi;
    state.sens = calcSens(state.dpi, state.cm360);
    if (state.adsMode !== "manual") {
      state.ads = computeAds(state.sens, state.adsMode);
    }
    syncUI(skipField);
  }

  function updateFromSens(newSens, skipField = null) {
    if (!Number.isFinite(newSens) || newSens <= 0.0005) return;
    state.sens = newSens;
    state.cm360 = calcCm(state.dpi, state.sens);
    if (state.adsMode !== "manual") {
      state.ads = computeAds(state.sens, state.adsMode);
    }
    syncUI(skipField);
  }

  // Event listeners
  els.dpiInput.addEventListener("input", () => {
    const v = parseNum(els.dpiInput.value);
    if (v >= 50) updateFromDpi(v, "dpi");
  });
  els.dpiInput.addEventListener("blur", () => syncUI());

  els.dpiPresets.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-dpi]");
    if (!btn) return;
    updateFromDpi(Number(btn.dataset.dpi));
  });

  els.cmInput.addEventListener("input", () => {
    const v = parseNum(els.cmInput.value);
    if (v > 1 && v < 500) updateFromCm(v, "cm");
  });
  els.cmInput.addEventListener("blur", () => syncUI());

  els.cmSlider.addEventListener("input", () => {
    updateFromCm(parseFloat(els.cmSlider.value), "slider");
  });

  els.btnMinus.addEventListener("click", () => updateFromCm(Math.max(5, state.cm360 - 0.5)));
  els.btnPlus.addEventListener("click", () => updateFromCm(state.cm360 + 0.5));

  document.querySelectorAll("[data-nudge]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const delta = parseFloat(btn.dataset.nudge);
      updateFromCm(Math.max(5, state.cm360 + delta));
    });
  });

  els.sensInput.addEventListener("input", () => {
    const v = parseNum(els.sensInput.value);
    if (v > 0.001 && v <= 5) updateFromSens(v, "sens");
  });
  els.sensInput.addEventListener("blur", () => syncUI());

  els.adsInput.addEventListener("input", () => {
    const v = parseNum(els.adsInput.value);
    if (v > 0.001 && v <= 5) {
      state.ads = v;
      state.adsMode = "manual";
      syncUI("ads");
    }
  });
  els.adsInput.addEventListener("blur", () => syncUI());

  els.adsModeControl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mode]");
    if (!btn) return;
    state.adsMode = btn.dataset.mode;
    state.ads = computeAds(state.sens, state.adsMode);
    syncUI();
  });

  // Direct drag on SVG ruler
  let draggingRuler = false;
  function handleRulerPointer(clientX) {
    const rect = els.rulerSvg.getBoundingClientRect();
    const padL = (14 / 560) * rect.width;
    const padR = (14 / 560) * rect.width;
    const frac = Math.max(0.05, Math.min(1, (clientX - rect.left - padL) / (rect.width - padL - padR)));
    const cm = Math.round(frac * getScaleMax() * 10) / 10;
    updateFromCm(Math.max(5, cm));
  }
  els.rulerBox.addEventListener("pointerdown", (e) => {
    draggingRuler = true;
    els.rulerBox.setPointerCapture(e.pointerId);
    handleRulerPointer(e.clientX);
  });
  els.rulerBox.addEventListener("pointermove", (e) => {
    if (draggingRuler) handleRulerPointer(e.clientX);
  });
  els.rulerBox.addEventListener("pointerup", () => { draggingRuler = false; });
  els.rulerBox.addEventListener("pointercancel", () => { draggingRuler = false; });

  els.resetBtn.addEventListener("click", () => {
    if (typeof state.savedSens === "number" && state.savedSens > 0) {
      state.sens = state.savedSens;
      state.ads = state.savedAds;
      state.adsMode = state.savedAdsMode;
      state.cm360 = calcCm(state.dpi, state.sens);
      syncUI();
      setStatus("Restored saved values.");
    }
  });

  els.sptChooseBtn.addEventListener("click", async () => {
    if (state.busy || !window.pywebview?.api) return;
    state.busy = true;
    updateSaveBtnState();
    try {
      const result = await window.pywebview.api.choose_spt_folder();
      if (result.error) {
        setStatus(result.error, "err");
      } else if (result.targets) {
        state.targets = result.targets;
        state.sptAmbiguous = false;
        state.selectedIds.add("spt");
        renderTargets();
        setStatus(result.message, "ok");
      }
    } catch (error) {
      setStatus("Could not open SPT folder: " + error, "err");
    } finally {
      state.busy = false;
      updateSaveBtnState();
    }
  });

  els.saveBtn.addEventListener("click", async () => {
    if (state.busy || !window.pywebview?.api) return;
    const roundedSens = Math.round(state.sens * 1000) / 1000;
    const roundedAds = Math.round(state.ads * 1000) / 1000;
    const ids = Array.from(state.selectedIds);

    state.busy = true;
    updateSaveBtnState();
    setStatus("Saving…");
    try {
      const res = await window.pywebview.api.save_settings(
        roundedSens,
        roundedAds,
        ids,
        state.dpi,
        state.adsMode
      );
      if (res.targets) state.targets = res.targets;
      state.gameRunning = !!res.gameRunning;
      if (res.ok) {
        state.savedSens = res.savedSens;
        state.savedAds = res.savedAds;
        state.savedAdsMode = state.adsMode;
        state.sens = res.savedSens;
        state.ads = res.savedAds;
        state.cm360 = calcCm(state.dpi, state.sens);
        setStatus(res.message, "ok");
      } else {
        setStatus(res.message || "Could not save.", "err");
      }
      renderTargets();
      syncUI();
    } catch (err) {
      setStatus("Error: " + err, "err");
    } finally {
      state.busy = false;
      updateSaveBtnState();
    }
  });

  async function init() {
    try {
      const data = await window.pywebview.api.get_initial_state();
      state.constant = data.constant;
      state.reddotRatio = data.reddotRatio;
      state.recommendedAdsFactor = data.recommendedAdsFactor;
      state.dpi = data.dpi;
      state.sens = data.currentSens;
      state.ads = data.currentAds;
      state.savedSens = data.currentSens;
      state.savedAds = data.currentAds;
      state.cm360 = data.currentCm360;
      state.adsMode = data.adsMode;
      state.savedAdsMode = data.adsMode;
      state.targets = data.targets;
      state.gameRunning = !!data.gameRunning;
      state.sptAmbiguous = data.sptAmbiguous;
      state.selectedIds = new Set(data.targets.filter((t) => t.exists).map((t) => t.id));
      renderTargets();
      syncUI();
      requestAnimationFrame(() => {
        const appEl = document.querySelector(".app");
        if (appEl && window.pywebview && window.pywebview.api && window.pywebview.api.fit_window) {
          window.pywebview.api.fit_window(appEl.scrollHeight, window.innerHeight);
        }
      });
    } catch (err) {
      setStatus("Could not load settings: " + err, "err");
    }
  }

  if (window.pywebview && window.pywebview.api) {
    init();
  } else {
    window.addEventListener("pywebviewready", init);
  }
</script>
</body>
</html>
"""


def get_icon_path():
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.join(base_dir, "tarkovsens.ico")
    return candidate if os.path.isfile(candidate) else None


def main():
    api = TarkovSensAPI()
    window = webview.create_window(
        title="Tarkov Sensitivity",
        html=HTML_UI,
        js_api=api,
        width=660,
        height=752,
        min_size=(580, 620),
        background_color="#F2F1EC",
    )
    api.attach_window(window)
    webview.start(gui="edgechromium", icon=get_icon_path())


if __name__ == "__main__":
    main()
