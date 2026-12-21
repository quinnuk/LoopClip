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
    assert "setparams=colorspace=bt2020nc" in filter_graph
    assert "color_trc=smpte2084" in filter_graph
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



def test_queue_creates_sdr_companion_from_finished_output(monkeypatch, tmp_path):
    from models import QueueItem, QueueState
    from queue_manager import QueueManager

    source = tmp_path / "downloaded_hdr.mp4"
    source.write_bytes(b"download")
    finished_hdr = tmp_path / "Aquascape - 10s loop.mp4"
    finished_hdr.write_bytes(b"finished HDR")

    manager = QueueManager(on_update=lambda: None, temp_root=tmp_path / "temp")
    item = QueueItem(
        url="https://example.invalid/video",
        quality="4k_hdr",
        no_audio=False,
        audio_bitrate="original",
        video_bitrate="15",
        auto_loop=False,
        loop_method="combined",
        similarity=98.0,
        search_start="00:00:00",
        search_stop="",
        downsample=1,
        min_loop_seconds=None,
        max_loop_seconds=None,
        output_folder=str(tmp_path),
        delete_original=False,
        seamless_loop=False,
        crossfade_seconds=2.0,
        create_sdr_version=True,
    )
    monkeypatch.setattr(manager, "_run_download", lambda _item: str(source))
    monkeypatch.setattr(processor, "get_duration_seconds", lambda _path: 10.0)
    monkeypatch.setattr(
        manager, "_run_loop_or_finalize",
        lambda _item, _source, _duration: str(finished_hdr),
    )
    captured = {}

    def fake_sdr(input_path, output_path, **_kwargs):
        captured["input_path"] = input_path
        captured["output_path"] = output_path
        Path(output_path).write_bytes(b"finished SDR")
        return True

    monkeypatch.setattr(processor, "create_sdr_version", fake_sdr)

    manager._process_item(item)

    assert item.state == QueueState.FINISHED
    assert item.output_name == finished_hdr.name
    assert item.sdr_output_name == "Aquascape - 10s loop (SDR).mp4"
    assert captured["input_path"] == str(finished_hdr)
    assert Path(captured["output_path"]).exists()



def test_sdr_companion_removes_partial_output_when_cancelled(monkeypatch, tmp_path):
    source = tmp_path / "hdr.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "cancelled (SDR).mp4"
    monkeypatch.setattr(
        processor,
        "_get_hdr_profile",
        lambda _path: {"transfer": "smpte2084", "primaries": "bt2020", "space": "bt2020nc"},
    )

    def cancelled_run(cmd, process_holder, cancel_check):
        Path(cmd[-1]).write_bytes(b"partial")
        raise processor.CancelledError("cancelled")

    monkeypatch.setattr(processor, "_run_ffmpeg", cancelled_run)

    try:
        processor.create_sdr_version(str(source), str(output), video_bitrate="15")
    except processor.CancelledError:
        pass
    else:
        raise AssertionError("Expected cancellation to propagate")
    assert not output.exists()


def test_verify_output_reports_raw_ffprobe_response_when_video_missing(monkeypatch, tmp_path):
    output = tmp_path / "empty_streams.mp4"
    output.write_bytes(b"non-empty but not a valid video stream")

    def fake_probe(*_args, **_kwargs):
        import subprocess
        return subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout="", stderr="probe produced no streams",
        )

    monkeypatch.setattr(processor.subprocess, "run", fake_probe)

    try:
        processor.verify_output(str(output), expect_audio=False)
    except processor.OutputValidationError as exc:
        message = str(exc)
        assert "no video stream" in message
        assert "ffprobe stdout='<empty>'" in message
        assert "ffprobe stderr='probe produced no streams'" in message
        assert "size=" in message
    else:
        raise AssertionError("Expected output validation to fail")



def test_verify_output_accepts_ffprobe_csv_stream_fields_with_trailing_commas(monkeypatch, tmp_path):
    output = tmp_path / "valid_sdr.mp4"
    output.write_bytes(b"non-empty test output")

    def fake_probe(*_args, **_kwargs):
        import subprocess
        return subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout="video,\naudio,\n", stderr="",
        )

    monkeypatch.setattr(processor.subprocess, "run", fake_probe)

    processor.verify_output(str(output), expect_audio=True)


def test_queue_deletes_hdr_only_after_verified_sdr_creation(monkeypatch, tmp_path):
    from models import QueueItem, QueueState
    from queue_manager import QueueManager

    downloaded = tmp_path / "downloaded_hdr.mp4"
    downloaded.write_bytes(b"download")
    finished_hdr = tmp_path / "Aquascape - 10s loop.mp4"
    finished_hdr.write_bytes(b"finished HDR")

    manager = QueueManager(on_update=lambda: None, temp_root=tmp_path / "temp")
    item = QueueItem(
        url="https://example.invalid/video",
        quality="4k_hdr",
        no_audio=False,
        audio_bitrate="original",
        video_bitrate="15",
        auto_loop=False,
        loop_method="combined",
        similarity=98.0,
        search_start="00:00:00",
        search_stop="",
        downsample=1,
        min_loop_seconds=None,
        max_loop_seconds=None,
        output_folder=str(tmp_path),
        delete_original=False,
        seamless_loop=False,
        crossfade_seconds=2.0,
        create_sdr_version=True,
        delete_hdr_after_sdr=True,
    )
    monkeypatch.setattr(manager, "_run_download", lambda _item: str(downloaded))
    monkeypatch.setattr(processor, "get_duration_seconds", lambda _path: 10.0)
    monkeypatch.setattr(
        manager, "_run_loop_or_finalize",
        lambda _item, _source, _duration: str(finished_hdr),
    )

    def create_verified_sdr(input_path, output_path, **_kwargs):
        assert Path(input_path).exists()
        Path(output_path).write_bytes(b"verified SDR")
        return True  # Production returns True only after FFprobe validation.

    monkeypatch.setattr(processor, "create_sdr_version", create_verified_sdr)

    manager._process_item(item)

    sdr_path = tmp_path / "Aquascape - 10s loop (SDR).mp4"
    assert item.state == QueueState.FINISHED
    assert not finished_hdr.exists()
    assert sdr_path.exists()
    assert item.output_name == sdr_path.name
    assert item.sdr_output_name is None


def test_queue_keeps_hdr_when_sdr_creation_fails(monkeypatch, tmp_path):
    from models import QueueItem, QueueState
    from queue_manager import QueueManager

    downloaded = tmp_path / "downloaded_hdr.mp4"
    downloaded.write_bytes(b"download")
    finished_hdr = tmp_path / "Aquascape - 10s loop.mp4"
    finished_hdr.write_bytes(b"finished HDR")

    manager = QueueManager(on_update=lambda: None, temp_root=tmp_path / "temp")
    item = QueueItem(
        url="https://example.invalid/video",
        quality="4k_hdr",
        no_audio=False,
        audio_bitrate="original",
        video_bitrate="15",
        auto_loop=False,
        loop_method="combined",
        similarity=98.0,
        search_start="00:00:00",
        search_stop="",
        downsample=1,
        min_loop_seconds=None,
        max_loop_seconds=None,
        output_folder=str(tmp_path),
        delete_original=False,
        seamless_loop=False,
        crossfade_seconds=2.0,
        create_sdr_version=True,
        delete_hdr_after_sdr=True,
    )
    monkeypatch.setattr(manager, "_run_download", lambda _item: str(downloaded))
    monkeypatch.setattr(processor, "get_duration_seconds", lambda _path: 10.0)
    monkeypatch.setattr(
        manager, "_run_loop_or_finalize",
        lambda _item, _source, _duration: str(finished_hdr),
    )

    def failed_sdr(_input_path, output_path, **_kwargs):
        # The production converter removes its partial output before raising.
        raise RuntimeError("simulated conversion/validation failure")

    monkeypatch.setattr(processor, "create_sdr_version", failed_sdr)

    manager._process_item(item)

    assert item.state == QueueState.FINISHED
    assert finished_hdr.exists()
    assert not (tmp_path / "Aquascape - 10s loop (SDR).mp4").exists()
    assert item.output_name == finished_hdr.name
    assert "could not be created" in item.warning_message

