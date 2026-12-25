from __future__ import annotations

import unittest

from jarvis_agent.streaming import ScreenStream


class StreamingPresetTests(unittest.IsolatedAsyncioTestCase):
    async def test_profiles_expose_target_resolution_quality_and_cap(self):
        stream = ScreenStream(low_resource=True, fps_limit=12)
        async def publish(_topic, _payload):
            return None
        status = stream.start("high", publish, "540p", 30)
        self.assertEqual(status["target_fps"], 60)
        self.assertEqual(status["resolution"], {"width": 960, "height": 540})
        self.assertEqual(status["jpeg_quality"], 30)
        self.assertEqual(status["low_resource_cap_fps"], 12)
        await stream.stop_async()

    async def test_invalid_resolution_and_quality_are_rejected(self):
        stream = ScreenStream()
        async def publish(_topic, _payload):
            return None
        with self.assertRaises(ValueError):
            stream.start("standard", publish, "4k", 45)
        with self.assertRaises(ValueError):
            stream.start("standard", publish, "360p", 99)
