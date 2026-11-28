import math
import json
import os
from pathlib import Path
import subprocess
import sys


PREFS_PATH = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "tarkovsens", "gui_prefs.json"
)


def load_prefs():
    try:
        with open(PREFS_PATH, "r", encoding="utf-8") as f:
            prefs = json.load(f)
        if isinstance(prefs, dict):
            return prefs
    except (OSError, ValueError):
        pass
    return {"dpi": 800, "ads_mode": "recommended"}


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
            creationflags=subprocess.CREATE_NO_WINDOW,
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


TARKOV_YAW = 0.125
CM_PER_INCH = 2.54
TARKOV_SENS_CONSTANT = (360.0 * CM_PER_INCH) / TARKOV_YAW  # 7315.2


def calculate_sensitivity(dpi, cm_per_360):
    """
    Calculate sensitivity given DPI and cm/360°.
    """
    return TARKOV_SENS_CONSTANT / (dpi * cm_per_360)


def calculate_cm_per_360(sensitivity, dpi):
    """
    Calculate cm/360° given sensitivity and DPI.
    """
    return TARKOV_SENS_CONSTANT / (dpi * sensitivity)


def format_current_sensitivity(label, sens, ads_sens, dpi):
    if isinstance(sens, (int, float)) and sens > 0 and dpi > 0:
        cm360 = calculate_cm_per_360(sens, dpi)
        return f"{label}: Sensitivity: {sens} ({cm360:.2f} cm/360°), ADS Sensitivity: {ads_sens}"
    return f"{label}: Sensitivity: {sens}, ADS Sensitivity: {ads_sens}"


def calculate_new_cm360(current_cm360, current_fov, new_fov):
    """
    Calculate the new cm/360° based on changes in vertical FOV.
    """
    current_tangent = math.tan(math.radians(current_fov / 2))
    new_tangent = math.tan(math.radians(new_fov / 2))
    return current_cm360 * (new_tangent / current_tangent)


def calculate_new_sensitivity(current_sens, current_fov, new_fov):
    """
    Calculate the new sensitivity required to maintain the same cm/360° when changing FOV.
    """
    current_tangent = math.tan(math.radians(current_fov / 2))
    new_tangent = math.tan(math.radians(new_fov / 2))
    return current_sens * (new_tangent / current_tangent)


def get_current_sensitivity(config_path):
    """
    Retrieve the current sensitivity settings from the given config file.
    """
    if config_path and os.path.isfile(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as file:
                data = json.load(file)
                return data.get("MouseSensitivity", "N/A"), data.get("MouseAimingSensitivity", "N/A")
        except Exception as e:
            print(f"Error reading sensitivity settings from {config_path}: {e}")
    return "N/A", "N/A"


def update_sensitivity_in_file(config_path, mouse_sensitivity, mouse_aiming_sensitivity):
    """
    Update the Escape from Tarkov control settings with new sensitivity values.
    """
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as file:
                data = json.load(file)

            data["MouseSensitivity"] = mouse_sensitivity
            data["MouseAimingSensitivity"] = mouse_aiming_sensitivity

            with open(config_path, 'w', encoding='utf-8') as file:
                json.dump(data, file, indent=4)

            print(f"Successfully updated sensitivity settings in {config_path}.")
        except Exception as e:
            print(f"Error updating sensitivity settings in {config_path}: {e}")
    else:
        print(f"Configuration file not found: {config_path}")


if __name__ == "__main__":
    dpi = prompt_float("Enter DPI: ")
    cm_per_360 = prompt_float("Enter cm/360°: ")
    sensitivity = calculate_sensitivity(dpi, cm_per_360)

    print("\nCalculated Values:")
    print(f"{'Sensitivity:':<37}{sensitivity:.3f}")
    print(f"{'Recommended ADS Sensitivity:':<37}{sensitivity * 1.3666666666666667 * 0.8:.3f}")
    print(f"{'ADS Sensitivity (Reddots identical):':<37}{sensitivity * 1.3666666666666667:.3f}")

    eft_config_path = os.path.join(os.getenv('APPDATA'), "Battlestate Games", "Escape from Tarkov", "Settings",
                                   "Control.ini")
    eft_arena_config_path = os.path.join(os.getenv('APPDATA'), "Battlestate Games", "Escape from Tarkov Arena",
                                         "Settings", "Control.ini")
    spt_configs = find_spt_configs(load_prefs())
    spt_config_path = next(iter(spt_configs)) if len(spt_configs) == 1 else None

    current_sens_eft, current_ads_sens_eft = get_current_sensitivity(eft_config_path)
    current_sens_arena, current_ads_sens_arena = get_current_sensitivity(eft_arena_config_path)
    current_sens_spt, current_ads_sens_spt = get_current_sensitivity(spt_config_path)

    print("\nCurrent Sensitivity Settings:")
    print(format_current_sensitivity("Escape from Tarkov", current_sens_eft, current_ads_sens_eft, dpi))
    print(format_current_sensitivity("Escape from Tarkov Arena", current_sens_arena, current_ads_sens_arena, dpi))
    print(format_current_sensitivity("SPTarkov", current_sens_spt, current_ads_sens_spt, dpi))

    user_input = input("\nDo you want to update the sensitivity values in Control.ini? (y/n): ")
    if user_input.lower() == 'y':
        suggested_sens = round(sensitivity, 3)
        suggested_ads_sens = round(sensitivity * 1.3666666666666667 * 0.8, 3)

        mouse_sens = prompt_float(f"Enter Mouse Sensitivity [{suggested_sens}]: ", default=suggested_sens)
        mouse_aiming_sens = prompt_float(
            f"Enter Mouse Aiming Sensitivity [{suggested_ads_sens}]: ",
            default=suggested_ads_sens
        )

        update_sensitivity_in_file(eft_config_path, mouse_sens, mouse_aiming_sens)
        update_sensitivity_in_file(eft_arena_config_path, mouse_sens, mouse_aiming_sens)
        if spt_config_path:
            update_sensitivity_in_file(spt_config_path, mouse_sens, mouse_aiming_sens)

    input("\nPress any key to exit...")
