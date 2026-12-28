import ctypes
import os
import subprocess
import sys

try:
    import webview
except ImportError:
    webview = None

from tarkovsens import (
    APP_VERSION,
    RECOMMENDED_ADS_FACTOR,
    REDDOT_RATIO,
    TARKOV_SENS_CONSTANT,
    VALID_ADS_MODES,
    VALID_THEMES,
    calculate_ads_sensitivity,
    calculate_cm_per_360,
    default_config_targets,
    detect_ads_mode,
    find_spt_configs,
    load_prefs,
    read_config_target,
    save_prefs,
    spt_configs_in_folder,
    write_config_sensitivity,
)

LIGHT_BG = "#F2F1EC"
DARK_BG = "#171715"
DEFAULT_WIDTH = 660
DEFAULT_HEIGHT = 768
MIN_WIDTH = 580
MIN_HEIGHT = 620


def detect_windows_dark_mode():
    """Return True when Windows AppsUseLightTheme is set to dark mode."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
    except Exception:
        return False


def resolve_is_dark(theme):
    if theme == "dark":
        return True
    if theme == "light":
        return False
    return detect_windows_dark_mode()


def resolve_initial_background(theme):
    return DARK_BG if resolve_is_dark(theme) else LIGHT_BG


def apply_windows_titlebar_theme(title, is_dark):
    """Match the native Windows 10/11 title bar to the active theme when possible."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        value = ctypes.c_int(1 if is_dark else 0)
        for attr in (20, 19):
            res = dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
            if res == 0:
                return True
    except Exception:
        pass
    return False


def clamp_window_geometry(saved_window, screens):
    """Clamp saved window coordinates and dimensions inside attached monitors."""
    if not isinstance(saved_window, dict):
        return {"width": DEFAULT_WIDTH, "height": DEFAULT_HEIGHT, "x": None, "y": None}

    raw_w = saved_window.get("width", DEFAULT_WIDTH)
    raw_h = saved_window.get("height", DEFAULT_HEIGHT)
    raw_x = saved_window.get("x")
    raw_y = saved_window.get("y")

    try:
        width = max(MIN_WIDTH, min(920, int(round(float(raw_w)))))
        height = max(MIN_HEIGHT, min(1100, int(round(float(raw_h)))))
    except (TypeError, ValueError):
        width, height = DEFAULT_WIDTH, DEFAULT_HEIGHT

    screen_rects = []
    for scr in screens or []:
        sx = int(getattr(scr, "x", 0) or 0)
        sy = int(getattr(scr, "y", 0) or 0)
        sw = int(getattr(scr, "width", 0) or 0)
        sh = int(getattr(scr, "height", 0) or 0)
        if sw > 0 and sh > 0:
            screen_rects.append((sx, sy, sw, sh))

    if not screen_rects:
        return {"width": width, "height": height, "x": None, "y": None}

    if not isinstance(raw_x, (int, float)) or not isinstance(raw_y, (int, float)):
        sx, sy, sw, sh = screen_rects[0]
        return {
            "width": min(width, max(MIN_WIDTH, sw - 40)),
            "height": min(height, max(MIN_HEIGHT, int(sh * 0.92))),
            "x": None,
            "y": None,
        }

    x = int(round(float(raw_x)))
    y = int(round(float(raw_y)))

    cx = x + width // 2
    cy = y + height // 2
    chosen = screen_rects[0]
    for rect in screen_rects:
        sx, sy, sw, sh = rect
        if sx <= cx <= sx + sw and sy <= cy <= sy + sh:
            chosen = rect
            break

    sx, sy, sw, sh = chosen
    width = min(width, max(MIN_WIDTH, sw - 24))
    height = min(height, max(MIN_HEIGHT, int(sh * 0.92)))
    max_x = max(sx, sx + sw - width)
    max_y = max(sy, sy + sh - height)
    x = max(sx, min(x, max_x))
    y = max(sy, min(y, max_y))
    return {"width": width, "height": height, "x": x, "y": y}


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
    def __init__(self, prefs_path=None, appdata=None, game_running_fn=None):
        self._window = None
        self._spt_path = None
        self._prefs_path = prefs_path
        self._appdata = appdata
        self._game_running_fn = game_running_fn or is_tarkov_running
        self._last_backup = []

    def _load_prefs(self):
        return load_prefs(self._prefs_path)

    def _save_prefs(self, prefs):
        return save_prefs(prefs, self._prefs_path)

    def _config_targets(self):
        return default_config_targets(appdata=self._appdata, spt_path=self._spt_path)

    def attach_window(self, window):
        self._window = window

    def capture_window_geometry(self):
        if not self._window:
            return False
        try:
            geom = {
                "x": int(self._window.x),
                "y": int(self._window.y),
                "width": int(self._window.width),
                "height": int(self._window.height),
            }
            if geom["width"] < MIN_WIDTH or geom["height"] < MIN_HEIGHT:
                return False
            prefs = self._load_prefs()
            prefs["window"] = geom
            return self._save_prefs(prefs)
        except Exception:
            return False

    def choose_spt_folder(self):
        if not self._window or webview is None:
            return {}

        directory = os.path.dirname(self._spt_path) if self._spt_path else ""
        selection = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, directory=directory
        )
        if not selection:
            return {}

        return self.select_spt_folder_path(selection[0])

    def select_spt_folder_path(self, folder_path):
        paths = spt_configs_in_folder(folder_path)
        if not paths:
            return {
                "error": "No SPT Control.ini found. Launch SPT once or choose your SPT root folder."
            }
        if len(paths) != 1:
            return {
                "error": "Multiple SPT configs found. Choose the specific user/sptsettings folder instead."
            }

        self._spt_path = next(iter(paths))
        prefs = self._load_prefs()
        prefs["spt_config_path"] = self._spt_path
        selected_ids = prefs.get("selected_ids")
        if isinstance(selected_ids, list) and "spt" not in selected_ids:
            prefs["selected_ids"] = [*selected_ids, "spt"]
        saved = self._save_prefs(prefs)
        return {
            "targets": [read_config_target(target) for target in self._config_targets()],
            "message": (
                "SPT folder selected."
                if saved
                else "SPT folder selected, but preferences could not be saved."
            ),
        }

    def save_ui_prefs(self, patch):
        """Persist non-destructive UI preferences (theme, dpi, ads_mode, selected_ids)."""
        if not isinstance(patch, dict):
            return {"ok": False}

        prefs = self._load_prefs()
        changed = False

        if "theme" in patch and patch["theme"] in VALID_THEMES:
            prefs["theme"] = patch["theme"]
            changed = True
            apply_windows_titlebar_theme(
                "Tarkov Sensitivity", resolve_is_dark(patch["theme"])
            )

        if "dpi" in patch:
            try:
                dpi_val = float(patch["dpi"])
                if 50 <= dpi_val <= 50000:
                    prefs["dpi"] = dpi_val
                    changed = True
            except (TypeError, ValueError):
                pass

        if "ads_mode" in patch and patch["ads_mode"] in VALID_ADS_MODES:
            prefs["ads_mode"] = patch["ads_mode"]
            changed = True

        if "selected_ids" in patch and isinstance(patch["selected_ids"], list):
            allowed = {"eft", "arena", "spt"}
            cleaned = [i for i in patch["selected_ids"] if i in allowed]
            prefs["selected_ids"] = cleaned
            changed = True

        if not changed:
            return {"ok": True}
        return {"ok": self._save_prefs(prefs)}

    def fit_window(self, content_height, inner_height):
        """Ensure the window is tall enough to show all content without a vertical scrollbar."""
        if not self._window or webview is None:
            return
        try:
            content_h = int(round(float(content_height)))
            inner_h = int(round(float(inner_height)))
            if content_h <= 0 or inner_h <= 0:
                return
            chrome_h = max(32, self._window.height - inner_h)
            target_h = content_h + chrome_h + 6
            max_h = 960
            if webview.screens:
                scr = webview.screens[0]
                max_h = int(scr.height * 0.90)
            target_h = max(MIN_HEIGHT, min(target_h, max_h))
            if abs(self._window.height - target_h) >= 4:
                self._window.resize(self._window.width, target_h)
        except Exception:
            pass

    def get_initial_state(self):
        prefs = self._load_prefs()
        spt_configs = find_spt_configs(prefs)
        self._spt_path = next(iter(spt_configs)) if len(spt_configs) == 1 else None
        if self._spt_path and self._spt_path != prefs.get("spt_config_path"):
            prefs["spt_config_path"] = self._spt_path
            self._save_prefs(prefs)

        targets = [read_config_target(t) for t in self._config_targets()]
        try:
            dpi = float(prefs.get("dpi", 800) or 800)
            if dpi < 50 or dpi > 50000:
                dpi = 800.0
        except (TypeError, ValueError):
            dpi = 800.0

        primary = next(
            (
                t
                for t in targets
                if t["exists"]
                and isinstance(t["sens"], (int, float))
                and t["sens"] > 0
            ),
            None,
        )
        ads_mode = prefs.get("ads_mode", "recommended")
        current_sens = primary["sens"] if primary else 0.200
        if primary and isinstance(primary["adsSens"], (int, float)) and primary["adsSens"] > 0:
            current_ads = primary["adsSens"]
        elif ads_mode in ("recommended", "reddot", "hipfire"):
            current_ads = round(calculate_ads_sensitivity(current_sens, ads_mode), 3)
        else:
            current_ads = round(
                calculate_ads_sensitivity(current_sens, "recommended"), 3
            )

        current_cm360 = calculate_cm_per_360(current_sens, dpi)

        if primary:
            ads_mode = detect_ads_mode(current_sens, current_ads, fallback=ads_mode)

        existing_ids = [t["id"] for t in targets if t["exists"]]
        stored_selected = prefs.get("selected_ids")
        if isinstance(stored_selected, list):
            selected_ids = [i for i in stored_selected if i in existing_ids]
        else:
            selected_ids = existing_ids

        theme = prefs.get("theme", "system")
        apply_windows_titlebar_theme("Tarkov Sensitivity", resolve_is_dark(theme))

        return {
            "version": APP_VERSION,
            "constant": TARKOV_SENS_CONSTANT,
            "reddotRatio": REDDOT_RATIO,
            "recommendedAdsFactor": RECOMMENDED_ADS_FACTOR,
            "dpi": dpi,
            "currentSens": current_sens,
            "currentAds": current_ads,
            "currentCm360": round(current_cm360, 2),
            "adsMode": ads_mode,
            "theme": theme,
            "selectedIds": selected_ids,
            "targets": targets,
            "sptAmbiguous": len(spt_configs) > 1,
            "gameRunning": bool(self._game_running_fn()),
            "canUndo": bool(self._last_backup),
        }

    def save_settings(self, mouse_sens, ads_sens, selected_ids, dpi, ads_mode):
        try:
            sens_val = round(float(mouse_sens), 3)
            ads_val = round(float(ads_sens), 3)
            dpi_val = float(dpi)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Enter valid numeric values."}

        if sens_val <= 0 or ads_val <= 0 or dpi_val < 50 or dpi_val > 50000:
            return {
                "ok": False,
                "message": "Values must be positive (DPI between 50 and 50000).",
            }

        selected_set = set(selected_ids or [])
        updated = []
        errors = []
        backup_entries = []

        config_targets = self._config_targets()
        for target in config_targets:
            if target["id"] not in selected_set:
                continue
            path = target["path"]
            if not path or not os.path.isfile(path):
                errors.append(f"{target['short']}: file not found")
                continue
            try:
                prev = write_config_sensitivity(path, sens_val, ads_val)
                backup_entries.append(
                    {
                        "id": target["id"],
                        "short": target["short"],
                        "path": path,
                        "previousSens": prev["previousSens"],
                        "previousAds": prev["previousAds"],
                    }
                )
                updated.append(target["short"])
            except Exception as exc:
                errors.append(f"{target['short']}: {exc}")

        if backup_entries:
            self._last_backup = backup_entries

        prefs = self._load_prefs()
        prefs["dpi"] = dpi_val
        if ads_mode in VALID_ADS_MODES:
            prefs["ads_mode"] = ads_mode
        prefs["selected_ids"] = [
            t["id"] for t in config_targets if t["id"] in selected_set
        ]
        if self._spt_path:
            prefs["spt_config_path"] = self._spt_path
        self._save_prefs(prefs)

        targets = [read_config_target(t) for t in config_targets]
        game_running = bool(self._game_running_fn())

        if updated and not errors:
            msg = f"Saved to {', '.join(updated)}."
            if game_running:
                msg += " Restart Tarkov to apply."
            return {
                "ok": True,
                "message": msg,
                "targets": targets,
                "savedSens": sens_val,
                "savedAds": ads_val,
                "gameRunning": game_running,
                "canUndo": bool(self._last_backup),
            }
        if updated and errors:
            return {
                "ok": True,
                "message": f"Saved to {', '.join(updated)}. Failed: {'; '.join(errors)}",
                "targets": targets,
                "savedSens": sens_val,
                "savedAds": ads_val,
                "gameRunning": game_running,
                "canUndo": bool(self._last_backup),
            }
        return {
            "ok": False,
            "message": "; ".join(errors) if errors else "Select at least one config file.",
            "targets": targets,
            "gameRunning": game_running,
            "canUndo": bool(self._last_backup),
        }

    def undo_last_save(self):
        """Restore the previous sensitivity values written before the last Save."""
        if not self._last_backup:
            return {"ok": False, "message": "Nothing to undo.", "canUndo": False}

        restored = []
        errors = []
        primary_sens = None
        primary_ads = None

        for entry in self._last_backup:
            path = entry["path"]
            prev_sens = entry["previousSens"]
            prev_ads = entry["previousAds"]
            if not path or not os.path.isfile(path):
                errors.append(f"{entry['short']}: file not found")
                continue
            try:
                write_config_sensitivity(path, prev_sens, prev_ads)
                restored.append(entry["short"])
                if primary_sens is None and isinstance(prev_sens, (int, float)):
                    primary_sens = prev_sens
                    primary_ads = prev_ads
            except Exception as exc:
                errors.append(f"{entry['short']}: {exc}")

        if restored and not errors:
            self._last_backup = []

        targets = [read_config_target(t) for t in self._config_targets()]
        game_running = bool(self._game_running_fn())

        if restored and not errors:
            return {
                "ok": True,
                "message": f"Restored previous values in {', '.join(restored)}.",
                "targets": targets,
                "restoredSens": primary_sens,
                "restoredAds": primary_ads,
                "gameRunning": game_running,
                "canUndo": False,
            }
        return {
            "ok": False,
            "message": f"Undo failed: {'; '.join(errors)}",
            "targets": targets,
            "gameRunning": game_running,
            "canUndo": bool(self._last_backup),
        }


HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<meta name="color-scheme" content="light dark" />
<title>Tarkov Sensitivity</title>
<script>
(function () {
  try {
    var saved = localStorage.getItem("tarkovsens-theme");
    if (saved === "light" || saved === "dark") {
      document.querySelector('meta[name="color-scheme"]').content = saved;
      document.documentElement.dataset.theme = saved;
    }
  } catch (e) {}
})();
</script>
<style>
  :root {
    color-scheme: light dark;

    /* Light tokens (warm Braun alabaster) */
    --bg-light: #F2F1EC;
    --surface-light: #FFFFFF;
    --surface-subtle-light: #F7F6F2;
    --ink-light: #1A1A19;
    --ink-muted-light: #595853;
    --ink-secondary-light: #66645E;
    --line-light: #D5D2C8;
    --line-soft-light: #E8E5DC;
    --input-border-light: #8A877D;
    --accent-light: #C44514;
    --accent-hover-light: #A8390F;
    --accent-ink-light: #FFFFFF;
    --accent-soft-light: #FBECE6;
    --accent-border-light: rgba(196, 69, 20, 0.38);
    --accent-text-light: #A8390F;
    --ok-light: #1E6B3E;
    --err-light: #B42318;
    --err-soft-light: #FDECEB;
    --focus-ring-light: #1A1A19;
    --ruler-track-light: #E4E1D8;
    --ruler-fill-360-light: rgba(196, 69, 20, 0.22);
    --ruler-fill-180-light: rgba(26, 26, 25, 0.16);
    --ruler-tick-major-light: #8A877D;
    --ruler-tick-minor-light: #C6C3B9;
    --seg-active-light: #FFFFFF;
    --seg-shadow-light: 0 1px 2px rgba(0, 0, 0, 0.08);

    /* Dark tokens (warm Braun charcoal) */
    --bg-dark: #171715;
    --surface-dark: #21211E;
    --surface-subtle-dark: #2A2925;
    --ink-dark: #F2F0EA;
    --ink-muted-dark: #B5B2A8;
    --ink-secondary-dark: #9E9B91;
    --line-dark: #3B3A35;
    --line-soft-dark: #2F2E2A;
    --input-border-dark: #7D7A72;
    --accent-dark: #F0723A;
    --accent-hover-dark: #FF8752;
    --accent-ink-dark: #14110F;
    --accent-soft-dark: #3A271E;
    --accent-border-dark: rgba(240, 114, 58, 0.45);
    --accent-text-dark: #FF9A6C;
    --ok-dark: #56C27D;
    --err-dark: #F97066;
    --err-soft-dark: #3B1F1D;
    --focus-ring-dark: #F2F0EA;
    --ruler-track-dark: #35342F;
    --ruler-fill-360-dark: rgba(240, 114, 58, 0.28);
    --ruler-fill-180-dark: rgba(242, 240, 234, 0.20);
    --ruler-tick-major-dark: #7D7A72;
    --ruler-tick-minor-dark: #4C4A43;
    --seg-active-dark: #363530;
    --seg-shadow-dark: 0 1px 2px rgba(0, 0, 0, 0.4);

    /* Resolved active tokens (light default) */
    --bg: var(--bg-light);
    --surface: var(--surface-light);
    --surface-subtle: var(--surface-subtle-light);
    --ink: var(--ink-light);
    --ink-muted: var(--ink-muted-light);
    --ink-secondary: var(--ink-secondary-light);
    --line: var(--line-light);
    --line-soft: var(--line-soft-light);
    --input-border: var(--input-border-light);
    --accent: var(--accent-light);
    --accent-hover: var(--accent-hover-light);
    --accent-ink: var(--accent-ink-light);
    --accent-soft: var(--accent-soft-light);
    --accent-border: var(--accent-border-light);
    --accent-text: var(--accent-text-light);
    --ok: var(--ok-light);
    --err: var(--err-light);
    --err-soft: var(--err-soft-light);
    --focus-ring: var(--focus-ring-light);
    --ruler-track: var(--ruler-track-light);
    --ruler-fill-360: var(--ruler-fill-360-light);
    --ruler-fill-180: var(--ruler-fill-180-light);
    --ruler-tick-major: var(--ruler-tick-major-light);
    --ruler-tick-minor: var(--ruler-tick-minor-light);
    --seg-active: var(--seg-active-light);
    --seg-shadow: var(--seg-shadow-light);

    --radius: 8px;
    --radius-sm: 5px;
    accent-color: var(--accent);
  }

  :root:has(> head > meta[name="color-scheme"][content="dark"]) {
    color-scheme: dark;
  }

  :root:has(> head > meta[name="color-scheme"][content="light"]) {
    color-scheme: light;
  }

  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: var(--bg-dark);
      --surface: var(--surface-dark);
      --surface-subtle: var(--surface-subtle-dark);
      --ink: var(--ink-dark);
      --ink-muted: var(--ink-muted-dark);
      --ink-secondary: var(--ink-secondary-dark);
      --line: var(--line-dark);
      --line-soft: var(--line-soft-dark);
      --input-border: var(--input-border-dark);
      --accent: var(--accent-dark);
      --accent-hover: var(--accent-hover-dark);
      --accent-ink: var(--accent-ink-dark);
      --accent-soft: var(--accent-soft-dark);
      --accent-border: var(--accent-border-dark);
      --accent-text: var(--accent-text-dark);
      --ok: var(--ok-dark);
      --err: var(--err-dark);
      --err-soft: var(--err-soft-dark);
      --focus-ring: var(--focus-ring-dark);
      --ruler-track: var(--ruler-track-dark);
      --ruler-fill-360: var(--ruler-fill-360-dark);
      --ruler-fill-180: var(--ruler-fill-180-dark);
      --ruler-tick-major: var(--ruler-tick-major-dark);
      --ruler-tick-minor: var(--ruler-tick-minor-dark);
      --seg-active: var(--seg-active-dark);
      --seg-shadow: var(--seg-shadow-dark);
    }
  }

  :root[data-theme="dark"] {
    color-scheme: dark;
    --bg: var(--bg-dark);
    --surface: var(--surface-dark);
    --surface-subtle: var(--surface-subtle-dark);
    --ink: var(--ink-dark);
    --ink-muted: var(--ink-muted-dark);
    --ink-secondary: var(--ink-secondary-dark);
    --line: var(--line-dark);
    --line-soft: var(--line-soft-dark);
    --input-border: var(--input-border-dark);
    --accent: var(--accent-dark);
    --accent-hover: var(--accent-hover-dark);
    --accent-ink: var(--accent-ink-dark);
    --accent-soft: var(--accent-soft-dark);
    --accent-border: var(--accent-border-dark);
    --accent-text: var(--accent-text-dark);
    --ok: var(--ok-dark);
    --err: var(--err-dark);
    --err-soft: var(--err-soft-dark);
    --focus-ring: var(--focus-ring-dark);
    --ruler-track: var(--ruler-track-dark);
    --ruler-fill-360: var(--ruler-fill-360-dark);
    --ruler-fill-180: var(--ruler-fill-180-dark);
    --ruler-tick-major: var(--ruler-tick-major-dark);
    --ruler-tick-minor: var(--ruler-tick-minor-dark);
    --seg-active: var(--seg-active-dark);
    --seg-shadow: var(--seg-shadow-dark);
  }

  @supports (color: light-dark(white, black)) {
    :root {
      --bg: light-dark(var(--bg-light), var(--bg-dark));
      --surface: light-dark(var(--surface-light), var(--surface-dark));
      --surface-subtle: light-dark(var(--surface-subtle-light), var(--surface-subtle-dark));
      --ink: light-dark(var(--ink-light), var(--ink-dark));
      --ink-muted: light-dark(var(--ink-muted-light), var(--ink-muted-dark));
      --ink-secondary: light-dark(var(--ink-secondary-light), var(--ink-secondary-dark));
      --line: light-dark(var(--line-light), var(--line-dark));
      --line-soft: light-dark(var(--line-soft-light), var(--line-soft-dark));
      --input-border: light-dark(var(--input-border-light), var(--input-border-dark));
      --accent: light-dark(var(--accent-light), var(--accent-dark));
      --accent-hover: light-dark(var(--accent-hover-light), var(--accent-hover-dark));
      --accent-ink: light-dark(var(--accent-ink-light), var(--accent-ink-dark));
      --accent-soft: light-dark(var(--accent-soft-light), var(--accent-soft-dark));
      --accent-border: light-dark(var(--accent-border-light), var(--accent-border-dark));
      --accent-text: light-dark(var(--accent-text-light), var(--accent-text-dark));
      --ok: light-dark(var(--ok-light), var(--ok-dark));
      --err: light-dark(var(--err-light), var(--err-dark));
      --err-soft: light-dark(var(--err-soft-light), var(--err-soft-dark));
      --focus-ring: light-dark(var(--focus-ring-light), var(--focus-ring-dark));
      --ruler-track: light-dark(var(--ruler-track-light), var(--ruler-track-dark));
      --ruler-fill-360: light-dark(var(--ruler-fill-360-light), var(--ruler-fill-360-dark));
      --ruler-fill-180: light-dark(var(--ruler-fill-180-light), var(--ruler-fill-180-dark));
      --ruler-tick-major: light-dark(var(--ruler-tick-major-light), var(--ruler-tick-major-dark));
      --ruler-tick-minor: light-dark(var(--ruler-tick-minor-light), var(--ruler-tick-minor-dark));
      --seg-active: light-dark(var(--seg-active-light), var(--seg-active-dark));
    }
  }

  @media (prefers-contrast: more) {
    :root {
      --line: var(--input-border);
      --ink-secondary: var(--ink-muted);
    }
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

  :where(button, input, [tabindex]):focus-visible {
    outline: 2px solid var(--focus-ring);
    outline-offset: 2px;
  }

  .app {
    max-width: 680px;
    margin: 0 auto;
    padding: 14px 20px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  main {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  /* Header */
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--line);
  }

  h1 {
    font-size: 15px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  .theme-switch {
    display: inline-grid;
    grid-template-columns: repeat(3, auto);
    background: var(--surface-subtle);
    border: 1px solid var(--line);
    border-radius: var(--radius-sm);
    padding: 2px;
    gap: 2px;
  }

  .theme-btn {
    min-height: 24px;
    padding: 0 8px;
    border: none;
    border-radius: 3px;
    background: transparent;
    color: var(--ink-muted);
    font-family: inherit;
    font-size: 11px;
    font-weight: 500;
    cursor: pointer;
    transition: background-color 0.12s ease, color 0.12s ease;
  }

  .theme-btn:hover {
    color: var(--ink);
  }

  .theme-btn[aria-checked="true"] {
    background: var(--seg-active);
    color: var(--ink);
    font-weight: 600;
    box-shadow: var(--seg-shadow);
  }

  /* Card */
  .card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 12px 16px;
  }

  .section-label {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--ink-muted);
    margin-bottom: 7px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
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
    gap: 6px;
  }

  .field-header {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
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
    color: var(--ink-secondary);
  }

  .field-error {
    display: none;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 500;
    color: var(--err);
  }

  .field-error.visible {
    display: flex;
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
    border: 1px solid var(--input-border);
    border-radius: var(--radius-sm);
    user-select: text;
    transition: border-color 0.12s ease, background-color 0.12s ease;
  }

  input[type="text"].num-input:focus {
    background: var(--surface);
    border-color: var(--ink);
  }

  input[type="text"][aria-invalid="true"] {
    border-color: var(--err);
    background: var(--err-soft);
  }

  .unit {
    position: absolute;
    right: 10px;
    font-size: 11px;
    font-weight: 500;
    color: var(--ink-secondary);
    pointer-events: none;
  }

  /* Preset & Nudge buttons */
  .pill-row {
    display: flex;
    gap: 5px;
  }

  .pill-btn {
    flex: 1;
    min-height: 26px;
    padding: 0 6px;
    border: 1px solid var(--input-border);
    background: var(--surface);
    color: var(--ink-muted);
    border-radius: var(--radius-sm);
    font-family: inherit;
    font-size: 11.5px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: border-color 0.12s ease, background-color 0.12s ease, color 0.12s ease;
  }

  .pill-btn:hover:not(:disabled) {
    border-color: var(--ink);
    color: var(--ink);
  }

  .pill-btn[aria-pressed="true"],
  .pill-btn.active {
    background: var(--ink);
    border-color: var(--ink);
    color: var(--surface);
    font-weight: 600;
  }

  .nudge-btn {
    min-width: 42px;
    height: 36px;
    padding: 0 9px;
    border: 1px solid var(--input-border);
    background: var(--surface);
    color: var(--ink);
    border-radius: var(--radius-sm);
    font-family: inherit;
    font-size: 12px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
    transition: border-color 0.12s ease, background-color 0.12s ease, transform 0.08s ease;
    white-space: nowrap;
  }

  .nudge-btn:hover {
    background: var(--surface-subtle);
    border-color: var(--ink);
  }

  .nudge-btn:active {
    transform: translateY(1px);
  }

  /* Range slider */
  .slider-wrap {
    margin-top: 9px;
    padding-top: 8px;
    border-top: 1px solid var(--line-soft);
  }

  .slider-labels {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    color: var(--ink-secondary);
    margin-bottom: 5px;
  }

  .slider-title {
    font-weight: 500;
    color: var(--ink-muted);
  }

  input[type="range"] {
    -webkit-appearance: none;
    appearance: none;
    width: 100%;
    height: 6px;
    border-radius: 3px;
    background: var(--ruler-track);
    cursor: pointer;
  }

  input[type="range"]::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: var(--accent);
    border: 2px solid var(--surface);
    box-shadow: 0 0 0 1px var(--ink-muted);
    cursor: grab;
    transition: transform 0.1s ease;
  }

  input[type="range"]::-webkit-slider-thumb:active {
    cursor: grabbing;
    transform: scale(1.08);
  }

  /* SVG Visual Ruler */
  .visual-card {
    padding: 11px 16px 10px;
  }

  .delta-badge {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 9px;
    border-radius: 999px;
    background: var(--surface-subtle);
    color: var(--ink-muted);
    border: 1px solid var(--line);
    text-transform: none;
    letter-spacing: 0;
  }

  .delta-badge.changed {
    background: var(--accent-soft);
    color: var(--accent-text);
    border-color: var(--accent-border);
  }

  .ruler-box {
    width: 100%;
    cursor: ew-resize;
    touch-action: pan-y;
    border-radius: var(--radius-sm);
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
    gap: 8px;
    margin-top: 5px;
    padding-top: 6px;
    border-top: 1px solid var(--line-soft);
    font-size: 11.5px;
    color: var(--ink-muted);
  }

  .legend-items {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
  }

  .legend-item {
    display: flex;
    align-items: center;
    gap: 5px;
  }

  .swatch {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    display: inline-block;
    flex-shrink: 0;
  }

  .swatch-360 {
    background: var(--accent);
    border: 1.5px solid var(--accent);
  }

  .swatch-180 {
    background: var(--ink);
  }

  .swatch-cur {
    width: 12px;
    height: 0;
    border-top: 2px dashed var(--ink-secondary);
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
    border-bottom: 1.5px solid var(--line);
    padding: 1px 2px;
    user-select: text;
    transition: border-color 0.12s ease, background-color 0.12s ease;
  }

  .readout-input:hover {
    border-bottom-color: var(--input-border);
  }

  .readout-input:focus {
    border-bottom-color: var(--accent);
  }

  .readout-input[aria-invalid="true"] {
    border-bottom-color: var(--err);
    background: var(--err-soft);
  }

  .readout-sub {
    font-size: 11.5px;
    color: var(--ink-muted);
    display: flex;
    justify-content: space-between;
    align-items: center;
    min-height: 16px;
    user-select: text;
  }

  /* Segmented ADS radiogroup */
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
    min-height: 26px;
    border: none;
    background: transparent;
    color: var(--ink-muted);
    font-family: inherit;
    font-size: 11px;
    font-weight: 500;
    padding: 3px 4px;
    border-radius: 3px;
    cursor: pointer;
    transition: background-color 0.12s ease, color 0.12s ease;
    white-space: nowrap;
  }

  .seg-btn:hover {
    color: var(--ink);
  }

  .seg-btn[aria-checked="true"] {
    background: var(--seg-active);
    color: var(--ink);
    font-weight: 600;
    box-shadow: var(--seg-shadow);
  }

  /* Config targets - 3-column horizontal grid */
  .config-card {
    padding: 12px 16px;
  }

  .config-header-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }

  .game-notice {
    font-size: 11.5px;
    font-weight: 500;
    text-transform: none;
    letter-spacing: 0;
    color: var(--ink-muted);
    display: inline-flex;
    align-items: center;
    gap: 4px;
  }

  .game-notice.warn {
    color: var(--accent-text);
    font-weight: 600;
  }

  .config-header-actions .pill-btn {
    flex: 0 0 auto;
    padding-inline: 10px;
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
    transition: border-color 0.12s ease, background-color 0.12s ease;
  }

  .target-row:hover:not(.disabled) {
    border-color: var(--input-border);
    background: var(--surface);
  }

  .target-row.disabled {
    opacity: 0.65;
    cursor: default;
  }

  .target-left {
    display: flex;
    align-items: center;
    gap: 6px;
  }

  .target-left input[type="checkbox"] {
    width: 15px;
    height: 15px;
    accent-color: var(--ink);
    cursor: pointer;
    flex-shrink: 0;
  }

  .target-state-icon {
    width: 13px;
    height: 13px;
    flex-shrink: 0;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }

  .target-state-icon.found {
    color: var(--ok);
  }

  .target-state-icon.missing {
    color: var(--ink-secondary);
  }

  .target-state-icon.warn {
    color: var(--err);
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
    user-select: text;
  }

  /* Footer actions */
  .footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding-top: 2px;
  }

  .status-area {
    display: flex;
    align-items: center;
    gap: 8px;
    flex: 1;
    min-width: 0;
    min-height: 28px;
  }

  .status-msg {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--ink-muted);
    min-width: 0;
  }

  .status-msg.ok {
    color: var(--ok);
    font-weight: 600;
  }

  .status-msg.err {
    color: var(--err);
    font-weight: 600;
  }

  .status-icon {
    width: 14px;
    height: 14px;
    flex-shrink: 0;
  }

  .undo-btn {
    min-height: 26px;
    padding: 0 10px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--input-border);
    background: var(--surface);
    color: var(--ink);
    font-family: inherit;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
    flex-shrink: 0;
    transition: border-color 0.12s ease, background-color 0.12s ease;
  }

  .undo-btn:hover {
    border-color: var(--ink);
    background: var(--surface-subtle);
  }

  .undo-btn[hidden] {
    display: none;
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
    transition: background-color 0.12s ease, border-color 0.12s ease, color 0.12s ease;
    border: 1px solid var(--input-border);
  }

  .btn-secondary {
    background: var(--surface);
    color: var(--ink);
  }

  .btn-secondary:hover:not(:disabled) {
    background: var(--surface-subtle);
    border-color: var(--ink);
  }

  .btn-secondary:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }

  .btn-primary {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-ink);
    padding: 0 18px;
  }

  .btn-primary:hover:not(:disabled) {
    background: var(--accent-hover);
    border-color: var(--accent-hover);
  }

  .btn-primary:disabled {
    opacity: 0.45;
    cursor: not-allowed;
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      transition: none !important;
      animation: none !important;
    }
  }

  @media (forced-colors: active) {
    .card, .readout-card, .target-row, .delta-badge, .seg-control, .theme-switch,
    .pill-btn, .nudge-btn, .btn, .undo-btn, input[type="text"].num-input {
      border: 1px solid ButtonBorder;
      forced-color-adjust: auto;
    }
    .seg-btn[aria-checked="true"],
    .theme-btn[aria-checked="true"],
    .pill-btn[aria-pressed="true"],
    .btn-primary {
      background: Highlight;
      color: HighlightText;
      border-color: Highlight;
    }
    :where(button, input, [tabindex]):focus-visible {
      outline: 2px solid Highlight;
      outline-offset: 2px;
    }
  }
</style>
</head>
<body>
<div class="app">

  <header class="header">
    <h1>Tarkov Sensitivity</h1>
    <div class="theme-switch" id="themeSwitch" role="radiogroup" aria-label="Color theme">
      <button type="button" class="theme-btn" role="radio" data-theme-choice="system" aria-checked="true" tabindex="0">System</button>
      <button type="button" class="theme-btn" role="radio" data-theme-choice="light" aria-checked="false" tabindex="-1">Light</button>
      <button type="button" class="theme-btn" role="radio" data-theme-choice="dark" aria-checked="false" tabindex="-1">Dark</button>
    </div>
  </header>

  <main>
    <!-- Primary Controls -->
    <section class="card" aria-label="Mouse parameters">
      <div class="inputs-grid">
        <div class="field">
          <div class="field-header">
            <label for="dpiInput" class="field-title">Mouse DPI</label>
            <span class="field-hint" id="dpiHint">Sensor</span>
          </div>
          <div class="input-row">
            <div class="input-wrap">
              <input id="dpiInput" name="dpi" type="text" class="num-input" value="800"
                     inputmode="decimal" autocomplete="off" spellcheck="false"
                     aria-describedby="dpiHint dpiError" />
              <span class="unit" aria-hidden="true">DPI</span>
            </div>
          </div>
          <div id="dpiError" class="field-error" role="alert"></div>
          <div class="pill-row" id="dpiPresets" role="group" aria-label="DPI presets">
            <button type="button" class="pill-btn" data-dpi="400" aria-pressed="false">400</button>
            <button type="button" class="pill-btn active" data-dpi="800" aria-pressed="true">800</button>
            <button type="button" class="pill-btn" data-dpi="1600" aria-pressed="false">1600</button>
            <button type="button" class="pill-btn" data-dpi="3200" aria-pressed="false">3200</button>
          </div>
        </div>

        <div class="field">
          <div class="field-header">
            <label for="cmInput" class="field-title">Turn distance</label>
            <span class="field-hint" id="cmHint">higher = slower</span>
          </div>
          <div class="input-row">
            <button type="button" class="nudge-btn" id="btnMinus" title="Decrease by 0.5 cm" aria-label="Decrease turn distance by 0.5 cm">−0.5</button>
            <div class="input-wrap">
              <input id="cmInput" name="cm360" type="text" class="num-input" value="45.72"
                     inputmode="decimal" autocomplete="off" spellcheck="false"
                     aria-describedby="cmHint cmError" />
              <span class="unit" aria-hidden="true">cm</span>
            </div>
            <button type="button" class="nudge-btn" id="btnPlus" title="Increase by 0.5 cm" aria-label="Increase turn distance by 0.5 cm">+0.5</button>
          </div>
          <div id="cmError" class="field-error" role="alert"></div>
          <div class="pill-row" role="group" aria-label="Turn distance steps">
            <button type="button" class="pill-btn" data-nudge="-2" aria-label="Decrease by 2 cm">−2 cm</button>
            <button type="button" class="pill-btn" data-nudge="-1" aria-label="Decrease by 1 cm">−1 cm</button>
            <button type="button" class="pill-btn" data-nudge="1" aria-label="Increase by 1 cm">+1 cm</button>
            <button type="button" class="pill-btn" data-nudge="2" aria-label="Increase by 2 cm">+2 cm</button>
          </div>
        </div>
      </div>

      <div class="slider-wrap">
        <div class="slider-labels">
          <span>15 cm · fast</span>
          <label for="cmSlider" class="slider-title">cm / 360°</label>
          <span>75 cm · slow</span>
        </div>
        <input id="cmSlider" type="range" min="15" max="75" step="0.1" value="45.7" />
      </div>
    </section>

    <!-- Visual Mousepad Ruler -->
    <section class="card visual-card" aria-label="Mousepad travel visualization">
      <div class="section-label">
        <span>Mousepad travel</span>
        <span id="deltaBadge" class="delta-badge num">Matches current value</span>
      </div>
      <div class="ruler-box" id="rulerBox" title="Drag horizontally to adjust cm/360° (Esc cancels drag)">
        <svg id="rulerSvg" viewBox="0 0 560 94" role="img" aria-label="Mousepad travel ruler" xmlns="http://www.w3.org/2000/svg"></svg>
      </div>
      <div class="ruler-legend">
        <div class="legend-items">
          <span class="legend-item"><span class="swatch swatch-180" aria-hidden="true"></span><span id="legend180" class="num">180°: 22.9 cm</span></span>
          <span class="legend-item"><span class="swatch swatch-360" aria-hidden="true"></span><span id="legend360" class="num">360°: 45.72 cm</span></span>
          <span class="legend-item" id="legendCurWrap"><span class="swatch swatch-cur" aria-hidden="true"></span><span id="legendCur" class="num">Current: 45.72 cm</span></span>
        </div>
        <span id="inchReadout" class="num">18.00 in/360°</span>
      </div>
    </section>

    <!-- Output Readouts -->
    <section class="output-grid" aria-label="Calculated sensitivity values">
      <div class="readout-card">
        <div class="readout-top">
          <label for="sensInput" class="field-title">Hipfire Sens</label>
          <span class="field-hint" id="sensHint">Control.ini</span>
        </div>
        <input id="sensInput" name="hipfire" type="text" class="readout-input" value="0.200"
               inputmode="decimal" autocomplete="off" spellcheck="false"
               aria-describedby="sensHint sensError" />
        <div id="sensError" class="field-error" role="alert"></div>
        <div class="readout-sub">
          <span id="hipCompare" class="num">Current: 0.200</span>
          <span id="actualCmSub" class="num">exactly 45.72 cm</span>
        </div>
      </div>

      <div class="readout-card">
        <div class="readout-top">
          <label for="adsInput" class="field-title">ADS Sens</label>
          <span class="field-hint num" id="adsHint">1× speed: 80 %</span>
        </div>
        <input id="adsInput" name="ads" type="text" class="readout-input" value="0.219"
               inputmode="decimal" autocomplete="off" spellcheck="false"
               aria-describedby="adsHint adsError" />
        <div id="adsError" class="field-error" role="alert"></div>
        <div class="seg-control" id="adsModeControl" role="radiogroup" aria-label="ADS sensitivity preset">
          <button type="button" class="seg-btn" role="radio" data-mode="recommended" aria-checked="true" tabindex="0">80% Speed</button>
          <button type="button" class="seg-btn" role="radio" data-mode="reddot" aria-checked="false" tabindex="-1">1:1 Red Dot</button>
          <button type="button" class="seg-btn" role="radio" data-mode="hipfire" aria-checked="false" tabindex="-1" title="Use the same numeric value as hipfire">Same Value</button>
        </div>
      </div>
    </section>

    <!-- Config Targets -->
    <section class="card config-card" aria-label="Configuration files">
      <div class="section-label" style="margin-bottom: 8px;">
        <span>Configuration files</span>
        <div class="config-header-actions">
          <span id="gameNotice" class="game-notice"></span>
          <button type="button" class="pill-btn" id="sptChooseBtn" disabled>Choose SPT Folder…</button>
        </div>
      </div>
      <div class="targets-list" id="targetsList"></div>
    </section>
  </main>

  <!-- Footer -->
  <footer class="footer">
    <div class="status-area">
      <div id="statusMsg" class="status-msg" role="status" aria-live="polite"></div>
      <button type="button" class="undo-btn" id="undoBtn" hidden title="Restore previous values (Ctrl+Z)">Undo</button>
    </div>
    <div class="btn-group">
      <button type="button" class="btn btn-primary" id="saveBtn" disabled title="Save to selected configs (Ctrl+S)">Save to Config</button>
      <button type="button" class="btn btn-secondary" id="resetBtn" disabled>Reset</button>
    </div>
  </footer>

</div>

<script>
  const state = {
    constant: 7315.2,
    reddotRatio: 1.3666666666666667,
    recommendedAdsFactor: 0.8,
    dpi: 800,
    cm360: 45.72,
    sens: 0.200,
    ads: 0.219,
    adsMode: "recommended",
    theme: "system",
    savedSens: 0.200,
    savedAds: 0.219,
    savedAdsMode: "recommended",
    targets: [],
    selectedIds: new Set(["eft", "arena", "spt"]),
    gameRunning: false,
    sptAmbiguous: false,
    canUndo: false,
    busy: false,
  };

  const els = {
    themeSwitch: document.getElementById("themeSwitch"),
    dpiInput: document.getElementById("dpiInput"),
    cmInput: document.getElementById("cmInput"),
    cmSlider: document.getElementById("cmSlider"),
    sensInput: document.getElementById("sensInput"),
    adsInput: document.getElementById("adsInput"),
    dpiError: document.getElementById("dpiError"),
    cmError: document.getElementById("cmError"),
    sensError: document.getElementById("sensError"),
    adsError: document.getElementById("adsError"),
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
    undoBtn: document.getElementById("undoBtn"),
    resetBtn: document.getElementById("resetBtn"),
    saveBtn: document.getElementById("saveBtn"),
    btnMinus: document.getElementById("btnMinus"),
    btnPlus: document.getElementById("btnPlus"),
  };

  const ICONS = {
    ok: '<svg class="status-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.2 8.4l3 3L12.8 4.8"/></svg>',
    err: '<svg class="status-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 5v3.5M8 11h.01"/></svg>',
    warn: '<svg class="status-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2.5L14 13H2L8 2.5z"/><path d="M8 6.5v3M8 11.2h.01"/></svg>',
    missing: '<svg class="status-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M4 8h8"/></svg>',
  };

  function getApi() {
    if (window.pywebview && window.pywebview.api) return window.pywebview.api;
    if (window.__TARKOVSENS_MOCK_API__) return window.__TARKOVSENS_MOCK_API__;
    return null;
  }

  let prefSaveTimer = null;
  function queuePrefSave(patch) {
    const api = getApi();
    if (!api || !api.save_ui_prefs) return;
    clearTimeout(prefSaveTimer);
    prefSaveTimer = setTimeout(() => {
      try {
        api.save_ui_prefs(patch);
      } catch (e) {}
    }, 180);
  }

  function applyTheme(theme, persist = false) {
    const valid = theme === "light" || theme === "dark" ? theme : "system";
    state.theme = valid;
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (valid === "system") {
      if (meta) meta.content = "light dark";
      delete document.documentElement.dataset.theme;
      try { localStorage.removeItem("tarkovsens-theme"); } catch (e) {}
    } else {
      if (meta) meta.content = valid;
      document.documentElement.dataset.theme = valid;
      try { localStorage.setItem("tarkovsens-theme", valid); } catch (e) {}
    }
    syncRadiogroup(els.themeSwitch, "themeChoice", valid);
    if (persist) {
      const api = getApi();
      if (api && api.save_ui_prefs) {
        api.save_ui_prefs({ theme: valid });
      }
    }
  }

  function syncRadiogroup(container, dataKey, activeValue) {
    const radios = Array.from(container.querySelectorAll('[role="radio"]'));
    let hasMatch = false;
    radios.forEach((btn) => {
      const match = btn.dataset[dataKey] === activeValue;
      if (match) hasMatch = true;
      btn.setAttribute("aria-checked", match ? "true" : "false");
      btn.tabIndex = match ? 0 : -1;
    });
    if (!hasMatch && radios.length > 0) {
      radios[0].tabIndex = 0;
    }
  }

  function bindRadiogroupKeys(container, onSelect) {
    container.addEventListener("keydown", (e) => {
      const radios = Array.from(container.querySelectorAll('[role="radio"]'));
      const idx = radios.indexOf(document.activeElement);
      if (idx === -1) return;
      let next = null;
      if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        next = (idx + 1) % radios.length;
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        next = (idx - 1 + radios.length) % radios.length;
      } else if (e.key === "Home") {
        next = 0;
      } else if (e.key === "End") {
        next = radios.length - 1;
      }
      if (next !== null) {
        e.preventDefault();
        radios[next].focus();
        onSelect(radios[next]);
      }
    });
  }

  function parseNum(str) {
    if (typeof str === "number") return str;
    const cleaned = String(str).trim().replace(/\s+/g, "").replace(",", ".");
    if (!/^[+-]?(\d+(\.\d*)?|\.\d+)$/.test(cleaned)) return NaN;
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

  function setFieldError(inputEl, errorEl, message) {
    if (message) {
      inputEl.setAttribute("aria-invalid", "true");
      errorEl.innerHTML = `${ICONS.err}<span></span>`;
      errorEl.querySelector("span").textContent = message;
      errorEl.classList.add("visible");
    } else {
      inputEl.removeAttribute("aria-invalid");
      errorEl.innerHTML = "";
      errorEl.classList.remove("visible");
    }
  }

  function setStatus(text, kind = "") {
    if (!text) {
      els.statusMsg.innerHTML = "";
      els.statusMsg.className = "status-msg";
      return;
    }
    const icon = kind === "ok" ? ICONS.ok : (kind === "err" ? ICONS.err : "");
    els.statusMsg.className = "status-msg" + (kind ? " " + kind : "");
    els.statusMsg.innerHTML = `${icon}<span></span>`;
    els.statusMsg.querySelector("span").textContent = text;
  }

  function hasUnsavedChanges() {
    const roundedSens = Math.max(0.001, Math.round(state.sens * 1000) / 1000);
    const roundedAds = Math.max(0.001, Math.round(state.ads * 1000) / 1000);
    return (
      Math.abs(roundedSens - state.savedSens) >= 0.0005 ||
      Math.abs(roundedAds - state.savedAds) >= 0.0005
    );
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
      const stroke = isMajor ? "var(--ruler-tick-major)" : "var(--ruler-tick-minor)";
      ticks += `<line x1="${x.toFixed(1)}" y1="${y1}" x2="${x.toFixed(1)}" y2="${y2}" stroke="${stroke}" stroke-width="1" />`;
      if (isMajor) {
        ticks += `<text x="${x.toFixed(1)}" y="82" text-anchor="middle" font-size="10" fill="var(--ink-secondary)" font-variant-numeric="tabular-nums">${cm}</text>`;
      }
    }

    let savedMarkup = "";
    const diffCm = savedCm360 !== null ? actualCm360 - savedCm360 : 0;
    const showSaved = xSaved !== null && Math.abs(diffCm) >= 0.05;
    if (showSaved) {
      const lblAnchor = xSaved > W - 64 ? "end" : "start";
      const lblDx = lblAnchor === "end" ? -5 : 5;
      savedMarkup = `
        <line x1="${xSaved.toFixed(1)}" y1="18" x2="${xSaved.toFixed(1)}" y2="56"
              stroke="var(--ink-secondary)" stroke-width="1.5" stroke-dasharray="3 2.5" />
        <polygon points="${xSaved.toFixed(1)},33 ${(xSaved + 3.5).toFixed(1)},37 ${xSaved.toFixed(1)},41 ${(xSaved - 3.5).toFixed(1)},37"
                 fill="var(--surface)" stroke="var(--ink-secondary)" stroke-width="1.3" />
        <text x="${(xSaved + lblDx).toFixed(1)}" y="14" text-anchor="${lblAnchor}"
              font-size="10" font-weight="500" fill="var(--ink-secondary)">Current</text>
      `;
    }

    const x360Clamped = Math.min(W - 38, Math.max(38, x360));
    const x180Clamped = Math.min(x360Clamped - 48, Math.max(32, x180));

    els.rulerSvg.setAttribute(
      "aria-label",
      `Mousepad travel: 180 degrees is ${actualCm180.toFixed(1)} cm, 360 degrees is ${actualCm360.toFixed(2)} cm`
    );

    els.rulerSvg.innerHTML = `
      <rect x="${padL}" y="38" width="${trackW}" height="12" rx="3" fill="var(--ruler-track)" />
      <rect x="${x0}" y="38" width="${Math.max(0, x360 - x0).toFixed(1)}" height="12" rx="3" fill="var(--ruler-fill-360)" />
      <rect x="${x0}" y="38" width="${Math.max(0, x180 - x0).toFixed(1)}" height="12" rx="3" fill="var(--ruler-fill-180)" />

      <line x1="${padL}" y1="56" x2="${W - padR}" y2="56" stroke="var(--ruler-tick-major)" stroke-width="1" />
      ${ticks}
      <text x="${W - padR}" y="93" text-anchor="end" font-size="10" fill="var(--ink-secondary)">cm</text>

      ${savedMarkup}

      <line x1="${x180.toFixed(1)}" y1="28" x2="${x180.toFixed(1)}" y2="54" stroke="var(--ink)" stroke-width="1.6" />
      <circle cx="${x180.toFixed(1)}" cy="44" r="3.6" fill="var(--ink)" />
      <text x="${x180Clamped.toFixed(1)}" y="24" text-anchor="middle" font-size="10.5" font-weight="600" fill="var(--ink)">180°</text>

      <line x1="${x360.toFixed(1)}" y1="26" x2="${x360.toFixed(1)}" y2="56" stroke="var(--accent)" stroke-width="2" />
      <circle cx="${x360.toFixed(1)}" cy="44" r="5.6" fill="var(--accent)" stroke="var(--surface)" stroke-width="2" />
      <text x="${x360Clamped.toFixed(1)}" y="22" text-anchor="middle" font-size="11" font-weight="700" fill="var(--accent)">360°</text>
    `;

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
      const cbId = `target-${t.id}`;
      row.htmlFor = cbId;
      row.className = "target-row" + (t.exists ? "" : " disabled");

      const checked = t.exists && state.selectedIds.has(t.id);
      const hasReadErr = t.exists && typeof t.sens !== "number";
      const valText = t.exists
        ? (typeof t.sens === "number"
            ? `${t.sens.toFixed(3)} / ${(t.adsSens ?? 0).toFixed(3)}`
            : "Read error")
        : (t.id === "spt" && state.sptAmbiguous ? "Multiple found" : "Not found");

      if (t.id === "spt" && t.path) row.title = t.path;

      const stateIconClass = hasReadErr
        ? "warn"
        : (t.exists ? "found" : (t.id === "spt" && state.sptAmbiguous ? "warn" : "missing"));
      const stateIconSvg = hasReadErr
        ? ICONS.warn
        : (t.exists ? ICONS.ok : (t.id === "spt" && state.sptAmbiguous ? ICONS.warn : ICONS.missing));

      row.innerHTML = `
        <span class="target-left">
          <input id="${cbId}" type="checkbox" data-id="${t.id}" ${checked ? "checked" : ""} ${t.exists ? "" : "disabled"} />
          <span class="target-state-icon ${stateIconClass}" aria-hidden="true">${stateIconSvg}</span>
          <span class="target-name">${t.short === "EFT" ? "EFT" : t.name}</span>
        </span>
        <span class="target-vals">${valText}</span>
      `;

      const cb = row.querySelector("input");
      cb.addEventListener("change", () => {
        if (cb.checked) state.selectedIds.add(t.id);
        else state.selectedIds.delete(t.id);
        queuePrefSave({ selected_ids: Array.from(state.selectedIds) });
        updateActionButtons();
      });

      els.targetsList.appendChild(row);
    }

    if (state.gameRunning) {
      els.gameNotice.className = "game-notice warn";
      els.gameNotice.innerHTML = `${ICONS.warn}<span>Tarkov is running — restart after saving</span>`;
    } else {
      els.gameNotice.className = "game-notice";
      els.gameNotice.textContent = `${foundCount} of ${state.targets.length} found`;
    }

    updateActionButtons();
  }

  function updateActionButtons() {
    const anySelected = state.targets.some(
      (t) => t.exists && state.selectedIds.has(t.id)
    );
    const hasFieldErr = Boolean(
      document.querySelector('input[aria-invalid="true"]')
    );
    els.saveBtn.disabled = state.busy || !anySelected || hasFieldErr;
    els.sptChooseBtn.disabled = state.busy;
    els.resetBtn.disabled = state.busy || !hasUnsavedChanges();
    els.undoBtn.hidden = !state.canUndo || state.busy;
  }

  function syncUI(skipField = null) {
    const roundedSens = Math.max(0.001, Math.round(state.sens * 1000) / 1000);
    const roundedAds = Math.max(0.001, Math.round(state.ads * 1000) / 1000);
    const exactCmForRounded = calcCm(state.dpi, roundedSens);

    if (skipField !== "dpi") {
      els.dpiInput.value = Number.isInteger(state.dpi) ? String(state.dpi) : state.dpi.toFixed(0);
      setFieldError(els.dpiInput, els.dpiError, "");
    }
    if (skipField !== "cm") {
      els.cmInput.value = state.cm360.toFixed(2);
      setFieldError(els.cmInput, els.cmError, "");
    }
    if (skipField !== "slider") {
      const clamped = Math.min(75, Math.max(15, state.cm360));
      els.cmSlider.value = clamped.toFixed(1);
    }
    if (skipField !== "sens") {
      els.sensInput.value = roundedSens.toFixed(3);
      setFieldError(els.sensInput, els.sensError, "");
    }
    if (skipField !== "ads") {
      els.adsInput.value = roundedAds.toFixed(3);
      setFieldError(els.adsInput, els.adsError, "");
    }

    els.dpiPresets.querySelectorAll(".pill-btn").forEach((btn) => {
      const active = Number(btn.dataset.dpi) === Math.round(state.dpi);
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    syncRadiogroup(els.adsModeControl, "mode", state.adsMode);
    const reddotEqualSens = roundedSens * state.reddotRatio;
    const adsSpeedPct = reddotEqualSens > 0 ? (roundedAds / reddotEqualSens) * 100 : 0;
    els.adsHint.textContent = `1× speed: ${Math.round(adsSpeedPct)} %`;

    if (typeof state.savedSens === "number" && state.savedSens > 0) {
      if (Math.abs(roundedSens - state.savedSens) >= 0.0005) {
        els.hipCompare.textContent = `${state.savedSens.toFixed(3)} → ${roundedSens.toFixed(3)}`;
      } else {
        els.hipCompare.textContent = `Current: ${state.savedSens.toFixed(3)}`;
      }
    }
    els.actualCmSub.textContent = `exactly ${exactCmForRounded.toFixed(2)} cm`;

    renderRuler();
    updateActionButtons();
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
    if (!Number.isFinite(newDpi) || newDpi < 50 || newDpi > 50000) return;
    state.dpi = newDpi;
    state.sens = calcSens(state.dpi, state.cm360);
    if (state.adsMode !== "manual") {
      state.ads = computeAds(state.sens, state.adsMode);
    }
    queuePrefSave({ dpi: state.dpi });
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

  const fieldValidators = [];

  // Inline edit behavior: pre-select on focus, validate on blur, clear on input, Escape restores pre-edit value
  function wireNumericInput(inputEl, errorEl, { min, max, errorText, onValid }) {
    let preEditSnapshot = null;
    let suppressNextMouseUp = false;

    function checkOnly() {
      const v = parseNum(inputEl.value);
      if (Number.isFinite(v) && v >= min && v <= max) {
        setFieldError(inputEl, errorEl, "");
        return { ok: true, value: v };
      }
      setFieldError(inputEl, errorEl, errorText);
      return { ok: false, value: NaN };
    }
    fieldValidators.push({ inputEl, checkOnly });

    inputEl.addEventListener("mousedown", () => {
      if (document.activeElement !== inputEl) {
        suppressNextMouseUp = true;
      }
    });
    inputEl.addEventListener("mouseup", (e) => {
      if (suppressNextMouseUp) {
        e.preventDefault();
        suppressNextMouseUp = false;
      }
    });

    inputEl.addEventListener("focus", () => {
      preEditSnapshot = {
        dpi: state.dpi,
        cm360: state.cm360,
        sens: state.sens,
        ads: state.ads,
        adsMode: state.adsMode,
        rawValue: inputEl.value,
      };
      inputEl.select();
    });

    inputEl.addEventListener("input", () => {
      const v = parseNum(inputEl.value);
      if (Number.isFinite(v) && v >= min && v <= max) {
        setFieldError(inputEl, errorEl, "");
        onValid(v);
      } else {
        updateActionButtons();
      }
    });

    inputEl.addEventListener("blur", () => {
      const res = checkOnly();
      if (res.ok) {
        if (!preEditSnapshot || inputEl.value !== preEditSnapshot.rawValue) {
          onValid(res.value);
        }
        syncUI();
      } else {
        updateActionButtons();
      }
      preEditSnapshot = null;
    });

    inputEl.addEventListener("keydown", (e) => {
      if (e.isComposing) return;
      if (e.key === "Escape" && preEditSnapshot) {
        e.preventDefault();
        state.dpi = preEditSnapshot.dpi;
        state.cm360 = preEditSnapshot.cm360;
        state.sens = preEditSnapshot.sens;
        state.ads = preEditSnapshot.ads;
        state.adsMode = preEditSnapshot.adsMode;
        preEditSnapshot = null;
        setFieldError(inputEl, errorEl, "");
        syncUI();
        inputEl.blur();
      } else if (e.key === "Enter") {
        e.preventDefault();
        inputEl.blur();
      }
    });
  }

  function validateAllInputs() {
    let firstBad = null;
    for (const item of fieldValidators) {
      if (!item.checkOnly().ok && !firstBad) {
        firstBad = item.inputEl;
      }
    }
    if (firstBad) {
      updateActionButtons();
      firstBad.focus();
      return false;
    }
    return true;
  }

  wireNumericInput(els.dpiInput, els.dpiError, {
    min: 50,
    max: 50000,
    errorText: "Enter a DPI between 50 and 50000.",
    onValid: (v) => updateFromDpi(v, "dpi"),
  });

  wireNumericInput(els.cmInput, els.cmError, {
    min: 2,
    max: 500,
    errorText: "Enter a distance between 2 and 500 cm.",
    onValid: (v) => updateFromCm(v, "cm"),
  });

  wireNumericInput(els.sensInput, els.sensError, {
    min: 0.001,
    max: 5,
    errorText: "Enter a value between 0.001 and 5.000.",
    onValid: (v) => updateFromSens(v, "sens"),
  });

  wireNumericInput(els.adsInput, els.adsError, {
    min: 0.001,
    max: 5,
    errorText: "Enter a value between 0.001 and 5.000.",
    onValid: (v) => {
      state.ads = v;
      state.adsMode = "manual";
      queuePrefSave({ ads_mode: "manual" });
      syncUI("ads");
    },
  });

  // Theme switch
  els.themeSwitch.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-theme-choice]");
    if (!btn) return;
    applyTheme(btn.dataset.themeChoice, true);
  });
  bindRadiogroupKeys(els.themeSwitch, (btn) => {
    applyTheme(btn.dataset.themeChoice, true);
  });

  // DPI presets
  els.dpiPresets.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-dpi]");
    if (!btn) return;
    updateFromDpi(Number(btn.dataset.dpi));
  });

  // Slider & nudges
  els.cmSlider.addEventListener("input", () => {
    updateFromCm(parseFloat(els.cmSlider.value), "slider");
  });

  els.btnMinus.addEventListener("click", () => updateFromCm(Math.max(5, state.cm360 - 0.5)));
  els.btnPlus.addEventListener("click", () => updateFromCm(Math.min(500, state.cm360 + 0.5)));

  document.querySelectorAll("[data-nudge]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const delta = parseFloat(btn.dataset.nudge);
      updateFromCm(Math.min(500, Math.max(5, state.cm360 + delta)));
    });
  });

  // ADS mode radiogroup
  function selectAdsMode(mode) {
    state.adsMode = mode;
    state.ads = computeAds(state.sens, state.adsMode);
    queuePrefSave({ ads_mode: state.adsMode });
    syncUI();
  }
  els.adsModeControl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-mode]");
    if (!btn) return;
    selectAdsMode(btn.dataset.mode);
  });
  bindRadiogroupKeys(els.adsModeControl, (btn) => {
    selectAdsMode(btn.dataset.mode);
  });

  // Direct drag on SVG ruler with Escape cancel
  let draggingRuler = false;
  let preDragCm = null;
  let activePointerId = null;

  function handleRulerPointer(clientX) {
    const rect = els.rulerSvg.getBoundingClientRect();
    const padL = (14 / 560) * rect.width;
    const padR = (14 / 560) * rect.width;
    const frac = Math.max(
      0.05,
      Math.min(1, (clientX - rect.left - padL) / (rect.width - padL - padR))
    );
    const cm = Math.round(frac * getScaleMax() * 10) / 10;
    updateFromCm(Math.max(5, cm));
  }

  els.rulerBox.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    draggingRuler = true;
    preDragCm = state.cm360;
    activePointerId = e.pointerId;
    if (els.rulerBox.setPointerCapture) {
      try { els.rulerBox.setPointerCapture(e.pointerId); } catch (err) {}
    }
    handleRulerPointer(e.clientX);
  });
  els.rulerBox.addEventListener("pointermove", (e) => {
    if (draggingRuler) handleRulerPointer(e.clientX);
  });
  els.rulerBox.addEventListener("pointerup", () => {
    draggingRuler = false;
    preDragCm = null;
    activePointerId = null;
  });
  els.rulerBox.addEventListener("pointercancel", () => {
    if (draggingRuler && preDragCm !== null) {
      updateFromCm(preDragCm);
    }
    draggingRuler = false;
    preDragCm = null;
    activePointerId = null;
  });

  // Global keyboard shortcuts (Escape cancels ruler drag, Ctrl+S saves, Ctrl+Z undoes last save outside text inputs)
  window.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Escape" && draggingRuler && preDragCm !== null) {
      e.preventDefault();
      const restore = preDragCm;
      draggingRuler = false;
      preDragCm = null;
      if (activePointerId !== null && els.rulerBox.releasePointerCapture) {
        try { els.rulerBox.releasePointerCapture(activePointerId); } catch (err) {}
      }
      activePointerId = null;
      updateFromCm(restore);
      return;
    }
    const inTextInput =
      document.activeElement &&
      document.activeElement.tagName === "INPUT" &&
      document.activeElement.type === "text";

    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if (!els.saveBtn.disabled) {
        els.saveBtn.click();
      }
      return;
    }
    if (
      !inTextInput &&
      (e.ctrlKey || e.metaKey) &&
      !e.shiftKey &&
      e.key.toLowerCase() === "z" &&
      state.canUndo &&
      !state.busy
    ) {
      e.preventDefault();
      els.undoBtn.click();
    }
  });

  // Reset unsaved edits
  els.resetBtn.addEventListener("click", () => {
    if (typeof state.savedSens === "number" && state.savedSens > 0) {
      state.sens = state.savedSens;
      state.ads = state.savedAds;
      state.adsMode = state.savedAdsMode;
      state.cm360 = calcCm(state.dpi, state.sens);
      syncUI();
      setStatus("Restored current config values.");
    }
  });

  // SPT folder picker
  els.sptChooseBtn.addEventListener("click", async () => {
    const api = getApi();
    if (state.busy || !api) return;
    state.busy = true;
    updateActionButtons();
    try {
      const result = await api.choose_spt_folder();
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
      updateActionButtons();
    }
  });

  // Save to selected configs
  els.saveBtn.addEventListener("click", async () => {
    const api = getApi();
    if (state.busy || !api) return;
    if (!validateAllInputs()) return;

    const roundedSens = Math.round(state.sens * 1000) / 1000;
    const roundedAds = Math.round(state.ads * 1000) / 1000;
    const ids = Array.from(state.selectedIds);

    state.busy = true;
    updateActionButtons();
    setStatus("Saving…");
    try {
      const res = await api.save_settings(
        roundedSens,
        roundedAds,
        ids,
        state.dpi,
        state.adsMode
      );
      if (res.targets) state.targets = res.targets;
      state.gameRunning = !!res.gameRunning;
      state.canUndo = !!res.canUndo;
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
      updateActionButtons();
    }
  });

  // Undo last save
  els.undoBtn.addEventListener("click", async () => {
    const api = getApi();
    if (state.busy || !api || !api.undo_last_save) return;
    state.busy = true;
    updateActionButtons();
    setStatus("Restoring previous values…");
    try {
      const res = await api.undo_last_save();
      if (res.targets) state.targets = res.targets;
      state.gameRunning = !!res.gameRunning;
      state.canUndo = !!res.canUndo;
      if (res.ok) {
        if (typeof res.restoredSens === "number" && res.restoredSens > 0) {
          state.savedSens = res.restoredSens;
          state.savedAds = res.restoredAds;
          state.sens = res.restoredSens;
          state.ads = res.restoredAds;
          state.cm360 = calcCm(state.dpi, state.sens);
        }
        setStatus(res.message, "ok");
      } else {
        setStatus(res.message || "Undo failed.", "err");
      }
      renderTargets();
      syncUI();
    } catch (err) {
      setStatus("Undo error: " + err, "err");
    } finally {
      state.busy = false;
      updateActionButtons();
    }
  });

  async function init() {
    const api = getApi();
    if (!api) return;
    try {
      const data = await api.get_initial_state();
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
      state.sptAmbiguous = !!data.sptAmbiguous;
      state.canUndo = !!data.canUndo;
      if (Array.isArray(data.selectedIds)) {
        state.selectedIds = new Set(data.selectedIds);
      } else {
        state.selectedIds = new Set(data.targets.filter((t) => t.exists).map((t) => t.id));
      }
      applyTheme(data.theme || "system", false);
      renderTargets();
      syncUI();
      requestAnimationFrame(() => {
        const appEl = document.querySelector(".app");
        if (appEl && api.fit_window) {
          api.fit_window(appEl.scrollHeight, window.innerHeight);
        }
      });
    } catch (err) {
      setStatus("Could not load settings: " + err, "err");
    }
  }

  if (getApi()) {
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
    if webview is None:
        raise RuntimeError("pywebview is required to launch the desktop GUI.")

    prefs = load_prefs()
    theme = prefs.get("theme", "system")
    geom = clamp_window_geometry(prefs.get("window"), getattr(webview, "screens", None))

    api = TarkovSensAPI()
    window_kwargs = {
        "title": "Tarkov Sensitivity",
        "html": HTML_UI,
        "js_api": api,
        "width": geom["width"],
        "height": geom["height"],
        "min_size": (MIN_WIDTH, MIN_HEIGHT),
        "background_color": resolve_initial_background(theme),
    }
    if geom["x"] is not None and geom["y"] is not None:
        window_kwargs["x"] = geom["x"]
        window_kwargs["y"] = geom["y"]

    window = webview.create_window(**window_kwargs)
    api.attach_window(window)

    def on_closing():
        api.capture_window_geometry()

    try:
        window.events.closing += on_closing
    except Exception:
        pass

    webview.start(gui="edgechromium", icon=get_icon_path())


if __name__ == "__main__":
    main()
