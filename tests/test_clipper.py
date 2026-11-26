"""Testes unitários e de integração com vídeo sintético via FFmpeg."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from clipper.cli import run_batch, run_compress_batch
from clipper.config import ClipConfig, load_config
from clipper.video import (
    build_compress_command,
    build_filter_complex,
    compute_layout,
    convert_video,
    get_ffmpeg_path,
    probe_video,
)


class TestConfigAndGeometry(unittest.TestCase):
    def test_default_config_is_valid(self) -> None:
        cfg = load_config("config.json")
        self.assertEqual(cfg.width, 1080)
        self.assertEqual(cfg.height, 1920)
        self.assertGreaterEqual(cfg.zoom, 1.0)

    def test_invalid_zoom_raises(self) -> None:
        with self.assertRaises(ValueError):
            ClipConfig(zoom=0.5).validate()

    def test_layout_full_width_16_9(self) -> None:
        cfg = ClipConfig(zoom=1.0, vertical_zoom=1.0)
        geom = compute_layout(1920, 1080, cfg)
        self.assertEqual((geom.crop_w, geom.crop_h), (1920, 1080))
        self.assertEqual((geom.fg_w, geom.fg_h), (1080, 608))
        self.assertEqual(geom.overlay_x, 0)
        self.assertEqual(geom.overlay_y, (1920 - 608) // 2)

    def test_layout_zoomed_16_9(self) -> None:
        cfg = ClipConfig(zoom=1.5, vertical_zoom=1.0)
        geom = compute_layout(1920, 1080, cfg)
        self.assertEqual((geom.crop_w, geom.crop_h), (1280, 1080))
        self.assertEqual((geom.fg_w, geom.fg_h), (1080, 910))
        self.assertEqual(geom.overlay_x, 0)

    def test_filter_complex_contains_blur_and_overlay(self) -> None:
        cfg = ClipConfig(zoom=1.35, blur_strength=25)
        from clipper.video import VideoInfo

        filt = build_filter_complex(VideoInfo(1920, 1080, 5.0, True), cfg)
        self.assertIn("gblur=sigma=", filt)
        self.assertIn("overlay=", filt)

    def test_compress_command_normalizes_audio_to_minus_14_lufs(self) -> None:
        from clipper.video import VideoInfo

        ffmpeg = get_ffmpeg_path()
        cfg = ClipConfig(loudness_lufs=-14.0, compress_crf=24)
        cmd = build_compress_command(
            ffmpeg,
            Path("entrada.mp4"),
            Path("saida.mp4"),
            VideoInfo(1080, 1920, 5.0, True),
            cfg,
        )
        cmd_text = " ".join(cmd)
        self.assertIn("loudnorm=I=-14.0:TP=-1.0:LRA=11", cmd_text)
        self.assertIn("-crf 24", cmd_text)


class TestEndToEndConversion(unittest.TestCase):
    def _create_sample_video(self, path: Path, with_audio: bool = True) -> None:
        ffmpeg = get_ffmpeg_path()
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=30:duration=1.5",
        ]
        if with_audio:
            cmd.extend(["-f", "lavfi", "-i", "sine=frequency=440:duration=1.5"])
        cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
        if with_audio:
            cmd.extend(["-c:a", "aac", "-shortest"])
        cmd.append(str(path))
        subprocess.run(cmd, check=True)

    def test_convert_video_with_audio(self) -> None:
        ffmpeg = get_ffmpeg_path()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "lol_clip.mp4"
            dst = tmp_dir / "out" / "lol_clip_shorts.mp4"
            self._create_sample_video(src, with_audio=True)

            cfg = ClipConfig(zoom=1.35, blur_strength=20, fps=30, preset="ultrafast")
            convert_video(src, dst, cfg, ffmpeg_path=ffmpeg)

            self.assertTrue(dst.exists())
            out_info = probe_video(ffmpeg, dst)
            self.assertEqual((out_info.width, out_info.height), (1080, 1920))
            self.assertTrue(out_info.has_audio)
            self.assertGreater(out_info.duration_seconds, 1.0)

    def test_batch_run_skips_existing_unless_overwrite(self) -> None:
        ffmpeg = get_ffmpeg_path()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            in_dir = tmp_dir / "entrada"
            out_dir = tmp_dir / "saida"
            in_dir.mkdir()
            src = in_dir / "jogada_no_audio.mp4"
            self._create_sample_video(src, with_audio=False)

            cfg = ClipConfig(
                input_dir=str(in_dir),
                output_dir=str(out_dir),
                zoom=1.0,
                fps=30,
                preset="ultrafast",
                overwrite=False,
            )
            exit_code = run_batch(cfg)
            self.assertEqual(exit_code, 0)
            out_file = out_dir / "jogada_no_audio_shorts.mp4"
            self.assertTrue(out_file.exists())

            out_info = probe_video(ffmpeg, out_file)
            self.assertEqual((out_info.width, out_info.height), (1080, 1920))
            self.assertFalse(out_info.has_audio)

            # Segunda execução sem overwrite deve pular sem erro
            first_mtime = out_file.stat().st_mtime_ns
            exit_code_2 = run_batch(cfg)
            self.assertEqual(exit_code_2, 0)
            self.assertEqual(out_file.stat().st_mtime_ns, first_mtime)

    def test_compress_only_replaces_mp4_in_the_same_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            video_dir = tmp_dir / "saida"
            video_dir.mkdir()
            src = video_dir / "clip.mp4"
            self._create_sample_video(src, with_audio=True)

            cfg = ClipConfig(
                compress_input_dir=str(video_dir),
                compress_output_dir=str(video_dir),
                loudness_lufs=-14.0,
                compress_crf=24,
                compress_preset="ultrafast",
                overwrite=False,
            )
            exit_code = run_compress_batch(cfg)
            self.assertEqual(exit_code, 0)
            self.assertTrue(src.exists())
            self.assertGreater(src.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
