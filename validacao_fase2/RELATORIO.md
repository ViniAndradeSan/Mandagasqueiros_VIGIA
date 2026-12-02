# Validação Fase 2 — Integração da camada de fonte no pipeline

Data: 2026-12-01  
Branch: `feat/entrada-ao-vivo`

## Escopo

- `engine/source.py` integrado a `engine/pipeline.py`.
- CLI: `--fonte {auto,arquivo,camera}`, `--calib-nome`, `--resolucao`, `--fps-alvo`, `--timeout-sem-imagem`, `--backend-camera`.
- `abrir_fonte`/`abrir`/`fps`/`rebobinar`/`fechar` substituem `cv2.VideoCapture` direto.
- Modo arquivo: `t = frame_id/fps`, rebobina após calibração, termina em EOF. **Fluxo idêntico à baseline**.
- Modo ao vivo: calibra no quadro atual sem rebobinar; `t` monotônico da fonte; sem_imagem não calcula risco, não zera alertas, envia telemetria `indeterminate/unavailable` e loga com rate limit; loop só termina por Q/Ctrl+C/`--max-frames`.
- `GestorEvidencias.ajustar_fps()` para ajustar buffer/fps medido em câmera.
- Helpers testáveis: `nome_calibracao` em `engine/source.py`, `payload_sem_imagem` em `engine/telemetry.py`.

## Testes automatizados

```powershell
python -m pytest -q
# 47 passed, 1 warning
```

Novos testes:
- `tests/test_source.py`: `nome_calibracao` preserva stem de arquivo, gera nome seguro para câmera/URL, aceita nome customizado.
- `tests/test_telemetry.py`: `payload_sem_imagem` valida contra `app.schemas.telemetry.FrameTelemetry`.

## Regressão byte a byte (modo arquivo)

Comandos (mesma baseline, saída diferente):

```powershell
Copy-Item baseline_fase0\ine\ine_calib.json baseline_fase2\ine\ine_calib.json -Force
python demo_integrada_v3.py --video ine.mp4 --headless --reusar-calib --dump --saida "baseline_fase2/ine" --device cpu

Copy-Item "baseline_fase0\sint75\sintetico(1)_calib.json" "baseline_fase2\sint75\sintetico(1)_calib.json" -Force
python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump --saida "baseline_fase2/sint75" --fov 75 --fov-confirmado --device cpu
```

| Caso | `frames.jsonl` | `alertas.json` sem caminho de clipe | Diff `resumo.json` |
|---|---:|---:|---|
| ine.mp4 | **idêntico** (`f99211c7…b5aa`) | igual | `fps_medio`: 6.0 -> 6.4 |
| sintetico(1).mp4 FOV 75 | **idêntico** (`771929ac…ea6d`) | igual | `fps_medio`: 4.5 -> 4.6 |

Diferenças de `fps_medio` são variação de performance de execução, não de saída de detecção/risco/telemetria.

## Validação do caminho ao vivo (simulado)

Arquivo tratado como stream com `--fonte camera`, sem rebobinar, timestamp monotônico:

```powershell
Copy-Item baseline_fase0\ine\ine_calib.json validacao_fase2_live\camera_ine.mp4_calib.json -Force
python demo_integrada_v3.py --video ine.mp4 --fonte camera --headless --reusar-calib --dump --saida "validacao_fase2_live" --max-frames 40 --device cpu
```

Resultado:
- `EXIT=0`, 40 linhas em `frames.jsonl`.
- Todos os payloads válidos em `FrameTelemetry`.
- `frame_id`: 0..39, monotônico.
- `timestamp_ms`: monotônico (223..17807 ms), vindo do relógio real/monotônico da fonte ao vivo.
- Artefatos compactos em `validacao_fase2/live/`.

## Observações

- O teste real com câmera/RTSP (latência, reconexão, unplug, iluminação) fica para validação operacional/hardware (Fase 5/manual).
- Sem push realizado.