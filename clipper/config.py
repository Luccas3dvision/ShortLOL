"""Configuração e validação de parâmetros do conversor."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


VALID_PRESETS = {
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
}


def make_even(value: int) -> int:
    """Garante um número inteiro par >= 2 (exigido por codecs YUV420p)."""
    v = max(2, int(value))
    return v if v % 2 == 0 else v - 1


@dataclass
class ClipConfig:
    """Parâmetros de conversão para formato vertical (9:16)."""

    input_dir: str = "entrada"
    output_dir: str = "saida"
    processed_dir: str = ""
    width: int = 1080
    height: int = 1920
    zoom: float = 1.35
    vertical_zoom: float = 1.0
    blur_strength: float = 25.0
    bg_brightness: float = -0.08
    fps: int = 60
    crf: int = 20
    preset: str = "fast"
    overwrite: bool = False
    post_compress: bool = True
    compress_input_dir: str = "saida"
    compress_output_dir: str = "saida"
    loudness_lufs: float = -14.0
    compress_crf: int = 24
    compress_preset: str = "medium"

    def validate(self) -> None:
        """Valida valores e normaliza dimensões para números pares."""
        if self.width < 16 or self.height < 16:
            raise ValueError("width e height devem ser >= 16.")
        self.width = make_even(self.width)
        self.height = make_even(self.height)

        if self.zoom < 1.0:
            raise ValueError("zoom deve ser >= 1.0 (1.0 = tela inteira).")
        if self.vertical_zoom < 1.0:
            raise ValueError("vertical_zoom deve ser >= 1.0.")
        if self.blur_strength < 0:
            raise ValueError("blur_strength deve ser >= 0.")
        if not -1.0 <= self.bg_brightness <= 1.0:
            raise ValueError("bg_brightness deve estar entre -1.0 e 1.0.")
        if self.fps < 0:
            raise ValueError("fps deve ser >= 0 (0 = manter FPS original).")
        if not 0 <= self.crf <= 51:
            raise ValueError("crf deve estar entre 0 e 51.")
        if self.preset not in VALID_PRESETS:
            raise ValueError(
                f"preset inválido '{self.preset}'. Opções: {sorted(VALID_PRESETS)}"
            )
        if not -70.0 <= self.loudness_lufs <= -5.0:
            raise ValueError("loudness_lufs deve estar entre -70 e -5 LUFS.")
        if not 0 <= self.compress_crf <= 51:
            raise ValueError("compress_crf deve estar entre 0 e 51.")
        if self.compress_preset not in VALID_PRESETS:
            raise ValueError(
                f"Preset de compressão inválido '{self.compress_preset}'. Opções: {sorted(VALID_PRESETS)}"
            )


def load_config(config_path: Path | str | None = None, overrides: dict[str, Any] | None = None) -> ClipConfig:
    """Carrega configuração a partir de JSON (se existir) e aplica overrides."""
    data: dict[str, Any] = {}
    if config_path is not None:
        path = Path(config_path)
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError(f"Arquivo de configuração inválido: {path}")
            data.update(raw)

    valid_fields = set(ClipConfig.__dataclass_fields__.keys())
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    cfg = ClipConfig(**filtered)

    if overrides:
        for key, value in overrides.items():
            if value is not None and key in valid_fields:
                setattr(cfg, key, value)

    cfg.validate()
    return cfg
