import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

APP_VERSION = "0.3.0"

TARKOV_YAW = 0.125
CM_PER_INCH = 2.54
TARKOV_SENS_CONSTANT = (360.0 * CM_PER_INCH) / TARKOV_YAW  # 7315.2
REDDOT_RATIO = 1.3666666666666667
RECOMMENDED_ADS_FACTOR = 0.8

VALID_ADS_MODES = ("recommended", "reddot", "hipfire", "manual")
VALID_THEMES = ("system", "light", "dark")

DEFAULT_PREFS = {
    "dpi": 800,
    "ads_mode": "recommended",
    "theme": "system",
}


def get_prefs_path():
    base_dir = os.getenv("APPDATA") or os.path.expanduser("~")
    return os.path.join(base_dir, "tarkovsens", "gui_prefs.json")


PREFS_PATH = get_prefs_path()


def read_json_file(path):
    """Read a JSON object from disk, tolerating a UTF-8 BOM."""
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def write_json_atomic(path, data, indent=4):
    """Write JSON atomically via a temporary file in the same directory."""
    target = Path(path)
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            json.dump(data, tmp, indent=indent)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, str(target))
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def load_prefs(prefs_path=None):
    path = prefs_path or PREFS_PATH
    prefs = dict(DEFAULT_PREFS)
    try:
        stored = read_json_file(path)
        prefs.update(stored)
    except (OSError, ValueError):
        pass
    if prefs.get("ads_mode") not in VALID_ADS_MODES:
        prefs["ads_mode"] = DEFAULT_PREFS["ads_mode"]
    if prefs.get("theme") not in VALID_THEMES:
        prefs["theme"] = DEFAULT_PREFS["theme"]
    return prefs


def save_prefs(prefs, prefs_path=None):
    path = prefs_path or PREFS_PATH
    try:
        write_json_atomic(path, prefs, indent=2)
    except OSError:
        return False
    return True


def default_config_targets(appdata=None, spt_path=None):
    base = os.getenv("APPDATA", "") if appdata is None else (appdata or "")
    eft_path = (
        os.path.join(
            base,
            "Battlestate Games",
            "Escape from Tarkov",
            "Settings",
            "Control.ini",
        )
        if base
        else None
    )
    arena_path = (
        os.path.join(
            base,
            "Battlestate Games",
            "Escape from Tarkov Arena",
            "Settings",
            "Control.ini",
        )
        if base
        else None
    )
    return [
        {
            "id": "eft",
            "name": "Escape from Tarkov",
            "short": "EFT",
            "path": eft_path,
        },
        {
            "id": "arena",
            "name": "EFT Arena",
            "short": "Arena",
            "path": arena_path,
        },
        {
            "id": "spt",
            "name": "SPTarkov",
            "short": "SPT",
            "path": spt_path,
        },
    ]


def spt_configs_in_folder(folder):
    """Find Control.ini in older and newer SPT directory layouts."""
    folder = Path(folder)
    settings_dir = Path("user") / "sptsettings"
    locations = [folder / settings_dir, folder / "SPT" / settings_dir]
    if folder.name.lower() == "sptsettings" and folder.parent.name.lower() == "user":
        locations.append(folder)

    paths = set()
    for location in locations:
        config = location / "Control.ini"
        try:
            if config.is_file():
                paths.add(str(config.resolve()))
        except OSError:
            continue
    return paths


def discover_spt_configs():
    """Read executable paths from running SPT processes and Windows shortcuts."""
    if sys.platform != "win32":
        return set()

    script = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$processNames = 'SPT.Launcher', 'SPT.Server', 'Aki.Launcher', 'Aki.Server'
Get-Process -Name $processNames -ErrorAction SilentlyContinue |
    ForEach-Object { $_.Path }

$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$commonDesktop = [Environment]::GetFolderPath('CommonDesktopDirectory')
$startMenu = [Environment]::GetFolderPath('StartMenu')
$commonStartMenu = [Environment]::GetFolderPath('CommonStartMenu')
$pinned = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'
$links = @(
    Get-ChildItem -LiteralPath $desktop, $commonDesktop, $pinned -Filter '*.lnk' -File -ErrorAction SilentlyContinue
    Get-ChildItem -LiteralPath $startMenu, $commonStartMenu -Filter '*.lnk' -File -Recurse -ErrorAction SilentlyContinue
)
foreach ($link in $links) {
    try {
        $target = $shell.CreateShortcut($link.FullName).TargetPath
        if ($target -match '(?:^|[\\/])(?:SPT|Aki)\.(?:Launcher|Server)\.exe$') { $target }
    } catch {}
}
"""
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()

    configs = set()
    for line in result.stdout.splitlines():
        executable = Path(line.strip())
        try:
            if executable.is_absolute() and executable.is_file():
                configs.update(spt_configs_in_folder(executable.parent))
        except OSError:
            continue
    return configs


def find_spt_configs(prefs):
    saved_path = prefs.get("spt_config_path")
    if isinstance(saved_path, str) and os.path.isfile(saved_path):
        return {saved_path}
    return discover_spt_configs()


def prompt_float(prompt, default=None):
    """
    Prompt until the user provides a valid float.
    Accepts comma decimal separators and optional defaults.
    """
    while True:
        raw = input(prompt).strip()
        if default is not None and raw == "":
            return float(default)

        normalized = raw.replace(",", ".")
        try:
            return float(normalized)
        except ValueError:
            print(f"Invalid number: {raw!r}. Please enter a numeric value.")


def calculate_sensitivity(dpi, cm_per_360):
    """Calculate sensitivity given DPI and cm/360°."""
    if dpi <= 0 or cm_per_360 <= 0:
        raise ValueError("DPI and cm/360° must be greater than zero.")
    return TARKOV_SENS_CONSTANT / (dpi * cm_per_360)


def calculate_cm_per_360(sensitivity, dpi):
    """Calculate cm/360° given sensitivity and DPI."""
    if sensitivity <= 0 or dpi <= 0:
        raise ValueError("Sensitivity and DPI must be greater than zero.")
    return TARKOV_SENS_CONSTANT / (dpi * sensitivity)


def calculate_ads_sensitivity(sensitivity, mode="recommended"):
    """Calculate ADS sensitivity for a named preset mode."""
    if sensitivity <= 0:
        raise ValueError("Sensitivity must be greater than zero.")
    if mode == "recommended":
        return sensitivity * REDDOT_RATIO * RECOMMENDED_ADS_FACTOR
    if mode == "reddot":
        return sensitivity * REDDOT_RATIO
    if mode == "hipfire":
        return sensitivity
    raise ValueError(f"Unsupported ADS mode: {mode!r}")


def detect_ads_mode(sensitivity, ads_sensitivity, fallback="recommended"):
    """Infer the ADS preset from saved hip-fire and ADS sensitivity values."""
    if not (
        isinstance(sensitivity, (int, float))
        and isinstance(ads_sensitivity, (int, float))
        and sensitivity > 0
        and ads_sensitivity > 0
    ):
        return fallback

    rec = round(calculate_ads_sensitivity(sensitivity, "recommended"), 3)
    red = round(calculate_ads_sensitivity(sensitivity, "reddot"), 3)
    if abs(ads_sensitivity - sensitivity) <= 0.0005:
        return "hipfire"
    if abs(ads_sensitivity - rec) <= 0.002:
        return "recommended"
    if abs(ads_sensitivity - red) <= 0.002:
        return "reddot"
    return "manual"


def format_current_sensitivity(label, sens, ads_sens, dpi):
    if isinstance(sens, (int, float)) and sens > 0 and dpi > 0:
        cm360 = calculate_cm_per_360(sens, dpi)
        return f"{label}: Sensitivity: {sens} ({cm360:.2f} cm/360°), ADS Sensitivity: {ads_sens}"
    return f"{label}: Sensitivity: {sens}, ADS Sensitivity: {ads_sens}"


def calculate_new_cm360(current_cm360, current_fov, new_fov):
    """Calculate the new cm/360° based on changes in vertical FOV."""
    current_tangent = math.tan(math.radians(current_fov / 2))
    new_tangent = math.tan(math.radians(new_fov / 2))
    return current_cm360 * (new_tangent / current_tangent)


def calculate_new_sensitivity(current_sens, current_fov, new_fov):
    """Calculate the new sensitivity required to maintain the same cm/360° when changing FOV."""
    current_tangent = math.tan(math.radians(current_fov / 2))
    new_tangent = math.tan(math.radians(new_fov / 2))
    return current_sens * (new_tangent / current_tangent)


def read_config_target(target):
    path = target["path"]
    exists = bool(path) and os.path.isfile(path)
    sens = None
    ads_sens = None
    optic_sens = None
    error = None

    if exists:
        try:
            data = read_json_file(path)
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


def write_config_sensitivity(config_path, mouse_sensitivity, mouse_aiming_sensitivity):
    """Atomically update MouseSensitivity and MouseAimingSensitivity, returning previous values."""
    data = read_json_file(config_path)
    previous = {
        "previousSens": data.get("MouseSensitivity"),
        "previousAds": data.get("MouseAimingSensitivity"),
    }
    data["MouseSensitivity"] = mouse_sensitivity
    data["MouseAimingSensitivity"] = mouse_aiming_sensitivity
    write_json_atomic(config_path, data, indent=4)
    return previous


def get_current_sensitivity(config_path):
    """Retrieve the current sensitivity settings from the given config file."""
    if config_path and os.path.isfile(config_path):
        try:
            data = read_json_file(config_path)
            return data.get("MouseSensitivity", "N/A"), data.get(
                "MouseAimingSensitivity", "N/A"
            )
        except Exception as e:
            print(f"Error reading sensitivity settings from {config_path}: {e}")
    return "N/A", "N/A"


def update_sensitivity_in_file(config_path, mouse_sensitivity, mouse_aiming_sensitivity):
    """Update the Escape from Tarkov control settings with new sensitivity values."""
    if config_path and os.path.isfile(config_path):
        try:
            write_config_sensitivity(
                config_path, mouse_sensitivity, mouse_aiming_sensitivity
            )
            print(f"Successfully updated sensitivity settings in {config_path}.")
            return True
        except Exception as e:
            print(f"Error updating sensitivity settings in {config_path}: {e}")
            return False
    print(f"Configuration file not found: {config_path}")
    return False


if __name__ == "__main__":
    dpi = prompt_float("Enter DPI: ")
    cm_per_360 = prompt_float("Enter cm/360°: ")
    sensitivity = calculate_sensitivity(dpi, cm_per_360)

    print("\nCalculated Values:")
    print(f"{'Sensitivity:':<37}{sensitivity:.3f}")
    print(
        f"{'Recommended ADS Sensitivity:':<37}"
        f"{calculate_ads_sensitivity(sensitivity, 'recommended'):.3f}"
    )
    print(
        f"{'ADS Sensitivity (Reddots identical):':<37}"
        f"{calculate_ads_sensitivity(sensitivity, 'reddot'):.3f}"
    )

    spt_configs = find_spt_configs(load_prefs())
    spt_config_path = next(iter(spt_configs)) if len(spt_configs) == 1 else None
    targets = {
        t["id"]: t["path"]
        for t in default_config_targets(spt_path=spt_config_path)
    }

    current_sens_eft, current_ads_sens_eft = get_current_sensitivity(targets["eft"])
    current_sens_arena, current_ads_sens_arena = get_current_sensitivity(
        targets["arena"]
    )
    current_sens_spt, current_ads_sens_spt = get_current_sensitivity(targets["spt"])

    print("\nCurrent Sensitivity Settings:")
    print(
        format_current_sensitivity(
            "Escape from Tarkov", current_sens_eft, current_ads_sens_eft, dpi
        )
    )
    print(
        format_current_sensitivity(
            "Escape from Tarkov Arena", current_sens_arena, current_ads_sens_arena, dpi
        )
    )
    print(
        format_current_sensitivity(
            "SPTarkov", current_sens_spt, current_ads_sens_spt, dpi
        )
    )

    user_input = input(
        "\nDo you want to update the sensitivity values in Control.ini? (y/n): "
    )
    if user_input.lower() == "y":
        suggested_sens = round(sensitivity, 3)
        suggested_ads_sens = round(
            calculate_ads_sensitivity(sensitivity, "recommended"), 3
        )

        mouse_sens = prompt_float(
            f"Enter Mouse Sensitivity [{suggested_sens}]: ", default=suggested_sens
        )
        mouse_aiming_sens = prompt_float(
            f"Enter Mouse Aiming Sensitivity [{suggested_ads_sens}]: ",
            default=suggested_ads_sens,
        )

        if targets["eft"]:
            update_sensitivity_in_file(targets["eft"], mouse_sens, mouse_aiming_sens)
        if targets["arena"]:
            update_sensitivity_in_file(targets["arena"], mouse_sens, mouse_aiming_sens)
        if targets["spt"]:
            update_sensitivity_in_file(targets["spt"], mouse_sens, mouse_aiming_sens)

    input("\nPress any key to exit...")
