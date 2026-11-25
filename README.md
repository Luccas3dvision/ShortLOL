# LoL Vertical Clipper (Reels / TikTok / YouTube Shorts)

Conversor automático em Python que transforma gravações de gameplay (16:9) para o formato vertical **1080x1920 (9:16)** com a gameplay centralizada e **fundo com efeito blur**.

## Como usar

1. Coloque seus vídeos gravados dentro da pasta **`entrada/`** (`.mp4`, `.mkv`, `.mov`, `.avi`, `.webm`, etc.).
2. Dê dois cliques em **`processar.bat`** (ou rode `.\.venv\Scripts\python.exe main.py` no terminal).
3. Pegue os vídeos prontos na pasta **`saida/`** (`*_shorts.mp4`).

## Configurações (`config.json`)

| Opção | Padrão | O que faz |
|---|---|---|
| `input_dir` | `"entrada"` | Pasta onde você coloca as gravações |
| `output_dir` | `"saida"` | Pasta onde os vídeos convertidos são salvos |
| `processed_dir` | `""` | Se preenchido (ex: `"processados"`), move o original após converter |
| `width` / `height` | `1080` / `1920` | Resolução final (9:16 Full HD vertical) |
| `zoom` | `1.35` | `1.0` = tela inteira (16:9); `1.35` = aproxima o centro cortando as laterais; `1.77` = quadrado 1:1 |
| `vertical_zoom` | `1.0` | Zoom vertical adicional (`1.0` mantém a altura inteira) |
| `blur_strength` | `25` | Intensidade do desfoque no fundo (`0` desativa o blur) |
| `bg_brightness` | `-0.08` | Escurece levemente o fundo para destacar a gameplay |
| `fps` | `60` | FPS de saída (`0` mantém o FPS original do vídeo) |
| `crf` | `20` | Qualidade do vídeo (`18` = quase sem perda, `23` = menor tamanho) |
| `preset` | `"fast"` | Velocidade de renderização (`ultrafast`, `fast`, `medium`, `slow`) |
| `overwrite` | `false` | `true` reprocessa vídeos que já estão na pasta `saida/` |

## Exemplos via terminal

```powershell
# Converter com tela inteira (sem corte lateral)
.\.venv\Scripts\python.exe main.py --zoom 1.0

# Converter com mais zoom no centro e blur mais forte
.\.venv\Scripts\python.exe main.py --zoom 1.5 --blur 35

# Sobrescrever vídeos já convertidos
.\.venv\Scripts\python.exe main.py --overwrite
```
