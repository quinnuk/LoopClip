"""Real FFmpeg integration coverage for the HDR-to-SDR companion path.

These tests intentionally generate tiny, tagged 10-bit HDR clips and run the
same processor function used by the queue. This catches problems that mocked
unit tests cannot: filter availability, real decoding/encoding, muxing, and
FFprobe validation of the finished SDR output.
"""

import json
import shutil
import subprocess

import pytest

import processor


def _run(command):
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    assert result.returncode == 0, (
        f"Command failed ({result.returncode}): {' '.join(map(str, command))}\n"
        f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    return result


@pytest.mark.parametrize("source_encoder", ["libaom-av1", "libx265", "ffv1"])
def test_real_hdr_to_sdr_conversion(source_encoder, tmp_path):
    """Convert 10-bit PQ inputs from AV1, HEVC and FFV1 through the real SDR path."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg/FFprobe are not installed in this environment")

    encoders = _run([ffmpeg, "-hide_banner", "-encoders"]).stdout
    filters = _run([ffmpeg, "-hide_banner", "-filters"]).stdout

    for required_filter in ("zscale", "tonemap"):
        assert required_filter in filters, (
            f"The FFmpeg build is missing the required {required_filter} filter"
        )
    assert "libx264" in encoders, "The FFmpeg build is missing the libx264 encoder"

    if source_encoder not in encoders:
        pytest.skip(f"This FFmpeg build does not include {source_encoder}")

    hdr_input = tmp_path / f"synthetic-pq-{source_encoder}.mkv"
    sdr_output = tmp_path / f"synthetic-pq-{source_encoder} (SDR).mp4"

    source_command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000",
        "-t", "2",
        "-map", "0:v:0", "-map", "1:a:0",
        # Set colour properties on the frames as well as the output stream.
        # Encoder/container flags alone were not reliably propagated by the
        # Windows FFmpeg build used in CI.
        "-vf", (
            "format=yuv420p10le,"
            "setparams=range=limited:color_primaries=bt2020:"
            "color_trc=smpte2084:colorspace=bt2020nc"
        ),
        "-pix_fmt", "yuv420p10le",
        "-color_primaries", "bt2020",
        "-color_trc", "smpte2084",
        "-colorspace", "bt2020nc",
    ]

    if source_encoder == "libaom-av1":
        source_command += [
            "-c:v", "libaom-av1", "-cpu-used", "8", "-row-mt", "1",
            "-crf", "35", "-b:v", "0",
        ]
    elif source_encoder == "libx265":
        source_command += [
            "-c:v", "libx265", "-preset", "ultrafast",
            "-x265-params", "log-level=error:pools=4:frame-threads=2",
        ]
    else:
        source_command += ["-c:v", "ffv1", "-level", "3"]

    source_command += [
        "-c:a", "aac", "-b:a", "96k", "-shortest", str(hdr_input),
    ]
    _run(source_command)

    # Check the fixture with the same external probe used by the application.
    # This distinguishes a broken test fixture from a regression in detection.
    source_probe = _run([
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,pix_fmt,color_primaries,color_transfer,color_space",
        "-of", "json", str(hdr_input),
    ])
    source_streams = json.loads(source_probe.stdout).get("streams", [])
    assert len(source_streams) == 1, (
        f"Expected one video stream in the generated HDR fixture: {source_streams}"
    )
    source_video = source_streams[0]
    assert source_video.get("pix_fmt") == "yuv420p10le", (
        f"The generated HDR fixture is not 10-bit: {source_video}"
    )
    assert source_video.get("color_transfer") == "smpte2084", (
        f"The generated HDR fixture is missing its PQ transfer tag: {source_video}"
    )
    assert source_video.get("color_primaries") == "bt2020", (
        f"The generated HDR fixture is missing its BT.2020 primaries: {source_video}"
    )
    assert source_video.get("color_space") == "bt2020nc", (
        f"The generated HDR fixture is missing its BT.2020 matrix: {source_video}"
    )

    profile = processor._get_hdr_profile(str(hdr_input))
    assert profile is not None, (
        f"Processor did not recognise the FFprobe-confirmed PQ HDR source: {source_video}"
    )
    assert profile["transfer"] == "smpte2084"
    assert profile["primaries"] == "bt2020"
    assert profile["space"] == "bt2020nc"
    assert profile["pix_fmt"] == "yuv420p10le"

    created = processor.create_sdr_version(
        input_path=str(hdr_input),
        output_path=str(sdr_output),
        video_bitrate="2",
        audio_bitrate="original",
        no_audio=False,
    )
    assert created is True
    assert sdr_output.exists() and sdr_output.stat().st_size > 0

    probe = _run([
        ffprobe, "-v", "error",
        "-show_entries",
        "stream=codec_type,codec_name,pix_fmt,color_primaries,color_transfer,color_space",
        "-of", "json", str(sdr_output),
    ])
    streams = json.loads(probe.stdout)["streams"]
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]

    assert len(video_streams) == 1, f"Expected one SDR video stream, got: {streams}"
    assert len(audio_streams) == 1, f"Expected the source audio to be retained, got: {streams}"
    video = video_streams[0]
    assert video["codec_name"] == "h264"
    assert video["pix_fmt"] == "yuv420p"
    assert video["color_primaries"] == "bt709"
    assert video["color_transfer"] == "bt709"
    assert video["color_space"] == "bt709"
