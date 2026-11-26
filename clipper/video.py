"""Processamento de vídeo com FFmpeg: probe, filtros 9:16 com blur e render."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .config import ClipConfig, make_even

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".ts", ".m4v"}

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO_STREAM_RE = re.compile(r"Stream\s+#\d+:\d+.*?Video:.*?,\s*(\d{2,5})x(\d{2,5})")
_AUDIO_STREAM_RE = re.compile(r"Stream\s+#\d+:\d+.*?Audio:")


@dataclass(frozen=True)
class VideoInfo:
    """Metadados essenciais extraídos do vídeo de entrada."""

    width: int
    height: int
    duration_seconds: float
    has_audio: bool


@dataclass(frozen=True)
class LayoutGeometry:
    """Dimensões calculadas para crop e posicionamento do vídeo principal."""

    crop_w: int
    crop_h: int
    crop_x: int
    crop_y: int
    fg_w: int
    fg_h: int
    overlay_x: int
    overlay_y: int


def get_ffmpeg_path() -> str:
    """Retorna o executável FFmpeg (prefere imageio-ffmpeg embutido, fallback para PATH)."""
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except ImportError:
        pass

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    raise RuntimeError(
        "FFmpeg não encontrado. Instale as dependências com: pip install imageio-ffmpeg"
    )


def probe_video(ffmpeg_path: str, input_path: Path) -> VideoInfo:
    """Inspeciona resolução, duração e presença de áudio usando `ffmpeg -i`."""
    proc = subprocess.run(
        [ffmpeg_path, "-hide_banner", "-i", str(input_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    stderr = proc.stderr or ""

    video_match = _VIDEO_STREAM_RE.search(stderr)
    if not video_match:
        raise RuntimeError(f"Não foi possível identificar stream de vídeo em: {input_path}")

    width = int(video_match.group(1))
    height = int(video_match.group(2))

    duration = 0.0
    dur_match = _DURATION_RE.search(stderr)
    if dur_match:
        hours, mins, secs = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
        duration = hours * 3600 + mins * 60 + secs

    has_audio = bool(_AUDIO_STREAM_RE.search(stderr))
    return VideoInfo(width=width, height=height, duration_seconds=duration, has_audio=has_audio)


def compute_layout(src_w: int, src_h: int, config: ClipConfig) -> LayoutGeometry:
    """Calcula exatamente o crop central e a escala do gameplay dentro do frame 9:16."""
    crop_w = min(src_w, make_even(round(src_w / config.zoom)))
    crop_h = min(src_h, make_even(round(src_h / config.vertical_zoom)))
    # Garante dimensões pares mesmo se src_w/src_h forem ímpares
    if crop_w % 2 != 0:
        crop_w = max(2, crop_w - 1)
    if crop_h % 2 != 0:
        crop_h = max(2, crop_h - 1)

    crop_x = max(0, (src_w - crop_w) // 2)
    crop_y = max(0, (src_h - crop_h) // 2)

    scale_factor = min(config.width / crop_w, config.height / crop_h)
    fg_w = min(config.width, make_even(round(crop_w * scale_factor)))
    fg_h = min(config.height, make_even(round(crop_h * scale_factor)))

    overlay_x = (config.width - fg_w) // 2
    overlay_y = (config.height - fg_h) // 2

    return LayoutGeometry(
        crop_w=crop_w,
        crop_h=crop_h,
        crop_x=crop_x,
        crop_y=crop_y,
        fg_w=fg_w,
        fg_h=fg_h,
        overlay_x=overlay_x,
        overlay_y=overlay_y,
    )


def build_filter_complex(info: VideoInfo, config: ClipConfig) -> str:
    """Monta o grafo de filtros FFmpeg: fundo blur 9:16 + gameplay centralizada."""
    geom = compute_layout(info.width, info.height, config)
    out_w, out_h = config.width, config.height

    # Reduzimos 4x antes do gblur e ampliamos de volta: ~10x mais rápido e blur mais suave
    blur_w = make_even(max(64, out_w // 4))
    blur_h = make_even(max(64, out_h // 4))

    bg_steps = [
        f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase",
        f"crop={out_w}:{out_h}",
    ]
    if config.blur_strength > 0:
        sigma = max(1.0, config.blur_strength / 3.0)
        bg_steps.append(f"scale={blur_w}:{blur_h}:flags=bilinear")
        bg_steps.append(f"gblur=sigma={sigma:.2f}")
        bg_steps.append(f"scale={out_w}:{out_h}:flags=bilinear")

    if abs(config.bg_brightness) > 1e-4:
        bg_steps.append(f"eq=brightness={config.bg_brightness:.3f}")

    bg_steps.append("setsar=1")
    bg_chain = ",".join(bg_steps)

    fg_chain = (
        f"crop={geom.crop_w}:{geom.crop_h}:{geom.crop_x}:{geom.crop_y},"
        f"scale={geom.fg_w}:{geom.fg_h}:flags=lanczos,"
        f"setsar=1"
    )

    return (
        f"[0:v]split=2[bg_src][fg_src];"
        f"[bg_src]{bg_chain}[bg];"
        f"[fg_src]{fg_chain}[fg];"
        f"[bg][fg]overlay={geom.overlay_x}:{geom.overlay_y}:format=auto[vout]"
    )


def build_ffmpeg_command(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    info: VideoInfo,
    config: ClipConfig,
) -> list[str]:
    """Constrói a linha de comando completa do FFmpeg para renderização."""
    filter_complex = build_filter_complex(info, config)

    cmd = [
        ffmpeg_path,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
    ]

    if info.has_audio:
        cmd.extend(["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")

    cmd.extend([
        "-c:v",
        "libx264",
        "-preset",
        config.preset,
        "-crf",
        str(config.crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ])

    if config.fps > 0:
        cmd.extend(["-r", str(config.fps)])

    cmd.extend(["-progress", "pipe:1", "-nostats", str(output_path)])
    return cmd


def convert_video(
    input_path: Path,
    output_path: Path,
    config: ClipConfig,
    ffmpeg_path: str | None = None,
    progress_callback: Callable[[float], None] | None = None,
) -> VideoInfo:
    """Converte um vídeo para 9:16 com fundo blur, escrevendo em arquivo temporário antes."""
    exe = ffmpeg_path or get_ffmpeg_path()
    info = probe_video(exe, input_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f"{output_path.stem}.tmp{output_path.suffix}")
    if tmp_path.exists():
        tmp_path.unlink()

    cmd = build_ffmpeg_command(exe, input_path, tmp_path, info, config)

    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as proc:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("out_time_us=") and info.duration_seconds > 0 and progress_callback:
                    raw_us = line.split("=", 1)[1]
                    if raw_us.isdigit():
                        elapsed = int(raw_us) / 1_000_000.0
                        pct = min(99.9, max(0.0, (elapsed / info.duration_seconds) * 100.0))
                        progress_callback(pct)
                elif line == "progress=end" and progress_callback:
                    progress_callback(100.0)

            stderr_output = proc.stderr.read() if proc.stderr else ""
            return_code = proc.wait()
            if return_code != 0:
                raise RuntimeError(
                    f"FFmpeg falhou ao converter '{input_path.name}' (código {return_code}): {stderr_output.strip()}"
                )

            tmp_path.replace(output_path)
            return info
        except Exception:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if tmp_path.exists():
                tmp_path.unlink()
            raise


def build_compress_command(
    ffmpeg_path: str,
    input_path: Path,
    output_path: Path,
    info: VideoInfo,
    config: ClipConfig,
) -> list[str]:
    """Constrói a linha de comando para comprimir MP4 e normalizar o áudio."""
    cmd = [
        ffmpeg_path,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-map",
        "0:v:0",
        "-c:v",
        "libx264",
        "-preset",
        config.compress_preset,
        "-crf",
        str(config.compress_crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]

    if info.has_audio:
        cmd.extend([
            "-map",
            "0:a:0",
            "-af",
            f"loudnorm=I={config.loudness_lufs:.1f}:TP=-1.0:LRA=11",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ])
    else:
        cmd.append("-an")

    cmd.extend(["-progress", "pipe:1", "-nostats", str(output_path)])
    return cmd


def compress_video(
    input_path: Path,
    output_path: Path,
    config: ClipConfig,
    ffmpeg_path: str | None = None,
    progress_callback: Callable[[float], None] | None = None,
) -> VideoInfo:
    """Comprime um MP4 em H.264 e aplica normalização de áudio de -14 LUFS."""
    exe = ffmpeg_path or get_ffmpeg_path()
    info = probe_video(exe, input_path)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_name(f"{output_path.stem}.tmp{output_path.suffix}")
    if tmp_path.exists():
        tmp_path.unlink()

    cmd = build_compress_command(exe, input_path, tmp_path, info, config)

    with subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as proc:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("out_time_us=") and info.duration_seconds > 0 and progress_callback:
                    raw_us = line.split("=", 1)[1]
                    if raw_us.isdigit():
                        elapsed = int(raw_us) / 1_000_000.0
                        pct = min(99.9, max(0.0, (elapsed / info.duration_seconds) * 100.0))
                        progress_callback(pct)
                elif line == "progress=end" and progress_callback:
                    progress_callback(100.0)

            stderr_output = proc.stderr.read() if proc.stderr else ""
            return_code = proc.wait()
            if return_code != 0:
                raise RuntimeError(
                    f"FFmpeg falhou ao comprimir '{input_path.name}' (código {return_code}): {stderr_output.strip()}"
                )

            tmp_path.replace(output_path)
            return info
        except Exception:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            if tmp_path.exists():
                tmp_path.unlink()
            raise
