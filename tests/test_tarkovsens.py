import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from tempfile import TemporaryDirectory

import tarkovsens
import tarkovsens_gui


def _write_control_ini(path: Path, sens=0.200, ads=0.219, extra=None, bom=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "MouseSensitivity": sens,
        "MouseAimingSensitivity": ads,
        "OpticSensitivity": 0.5,
    }
    if extra:
        payload.update(extra)
    encoding = "utf-8-sig" if bom else "utf-8"
    path.write_text(json.dumps(payload, indent=4), encoding=encoding)


class TestSensitivityMath(unittest.TestCase):
    def test_round_trip_cm_and_sensitivity(self):
        dpi = 800
        cm360 = 45.72
        sens = tarkovsens.calculate_sensitivity(dpi, cm360)
        self.assertAlmostEqual(sens, 0.2, places=4)
        self.assertAlmostEqual(
            tarkovsens.calculate_cm_per_360(sens, dpi), cm360, places=4
        )

    def test_invalid_non_positive_inputs_raise(self):
        with self.assertRaises(ValueError):
            tarkovsens.calculate_sensitivity(0, 40)
        with self.assertRaises(ValueError):
            tarkovsens.calculate_sensitivity(800, -10)
        with self.assertRaises(ValueError):
            tarkovsens.calculate_cm_per_360(0, 800)
        with self.assertRaises(ValueError):
            tarkovsens.calculate_ads_sensitivity(0, "recommended")

    def test_ads_presets_and_detection(self):
        hip = 0.200
        rec = round(tarkovsens.calculate_ads_sensitivity(hip, "recommended"), 3)
        red = round(tarkovsens.calculate_ads_sensitivity(hip, "reddot"), 3)
        same = round(tarkovsens.calculate_ads_sensitivity(hip, "hipfire"), 3)

        self.assertEqual(same, hip)
        self.assertAlmostEqual(rec, 0.219, places=3)
        self.assertAlmostEqual(red, 0.273, places=3)

        self.assertEqual(tarkovsens.detect_ads_mode(hip, rec), "recommended")
        self.assertEqual(tarkovsens.detect_ads_mode(hip, red), "reddot")
        self.assertEqual(tarkovsens.detect_ads_mode(hip, hip), "hipfire")
        self.assertEqual(tarkovsens.detect_ads_mode(hip, 0.350), "manual")

    def test_fov_scaling(self):
        cm_same = tarkovsens.calculate_new_cm360(40.0, 63.0, 63.0)
        self.assertAlmostEqual(cm_same, 40.0, places=6)
        cm_wider = tarkovsens.calculate_new_cm360(40.0, 50.0, 75.0)
        self.assertGreater(cm_wider, 40.0)


class TestConfigIOAndDiscovery(unittest.TestCase):
    def test_atomic_write_preserves_extra_keys_and_handles_bom(self):
        with TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "Control.ini"
            _write_control_ini(
                cfg,
                sens=0.200,
                ads=0.219,
                extra={"InvertX": False, "KeyBindings": [1, 2, 3]},
                bom=True,
            )

            prev = tarkovsens.write_config_sensitivity(cfg, 0.175, 0.191)
            self.assertEqual(prev["previousSens"], 0.200)
            self.assertEqual(prev["previousAds"], 0.219)

            updated = tarkovsens.read_json_file(cfg)
            self.assertEqual(updated["MouseSensitivity"], 0.175)
            self.assertEqual(updated["MouseAimingSensitivity"], 0.191)
            self.assertEqual(updated["InvertX"], False)
            self.assertEqual(updated["KeyBindings"], [1, 2, 3])
            # No stray temp files left behind
            leftovers = [p for p in Path(tmp).iterdir() if p.suffix == ".tmp"]
            self.assertEqual(leftovers, [])

    def test_default_config_targets_handles_empty_appdata(self):
        targets = tarkovsens.default_config_targets(appdata="")
        self.assertEqual(len(targets), 3)
        self.assertIsNone(targets[0]["path"])
        self.assertIsNone(targets[1]["path"])
        self.assertIsNone(targets[2]["path"])

    def test_spt_configs_in_folder_layouts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            direct_cfg = root / "legacy" / "user" / "sptsettings" / "Control.ini"
            _write_control_ini(direct_cfg)
            self.assertEqual(
                tarkovsens.spt_configs_in_folder(root / "legacy"),
                {str(direct_cfg.resolve())},
            )
            self.assertEqual(
                tarkovsens.spt_configs_in_folder(direct_cfg.parent),
                {str(direct_cfg.resolve())},
            )

            nested_cfg = root / "modern" / "SPT" / "user" / "sptsettings" / "Control.ini"
            _write_control_ini(nested_cfg)
            self.assertEqual(
                tarkovsens.spt_configs_in_folder(root / "modern"),
                {str(nested_cfg.resolve())},
            )

            # Ambiguous folder containing both layouts
            both = root / "both"
            c1 = both / "user" / "sptsettings" / "Control.ini"
            c2 = both / "SPT" / "user" / "sptsettings" / "Control.ini"
            _write_control_ini(c1)
            _write_control_ini(c2)
            self.assertEqual(len(tarkovsens.spt_configs_in_folder(both)), 2)


class TestGuiAPI(unittest.TestCase):
    def test_initial_state_save_undo_and_prefs_persistence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            appdata = root / "AppData"
            prefs_path = str(root / "prefs" / "gui_prefs.json")

            eft_cfg = (
                appdata
                / "Battlestate Games"
                / "Escape from Tarkov"
                / "Settings"
                / "Control.ini"
            )
            arena_cfg = (
                appdata
                / "Battlestate Games"
                / "Escape from Tarkov Arena"
                / "Settings"
                / "Control.ini"
            )
            spt_root = root / "SPTarkov"
            spt_cfg = spt_root / "user" / "sptsettings" / "Control.ini"

            _write_control_ini(eft_cfg, sens=0.200, ads=0.219)
            _write_control_ini(arena_cfg, sens=0.185, ads=0.202)
            _write_control_ini(spt_cfg, sens=0.210, ads=0.230)

            api = tarkovsens_gui.TarkovSensAPI(
                prefs_path=prefs_path,
                appdata=str(appdata),
                game_running_fn=lambda: False,
            )

            # Attach SPT folder manually
            sel = api.select_spt_folder_path(str(spt_root))
            self.assertNotIn("error", sel)
            self.assertEqual(len(sel["targets"]), 3)

            init = api.get_initial_state()
            self.assertEqual(init["dpi"], 800.0)
            self.assertEqual(init["currentSens"], 0.200)
            self.assertEqual(init["adsMode"], "recommended")
            self.assertEqual(init["theme"], "system")
            self.assertEqual(set(init["selectedIds"]), {"eft", "arena", "spt"})

            # Persist UI prefs (dark theme + subset of configs)
            self.assertTrue(
                api.save_ui_prefs(
                    {"theme": "dark", "dpi": 1600, "selected_ids": ["eft", "spt"]}
                )["ok"]
            )

            # Save new sensitivity to EFT + SPT only
            res = api.save_settings(0.150, 0.164, ["eft", "spt"], 1600, "recommended")
            self.assertTrue(res["ok"])
            self.assertTrue(res["canUndo"])
            self.assertEqual(tarkovsens.read_json_file(eft_cfg)["MouseSensitivity"], 0.150)
            self.assertEqual(tarkovsens.read_json_file(spt_cfg)["MouseSensitivity"], 0.150)
            # Arena untouched
            self.assertEqual(tarkovsens.read_json_file(arena_cfg)["MouseSensitivity"], 0.185)

            # Undo restores exact original values per file
            undo = api.undo_last_save()
            self.assertTrue(undo["ok"])
            self.assertFalse(undo["canUndo"])
            self.assertEqual(tarkovsens.read_json_file(eft_cfg)["MouseSensitivity"], 0.200)
            self.assertEqual(tarkovsens.read_json_file(eft_cfg)["MouseAimingSensitivity"], 0.219)
            self.assertEqual(tarkovsens.read_json_file(spt_cfg)["MouseSensitivity"], 0.210)
            self.assertEqual(tarkovsens.read_json_file(spt_cfg)["MouseAimingSensitivity"], 0.230)

            # Fresh API instance restores saved theme, dpi, and selected_ids
            api2 = tarkovsens_gui.TarkovSensAPI(
                prefs_path=prefs_path,
                appdata=str(appdata),
                game_running_fn=lambda: False,
            )
            init2 = api2.get_initial_state()
            self.assertEqual(init2["theme"], "dark")
            self.assertEqual(init2["dpi"], 1600.0)
            self.assertEqual(init2["selectedIds"], ["eft", "spt"])

    def test_save_rejects_invalid_values(self):
        with TemporaryDirectory() as tmp:
            api = tarkovsens_gui.TarkovSensAPI(
                prefs_path=str(Path(tmp) / "prefs.json"),
                appdata=tmp,
                game_running_fn=lambda: False,
            )
            self.assertFalse(api.save_settings("abc", 0.2, ["eft"], 800, "recommended")["ok"])
            self.assertFalse(api.save_settings(0, 0.2, ["eft"], 800, "recommended")["ok"])
            self.assertFalse(api.save_settings(0.2, 0.2, ["eft"], 10, "recommended")["ok"])

    def test_clamp_window_geometry_handles_disconnected_monitors(self):
        screens = [SimpleNamespace(x=0, y=0, width=1920, height=1080)]
        clamped = tarkovsens_gui.clamp_window_geometry(
            {"x": 3200, "y": -400, "width": 660, "height": 768}, screens
        )
        self.assertGreaterEqual(clamped["x"], 0)
        self.assertLessEqual(clamped["x"] + clamped["width"], 1920)
        self.assertGreaterEqual(clamped["y"], 0)
        self.assertLessEqual(clamped["y"] + clamped["height"], 1080)

        # Tiny values clamp up to minimum window size
        min_clamped = tarkovsens_gui.clamp_window_geometry(
            {"x": 100, "y": 100, "width": 200, "height": 200}, screens
        )
        self.assertEqual(min_clamped["width"], tarkovsens_gui.MIN_WIDTH)
        self.assertEqual(min_clamped["height"], tarkovsens_gui.MIN_HEIGHT)

    def test_resolve_initial_background(self):
        self.assertEqual(
            tarkovsens_gui.resolve_initial_background("light"), tarkovsens_gui.LIGHT_BG
        )
        self.assertEqual(
            tarkovsens_gui.resolve_initial_background("dark"), tarkovsens_gui.DARK_BG
        )


if __name__ == "__main__":
    unittest.main()
