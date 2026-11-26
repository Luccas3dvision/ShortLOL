"""Interface de linha de comando para conversão em lote da pasta de entrada."""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from .config import ClipConfig, load_config
from .video import (
    VIDEO_EXTENSIONS,
    compress_video,
    convert_video,
    get_ffmpeg_path,
)


def find_input_videos(input_dir: Path) -> list[Path]:
    """Lista vídeos suportados na pasta de entrada em ordem alfabética."""
    if not input_dir.exists():
        return []
    files = [
        p
        for p in sorted(input_dir.iterdir(), key=lambda item: item.name.lower())
        if p.is_file()
        and p.suffix.lower() in VIDEO_EXTENSIONS
        and not p.stem.endswith(".tmp")
    ]
    return files


def _render_progress(index: int, total: int, name: str, pct: float) -> None:
    bar_width = 24
    filled = int(bar_width * (pct / 100.0))
    bar = "#" * filled + "-" * (bar_width - filled)
    sys.stdout.write(f"\r[{index}/{total}] {name}: [{bar}] {pct:5.1f}%")
    sys.stdout.flush()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Converte gameplays para formato vertical 9:16 (Reels/TikTok/Shorts) com blur no fundo."
    )
    parser.add_argument("--config", default="config.json", help="Caminho do arquivo config.json")
    parser.add_argument("--input-dir", help="Sobrescreve a pasta de entrada")
    parser.add_argument("--output-dir", help="Sobrescreve a pasta de saída")
    parser.add_argument("--zoom", type=float, help="Zoom horizontal no centro (ex: 1.0 = inteiro, 1.35 = destaque)")
    parser.add_argument("--vertical-zoom", type=float, help="Zoom vertical no centro (padrão: 1.0)")
    parser.add_argument("--blur", type=float, dest="blur_strength", help="Intensidade do blur no fundo")
    parser.add_argument("--fps", type=int, help="FPS de saída (0 = manter original)")
    parser.add_argument("--preset", help="Preset x264 (ultrafast, fast, medium, slow...)")
    parser.add_argument("--overwrite", action="store_true", default=None, help="Sobrescreve arquivos já convertidos")
    parser.add_argument("--compress-only", action="store_true", help="Comprime MP4s sem fazer a conversão vertical")
    parser.add_argument("--compress-input-dir", help="Pasta dos MP4 para comprimir")
    parser.add_argument("--compress-output-dir", help="Pasta para salvar os MP4 comprimidos")
    parser.add_argument("--loudness", type=float, dest="loudness_lufs", help="Loudness alvo em LUFS (padrão: -14)")
    parser.add_argument("--compress-crf", type=int, help="CRF da compressão (padrão: 24)")
    parser.add_argument("--compress-preset", help="Preset da compressão (padrão: medium)")
    parser.add_argument("--no-post-compress", action="store_true", help="Não comprimir os vídeos após a conversão")
    return parser.parse_args(argv)


def run_compress_batch(config: ClipConfig) -> int:
    """Comprime todos os MP4 de uma pasta e normaliza o áudio."""
    input_dir = Path(config.compress_input_dir)
    output_dir = Path(config.compress_output_dir)
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    videos = [
        path
        for path in sorted(input_dir.iterdir(), key=lambda item: item.name.lower())
        if path.is_file() and path.suffix.lower() == ".mp4"
    ]
    if not videos:
        print(f"Nenhum MP4 encontrado na pasta '{input_dir.resolve()}'.")
        return 0

    ffmpeg_path = get_ffmpeg_path()
    converted = 0
    skipped = 0
    failed = 0

    print(
        f"Comprimindo {len(videos)} MP4(s) | Destino: {output_dir.resolve()} | "
        f"Áudio: {config.loudness_lufs:.1f} LUFS"
    )

    for idx, video_path in enumerate(videos, start=1):
        out_path = output_dir / video_path.name
        same_directory = input_dir.resolve() == output_dir.resolve()
        if out_path.exists() and not config.overwrite and not same_directory:
            print(f"[{idx}/{len(videos)}] Pulando '{video_path.name}' (já existe)")
            skipped += 1
            continue

        start_time = time.monotonic()
        _render_progress(idx, len(videos), video_path.name, 0.0)
        try:
            compress_video(
                input_path=video_path,
                output_path=out_path,
                config=config,
                ffmpeg_path=ffmpeg_path,
                progress_callback=lambda pct, i=idx, n=video_path.name: _render_progress(i, len(videos), n, pct),
            )
            elapsed = time.monotonic() - start_time
            sys.stdout.write(
                f"\r[{idx}/{len(videos)}] {video_path.name}: comprimido em {elapsed:.1f}s -> {out_path.name}        \n"
            )
            sys.stdout.flush()
            converted += 1
        except Exception as exc:
            sys.stdout.write("\n")
            print(f"[ERRO] Falha ao comprimir '{video_path.name}': {exc}", file=sys.stderr)
            failed += 1

    print(f"\nResumo da compressão: {converted} comprimido(s), {skipped} pulado(s), {failed} erro(s).")
    return 1 if failed > 0 else 0


def run_batch(config: ClipConfig) -> int:
    """Executa a conversão em lote de todos os vídeos em `config.input_dir`."""
    input_dir = Path(config.input_dir)
    output_dir = Path(config.output_dir)
    processed_dir = Path(config.processed_dir) if config.processed_dir else None

    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    if processed_dir is not None:
        processed_dir.mkdir(parents=True, exist_ok=True)

    videos = find_input_videos(input_dir)
    if not videos:
        print(f"Nenhum vídeo encontrado na pasta '{input_dir.resolve()}'.")
        print(f"Coloque suas gravações ({', '.join(sorted(VIDEO_EXTENSIONS))}) lá e rode novamente.")
        return 0

    ffmpeg_path = get_ffmpeg_path()
    print(
        f"Encontrados {len(videos)} vídeo(s) | Saída: {config.width}x{config.height} | "
        f"Zoom: {config.zoom}x | Blur: {config.blur_strength}"
    )

    converted = 0
    skipped = 0
    failed = 0

    for idx, video_path in enumerate(videos, start=1):
        out_path = output_dir / f"{video_path.stem}_shorts.mp4"
        if out_path.exists() and not config.overwrite:
            print(f"[{idx}/{len(videos)}] Pulando '{video_path.name}' (já existe em {out_path.name})")
            skipped += 1
            continue

        start_time = time.monotonic()
        _render_progress(idx, len(videos), video_path.name, 0.0)
        try:
            convert_video(
                input_path=video_path,
                output_path=out_path,
                config=config,
                ffmpeg_path=ffmpeg_path,
                progress_callback=lambda pct, i=idx, n=video_path.name: _render_progress(i, len(videos), n, pct),
            )
            elapsed = time.monotonic() - start_time
            sys.stdout.write(
                f"\r[{idx}/{len(videos)}] {video_path.name}: concluído em {elapsed:.1f}s -> {out_path.name}        \n"
            )
            sys.stdout.flush()
            converted += 1

            if processed_dir is not None:
                dest = processed_dir / video_path.name
                shutil.move(str(video_path), str(dest))
        except Exception as exc:
            sys.stdout.write("\n")
            print(f"[ERRO] Falha em '{video_path.name}': {exc}", file=sys.stderr)
            failed += 1

    print(f"\nResumo: {converted} convertido(s), {skipped} pulado(s), {failed} erro(s).")
    return 1 if failed > 0 else 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    overrides = {
        "input_dir": args.input_dir,
        "output_dir": args.output_dir,
        "zoom": args.zoom,
        "vertical_zoom": args.vertical_zoom,
        "blur_strength": args.blur_strength,
        "fps": args.fps,
        "preset": args.preset,
        "overwrite": args.overwrite,
        "compress_input_dir": args.compress_input_dir,
        "compress_output_dir": args.compress_output_dir,
        "loudness_lufs": args.loudness_lufs,
        "compress_crf": args.compress_crf,
        "compress_preset": args.compress_preset,
    }
    if args.no_post_compress:
        overrides["post_compress"] = False

    config = load_config(args.config, overrides=overrides)
    if args.compress_only:
        if args.compress_input_dir is None:
            config.compress_input_dir = "saida"
        return run_compress_batch(config)

    exit_code = run_batch(config)
    if exit_code == 0 and config.post_compress:
        exit_code = run_compress_batch(config)
    return exit_code
