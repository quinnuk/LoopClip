"""Unit tests for HDR detection and encoder argument selection."""

import json
import unittest
from unittest.mock import Mock, patch

import processor


class HDRProfileTests(unittest.TestCase):
    @patch("processor.subprocess.run")
    def test_detects_hdr10_pq_stream(self, run):
        run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({
                "streams": [{
                    "color_primaries": "bt2020",
                    "color_transfer": "smpte2084",
                    "color_space": "bt2020nc",
                    "pix_fmt": "yuv420p10le",
                }]
            }),
        )

        profile = processor._get_hdr_profile("hdr10.mp4")

        self.assertEqual(profile["transfer"], "smpte2084")
        self.assertEqual(profile["primaries"], "bt2020")
        self.assertEqual(profile["space"], "bt2020nc")

    @patch("processor.subprocess.run")
    def test_detects_hlg_stream(self, run):
        run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({"streams": [{"color_transfer": "arib-std-b67"}]}),
        )

        self.assertEqual(
            processor._get_hdr_profile("hlg.mp4")["transfer"],
            "arib-std-b67",
        )

    @patch("processor.subprocess.run")
    def test_sdr_stream_is_not_classified_as_hdr(self, run):
        run.return_value = Mock(
            returncode=0,
            stdout=json.dumps({"streams": [{"color_transfer": "bt709"}]}),
        )

        self.assertIsNone(processor._get_hdr_profile("sdr.mp4"))

    @patch("processor.subprocess.run")
    def test_missing_probe_data_is_safe(self, run):
        run.return_value = Mock(returncode=1, stdout="")

        self.assertIsNone(processor._get_hdr_profile("unknown.mp4"))

    def test_nvenc_uses_10_bit_p010_and_main10(self):
        profile = {
            "transfer": "smpte2084",
            "primaries": "bt2020",
            "space": "bt2020nc",
        }

        pixel_filter, args = processor._hdr_encoder_args(profile, "nvenc")

        self.assertEqual(pixel_filter, "format=p010le")
        self.assertIn(["-profile:v", "main10"], [args[i:i + 2] for i in range(len(args) - 1)])
        self.assertIn(["-color_trc", "smpte2084"], [args[i:i + 2] for i in range(len(args) - 1)])

    def test_cpu_uses_10_bit_yuv420_and_main10(self):
        profile = {
            "transfer": "arib-std-b67",
            "primaries": "bt2020",
            "space": "bt2020nc",
        }

        pixel_filter, args = processor._hdr_encoder_args(profile, "cpu")

        self.assertEqual(pixel_filter, "format=yuv420p10le")
        self.assertIn(["-pix_fmt", "yuv420p10le"], [args[i:i + 2] for i in range(len(args) - 1)])
        self.assertIn(["-profile:v", "main10"], [args[i:i + 2] for i in range(len(args) - 1)])


if __name__ == "__main__":
    unittest.main()
