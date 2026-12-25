from __future__ import annotations

import unittest
from unittest.mock import patch

from jarvis_agent.input_control import RemoteInput


class InputTests(unittest.TestCase):
    @patch("jarvis_agent.input_control.display_size", return_value=(1366, 768))
    def test_input_requires_explicit_session(self, _display):
        control = RemoteInput()
        with self.assertRaises(PermissionError):
            control.send("key", {"key": "Escape"})

    @patch("jarvis_agent.input_control.subprocess.run")
    @patch("jarvis_agent.input_control.display_size", return_value=(1366, 768))
    def test_key_and_pointer_arguments_are_bounded(self, _display, run):
        control = RemoteInput()
        control.active = True
        run.return_value.returncode = 0
        control.send("key", {"key": "Escape"})
        self.assertEqual(run.call_args.args[0], ["xdotool", "key", "--clearmodifiers", "Escape"])
        with self.assertRaises(ValueError):
            control.send("click", {"x": 1366, "y": 10})
        with self.assertRaises(ValueError):
            control.send("key", {"key": "Ctrl+Alt+Delete;rm"})
