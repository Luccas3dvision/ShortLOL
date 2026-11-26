# LoL Vertical Clipper

Programa em Python que transforma gravações de gameplay em vídeos verticais 9:16 para Reels, TikTok e YouTube Shorts. O programa também comprime os arquivos H.264 finais e normaliza o áudio para `-14 LUFS`.

## Estrutura das pastas

```text
entrada/               Vídeos originais usados como entrada
saida/                 Única pasta dos vídeos finais
processar.bat          Atalho para executar no Windows
main.py                Ponto de entrada do programa
config.json            Configurações editáveis
clipper/
  cli.py               Linha de comando e processamento em lote
  config.py            Leitura e validação da configuração
  video.py             Comandos e filtros do FFmpeg
tests/
  test_clipper.py      Testes de configuração e vídeo
```

## Como usar

### Fluxo completo

1. Coloque as gravações em `entrada/`.
2. Execute `processar.bat`.
3. Aguarde a conversão para 1080x1920.
4. Os arquivos serão automaticamente comprimidos e normalizados.
5. Os arquivos finais ficam substituindo os anteriores dentro de `saida/`.

Não será criada uma segunda pasta de saída. O programa usa `saida/` como entrada e destino da compressão.

Também é possível executar diretamente:

```powershell
.\.venv\Scripts\python.exe main.py
```

### Apenas comprimir MP4 existentes

```powershell
.\.venv\Scripts\python.exe main.py --compress-only
```

Este modo procura todos os `.mp4` dentro de `saida/`, comprime-os e substitui os arquivos originais nessa mesma pasta.

Para comprimir outra pasta:

```powershell
.\.venv\Scripts\python.exe main.py --compress-only --compress-input-dir "caminho\entrada" --compress-output-dir "caminho\saida"
```

## Explicação do código

### `main.py`

É o ponto de entrada da aplicação. Ele chama `clipper.cli.main()` e envia o código de saída do programa para o sistema operacional.

### `processar.bat`

O arquivo batch do Windows:

1. Entra na pasta do projeto.
2. Cria `.venv/` caso ainda não exista.
3. Instala os pacotes de `requirements.txt`.
4. Executa `main.py` com os argumentos recebidos.

### `clipper/config.py`

Contém `ClipConfig`, uma classe que reúne todas as opções do programa. `load_config()` lê `config.json`, aplica opções recebidas pela linha de comando e chama `validate()` para impedir valores inválidos.

`make_even()` ajusta resoluções para números pares, exigidos pelo formato de vídeo H.264 com `yuv420p`.

### `clipper/cli.py`

Responsável pela interface de terminal e pelo processamento em lote.

#### `parse_args()`

Lê os argumentos do usuário. Exemplos:

- `--input-dir`: altera a pasta de entrada.
- `--output-dir`: altera a pasta da conversão vertical.
- `--zoom`: altera o recorte central da gameplay.
- `--blur`: altera o desfoque do fundo.
- `--overwrite`: permite substituir vídeos já convertidos.
- `--compress-only`: executa somente a compressão.
- `--loudness`: altera o LUFS alvo da normalização.
- `--compress-crf`: altera a qualidade da compressão.
- `--compress-preset`: altera a velocidade da compressão.

#### `find_input_videos()`

Localiza os vídeos suportados em `entrada/`: MP4, MKV, MOV, AVI, WEBM, FLV, TS e M4V. Os resultados são ordenados pelo nome.

#### `run_batch()`

Processa os vídeos de entrada em sequência:

1. Cria as pastas configuradas.
2. Lista os arquivos encontrados.
3. Examina cada vídeo com FFmpeg.
4. Converte o arquivo para 1080x1920.
5. Salva um arquivo temporário.
6. Só substitui o arquivo final após o FFmpeg terminar sem erros.

Ao terminar, chama `run_compress_batch()` automaticamente quando `post_compress` é verdadeiro.

#### `run_compress_batch()`

Procura todos os `.mp4` da pasta configurada. Para cada arquivo:

1. Monta o comando de compressão.
2. Executa o FFmpeg.
3. Mostra o progresso no terminal.
4. Salva o resultado temporariamente.
5. Substitui o MP4 anterior pelo comprimido.

Quando entrada e destino são a mesma pasta, o arquivo é comprimido no lugar. Se forem pastas diferentes, arquivos já existentes no destino são pulados por padrão.

### `clipper/video.py`

Contém a integração direta com o FFmpeg.

#### `get_ffmpeg_path()`

Procura o FFmpeg embutido do pacote `imageio-ffmpeg` e, depois, um executável do sistema.

#### `probe_video()`

Executa uma inspeção do arquivo para obter largura, altura, duração e existência de áudio.

#### `compute_layout()`

Calcula o recorte central da gameplay e suas dimensões. Os valores são ajustados para caber no quadro vertical sem ultrapassar 1080x1920.

#### `build_filter_complex()`

Cria o filtro visual do modo vertical:

1. Divide o vídeo em duas versões.
2. Amplia uma versão para preencher o fundo.
3. Aplica blur e escurecimento ao fundo.
4. Aplica zoom e crop à gameplay principal.
5. Escala a gameplay para caber no quadro.
6. Coloca a gameplay sobre o fundo.

#### `convert_video()`

Executa a conversão vertical. O vídeo usa H.264, `yuv420p` e o preset/CRF configurados. O áudio original é codificado em AAC.

O nome temporário é criado com `.tmp` e substituído pelo arquivo final somente após a conclusão correta.

#### `build_compress_command()`

Monta o comando de compressão final:

- Vídeo: H.264 em `yuv420p`.
- Compressão: CRF definido em `compress_crf`.
- Velocidade: preset definido em `compress_preset`.
- Compatibilidade web: `+faststart`.
- Áudio: AAC de 192 kbps.
- Loudness: filtro `loudnorm` configurado para o valor de `loudness_lufs`.

#### `compress_video()`

Executa a compressão em lote de um único arquivo. Ela cria um `.tmp.mp4`, acompanha o progresso e substitui o arquivo original somente após o FFmpeg finalizar.

## Configuração de `config.json`

| Opção | Padrão | O que faz |
|---|---|---|
| `input_dir` | `"entrada"` | Pasta dos vídeos originais |
| `output_dir` | `"saida"` | Pasta da conversão vertical |
| `processed_dir` | `""` | Se preenchida, move os originais após a conversão |
| `width` | `1080` | Largura final |
| `height` | `1920` | Altura final |
| `zoom` | `1.35` | Recorte horizontal da gameplay |
| `vertical_zoom` | `1.0` | Recorte vertical da gameplay |
| `blur_strength` | `25` | Intensidade do fundo blur |
| `bg_brightness` | `-0.08` | Escurecimento do fundo |
| `fps` | `60` | FPS final; `0` mantém o FPS original |
| `crf` | `20` | Qualidade da conversão vertical |
| `preset` | `"fast"` | Velocidade da conversão vertical |
| `overwrite` | `false` | Reprocessa arquivos existentes |
| `post_compress` | `true` | Executa a compressão após a conversão |
| `compress_input_dir` | `"saida"` | Pasta dos MP4 a comprimir |
| `compress_output_dir` | `"saida"` | Pasta destino da compressão |
| `loudness_lufs` | `-14` | Volume médio alvo do áudio |
| `compress_crf` | `24` | Qualidade da compressão final |
| `compress_preset` | `"medium"` | Velocidade da compressão final |

Valores maiores de CRF produzem arquivos menores, porém com menor qualidade. Valores menores preservam mais detalhes e geram arquivos maiores.

## Comandos úteis

```powershell
# Converter sem zoom
.\.venv\Scripts\python.exe main.py --zoom 1.0

# Converter com zoom maior
.\.venv\Scripts\python.exe main.py --zoom 1.5 --blur 35

# Reprocessar arquivos já presentes em saida/
.\.venv\Scripts\python.exe main.py --overwrite

# Comprimir os arquivos em saida/ sem conversão vertical
.\.venv\Scripts\python.exe main.py --compress-only

# Usar outro alvo de loudness
.\.venv\Scripts\python.exe main.py --compress-only --loudness -16

# Desativar compressão após a conversão vertical
.\.venv\Scripts\python.exe main.py --no-post-compress
```

## Testes

Os testes estão em `tests/test_clipper.py`. Eles verificam:

- Leitura e validação do `config.json`.
- Cálculo do layout vertical.
- Montagem dos filtros de fundo e gameplay.
- Construção do filtro de áudio.
- Conversão de vídeo com áudio.
- Conversão de vídeo sem áudio.
- Pulagem de arquivo existente.
- Compressão substituindo um MP4 dentro da mesma pasta.

Para executar:

```powershell
python -m unittest tests/test_clipper.py
```
