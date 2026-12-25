import os
import unittest
from unittest.mock import patch

from backend import graphics


class GraphicsTests(unittest.TestCase):
    def test_driver_is_scoped_to_emulator(self):
        self.assertEqual(graphics.emulator_env('software'), {'LIBGL_ALWAYS_SOFTWARE': '1'})
        self.assertEqual(graphics.emulator_env('opengl'), {'LD_PRELOAD': '/app/glx.so'})
        self.assertEqual(graphics.emulator_env('vulkan'), {'MESA_LOADER_DRIVER_OVERRIDE': 'zink'})
        with self.assertRaises(ValueError):
            graphics.emulator_env('invalid')

    @patch('backend.graphics.sp.run')
    def test_reject_software_or_wrong_driver(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = 'Accelerated: no\nOpenGL renderer string: llvmpipe'
        with self.assertRaises(RuntimeError):
            graphics.probe('opengl')
        run.return_value.stdout = 'Accelerated: yes\nOpenGL renderer string: AMD Radeon'
        with self.assertRaises(RuntimeError):
            graphics.probe('vulkan')

    @patch.dict(os.environ, {}, clear=True)
    @patch('backend.graphics.wait_socket')
    @patch('backend.graphics.sp.Popen')
    @patch('backend.graphics.os.access', return_value=False)
    def test_no_device(self, access, popen, wait_socket):
        with self.assertRaises(RuntimeError):
            graphics.start('vulkan')
        popen.assert_not_called()
        self.assertEqual(graphics.start('auto'), 'software')
        self.assertEqual(popen.call_args.args[0][0], 'Xvfb')

    @patch.dict(os.environ, {'XPERIA_GPU': 'opengl', 'XPERIA_GPU_MODES': 'vulkan opengl'})
    def test_graphics_selection_per_device(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            first, second = Path(tmp)/'first', Path(tmp)/'second'
            first.mkdir()
            second.mkdir()
            self.assertEqual(graphics.selected(first), 'opengl')
            graphics.save_preference(first, 'auto')
            self.assertEqual(graphics.preference(first), 'auto')
            self.assertEqual(graphics.selected(first), 'vulkan')
            self.assertEqual(graphics.selected(second), 'opengl')
            graphics.save_preference(first, 'software')
            self.assertEqual(graphics.selected(first), 'software')
            with self.assertRaises(ValueError):
                graphics.save_preference(first, 'other')
            self.assertEqual(graphics.selected(first), 'software')

    @patch.dict(os.environ, {'XPERIA_GPU_MODES': ''})
    def test_device_without_render_node(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            device = Path(tmp)
            (device/'graphics.conf').write_text('vulkan')
            self.assertEqual(graphics.selected(device), 'software')
            with self.assertRaises(ValueError):
                graphics.save_preference(device, 'opengl')
