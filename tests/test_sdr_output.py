"""Tests for optional HDR-to-SDR companion output."""

from pathlib import Path

import processor


def test_sdr_companion_skips_non_hdr_input(monkeypatch, tmp_path):
    source = tmp_path / "already_sdr.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "already_sdr (SDR).mp4"
    monkeypatch.setattr(processor, "_get_hdr_profile", lambda _path: None)

    created = processor.create_sdr_version(
        str(source), str(output), video_bitrate="15",
    )

    assert created is False
    assert not output.exists()


def test_sdr_companion_uses_tone_mapping_and_bt709(monkeypatch, tmp_path):
    source = tmp_path / "hdr.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "hdr (SDR).mp4"
    monkeypatch.setattr(
        processor,
        "_get_hdr_profile",
        lambda _path: {
            "transfer": "smpte2084",
            "primaries": "bt2020",
            "space": "bt2020nc",
            "pix_fmt": "yuv420p10le",
        },
    )
    captured = {}

    def fake_run(cmd, process_holder, cancel_check):
        captured["cmd"] = cmd
        Path(cmd[-1]).write_bytes(b"encoded SDR")
        return 0, ""

    verified = {}
    monkeypatch.setattr(processor, "_run_ffmpeg", fake_run)
    monkeypatch.setattr(
        processor, "verify_output",
        lambda path, expect_audio: verified.update(path=path, expect_audio=expect_audio),
    )
    monkeypatch.setattr(processor, "has_audio_stream", lambda _path: True)

    created = processor.create_sdr_version(
        str(source), str(output), video_bitrate="15",
        audio_bitrate="original", no_audio=False,
    )

    command = captured["cmd"]
    filter_graph = command[command.index("-vf") + 1]
    assert created is True
    assert "zscale=transfer=linear:npl=100" in filter_graph
    assert "tonemap=tonemap=hable" in filter_graph
    assert "format=yuv420p" in filter_graph
    assert "-c:v" in command and command[command.index("-c:v") + 1] == "libx264"
    assert ["-color_primaries", "bt709"] == command[
        command.index("-color_primaries"):command.index("-color_primaries") + 2
    ]
    assert ["-color_trc", "bt709"] == command[
        command.index("-color_trc"):command.index("-color_trc") + 2
    ]
    assert ["-colorspace", "bt709"] == command[
        command.index("-colorspace"):command.index("-colorspace") + 2
    ]
    assert verified == {"path": str(output), "expect_audio": True}


def test_sdr_companion_removes_partial_output_on_ffmpeg_failure(monkeypatch, tmp_path):
    source = tmp_path / "hdr.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "failed (SDR).mp4"
    monkeypatch.setattr(
        processor,
        "_get_hdr_profile",
        lambda _path: {"transfer": "smpte2084", "primaries": "bt2020", "space": "bt2020nc"},
    )

    def failed_run(cmd, process_holder, cancel_check):
        Path(cmd[-1]).write_bytes(b"partial")
        return 1, "zscale filter failed"

    monkeypatch.setattr(processor, "_run_ffmpeg", failed_run)

    try:
        processor.create_sdr_version(str(source), str(output), video_bitrate="15")
    except RuntimeError as exc:
        assert "could not create the SDR companion" in str(exc)
    else:
        raise AssertionError("Expected SDR conversion to fail")
    assert not output.exists()
