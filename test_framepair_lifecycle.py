"""Framepair owns the core lifetime even when capture aborts.

The native core, ROM and Pillow are not required for these lifecycle tests.
"""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

MODULE_PATH = Path(__file__).resolve().with_name("framepair.py")
pil_stub = types.ModuleType("PIL")
pil_stub.Image = Mock()
spec = importlib.util.spec_from_file_location("volt_framepair_lifecycle", MODULE_PATH)
framepair = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"PIL": pil_stub}):
    spec.loader.exec_module(framepair)


class FramepairLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.core = Mock()
        self.core.__enter__ = Mock(return_value=self.core)
        self.core.__exit__ = Mock(side_effect=lambda *exc: (self.core.close(), False)[1])
        self.args = ["framepair.py", "state", "-", "2", "out.png"]

    def test_close_on_state_load_failure(self):
        self.core.load_state.side_effect = OSError("state unavailable")
        with patch.object(framepair, "LibretroCore", return_value=self.core), \
                patch.object(sys, "argv", self.args):
            with self.assertRaisesRegex(OSError, "state unavailable"):
                framepair.main()
        self.core.close.assert_called_once()

    def test_close_on_png_failure(self):
        img = Mock()
        img.size = (2, 1)
        image_api = Mock()
        image_api.new.return_value.save.side_effect = OSError("write failed")
        with patch.object(framepair, "LibretroCore", return_value=self.core), \
                patch.object(framepair, "frame_img", return_value=img), \
                patch.object(framepair, "Image", image_api), \
                patch.object(sys, "argv", self.args):
            with self.assertRaisesRegex(OSError, "write failed"):
                framepair.main()
        self.core.close.assert_called_once()

    def test_close_on_success(self):
        img = Mock()
        img.size = (2, 1)
        image_api = Mock()
        image_api.new.return_value.size = (8, 1)
        with patch.object(framepair, "LibretroCore", return_value=self.core), \
                patch.object(framepair, "frame_img", return_value=img), \
                patch.object(framepair, "Image", image_api), \
                patch.object(sys, "argv", self.args):
            framepair.main()
        image_api.new.return_value.save.assert_called_once_with("out.png")
        self.core.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
