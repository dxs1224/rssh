#!/usr/bin/env python3
import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("rssh", ROOT / "bin" / "rssh.py")
rssh = importlib.util.module_from_spec(SPEC)
sys.modules["rssh"] = rssh
SPEC.loader.exec_module(rssh)


class TestRssh(unittest.TestCase):
    def test_display_width_cjk(self):
        self.assertEqual(rssh.display_width("abc"), 3)
        self.assertEqual(rssh.display_width("远程"), 4)
        self.assertEqual(rssh.display_width("\x1b[38;2;203;166;247m远程Robot\x1b[0m"), 9)

    def test_ros_detection_env_and_overrides(self):
        env_humble = {"ROS_DISTRO": "humble", "ROS_VERSION": "2", "RMW_IMPLEMENTATION": "rmw_zenoh_cpp", "ROS_DOMAIN_ID": "7"}
        r2 = rssh.detect_ros("auto", env=env_humble)
        self.assertEqual(r2.mode, "ros2")
        self.assertEqual(r2.distro, "humble")
        self.assertEqual(r2.rmw_short, "zenoh")
        self.assertEqual(r2.domain_id, "7")

        env_jazzy = {"ROS_DISTRO": "jazzy", "RMW_IMPLEMENTATION": "rmw_cyclonedds_cpp"}
        rj = rssh.detect_ros("auto", env=env_jazzy)
        self.assertEqual(rj.mode, "ros2")
        self.assertEqual(rj.distro, "jazzy")
        self.assertEqual(rj.rmw_short, "cyclonedds")

        env_noetic = {"ROS_DISTRO": "noetic", "ROS_VERSION": "1", "ROS_MASTER_URI": "http://localhost:11311"}
        r1 = rssh.detect_ros("auto", env=env_noetic)
        self.assertEqual(r1.mode, "ros1")
        self.assertEqual(r1.distro, "noetic")
        self.assertEqual(r1.rmw_short, "")

        # CLI override wins over env
        ov = rssh.detect_ros("auto", cli_override="ros1", env=env_humble)
        self.assertEqual(ov.mode, "ros1")
        self.assertEqual(ov.source, "cli")

    def test_ros_detection_opt_ros_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            opt = Path(td)
            (opt / "noetic").mkdir()
            res = rssh.detect_ros("auto", env={}, opt_ros_dir=opt)
            self.assertEqual(res.mode, "ros1")
            self.assertEqual(res.distro, "noetic")
            self.assertEqual(res.source, "fs")

        with tempfile.TemporaryDirectory() as td:
            opt = Path(td)
            (opt / "jazzy").mkdir()
            res = rssh.detect_ros("auto", env={}, opt_ros_dir=opt)
            self.assertEqual(res.mode, "ros2")
            self.assertEqual(res.distro, "jazzy")

    def test_menu_items_ros2_vs_ros1(self):
        cfg = rssh.load_config(Path("/nonexistent/rssh.json"))
        r2 = rssh.RosEnv("ros2", "humble", "zenoh", "", "", "", "env")
        items2, def2 = rssh.build_menu_items(cfg, r2)
        self.assertEqual([it.label for it in items2], ["远程 Robot-A", "保持本机网络", "远程 Robot-B", "手动 SSH"])
        self.assertEqual(def2, 1)
        self.assertEqual(items2[def2].kind, "keep_local")

        r1 = rssh.RosEnv("ros1", "noetic", "", "", "", "", "env")
        items1, def1 = rssh.build_menu_items(cfg, r1)
        self.assertEqual([it.label for it in items1], ["本地主机调试", "本地从机调试", "远程 Robot-A", "远程 Robot-B", "手动 SSH"])
        self.assertEqual(def1, 0)
        self.assertEqual(items1[def1].kind, "ros1_local")

    def test_render_box_alignment_and_no_sb(self):
        cfg = rssh.load_config(Path("/nonexistent/rssh.json"))
        probe = {("192.168.1.102", 22): True}
        for mode, distro in (("ros2", "humble"), ("ros2", "jazzy"), ("ros1", "noetic")):
            ros = rssh.RosEnv(mode, distro, "zenoh" if mode == "ros2" else "", "", "", "", "env")
            items, def_idx = rssh.build_menu_items(cfg, ros)
            for enabled in (False, True):
                pal = rssh.Palette(enabled=enabled, truecolor=enabled)
                out = rssh.render_menu(items, def_idx, pal, ros, "192.168.1.100", probe, True)
                self.assertIn("RSSH", out)
                self.assertNotIn("███████╗██████╗", out)
                box_lines = [
                    rssh.strip_ansi(line)
                    for line in out.splitlines()
                    if any(ch in rssh.strip_ansi(line) for ch in ("╭", "│", "├", "╰"))
                ]
                widths = {rssh.display_width(line) for line in box_lines}
                self.assertEqual(len(widths), 1, f"Misaligned widths for {mode}/{enabled}: {widths}\n" + "\n".join(box_lines))

    def test_pick_local_ip_for_target(self):
        ip, matched = rssh.pick_local_ip_for_target("192.168.1.102", "192.168.1.100", ips=["10.0.0.5", "192.168.1.88"])
        self.assertEqual(ip, "192.168.1.88")
        self.assertTrue(matched)

        ip2, matched2 = rssh.pick_local_ip_for_target("192.168.1.102", "192.168.1.100", ips=["10.0.0.5"])
        self.assertEqual(ip2, "10.0.0.5")
        self.assertFalse(matched2)

        ip3, matched3 = rssh.pick_local_ip_for_target("192.168.1.102", "192.168.1.100", ips=[])
        self.assertEqual(ip3, "192.168.1.100")
        self.assertFalse(matched3)

    def test_config_roundtrip_and_permissions(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_file = Path(td) / "sub" / "config.json"
            cfg = rssh.load_config(cfg_file)
            cfg["presets"][0]["password"] = "secret123"
            rssh.save_config(cfg, cfg_file)
            mode = stat.S_IMODE(os.stat(cfg_file).st_mode)
            self.assertEqual(mode, 0o600)
            loaded = rssh.load_config(cfg_file)
            self.assertEqual(loaded["presets"][0]["password"], "secret123")

    def test_emit_shell_exports(self):
        with tempfile.TemporaryDirectory() as td:
            emit_file = Path(td) / "emit.sh"
            rssh.emit_shell_exports(
                str(emit_file),
                {"ROS_HOSTNAME": "192.168.1.50", "ROS_MASTER_URI": "http://192.168.1.102:11311"},
            )
            txt = emit_file.read_text(encoding="utf-8")
            self.assertIn("export ROS_HOSTNAME=192.168.1.50", txt)
            self.assertIn("export ROS_MASTER_URI=http://192.168.1.102:11311", txt)


if __name__ == "__main__":
    unittest.main()
