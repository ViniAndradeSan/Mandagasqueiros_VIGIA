# Validação da entrega

## Entrada ao vivo — 2026-12 (Windows, Python 3.14, torch CPU)

- **48 testes automatizados** passaram (1 warning inofensivo do Starlette); incluem a camada de fonte, o payload `sem_imagem` validado no contrato e `source_mode=camera`/`stale` na API.
- **Regressão em vídeo:** `frames.jsonl` byte a byte idêntico à linha de base em `ine.mp4` (`f99211c7…b5aa`) e `sintetico(1).mp4` FOV 75 (`771929ac…ea6d`); alertas iguais exceto o caminho do clipe. Apenas `fps_medio` variou por desempenho (6,0→6,4 e 4,5→4,6).
- **Fonte ao vivo simulada:** `ine.mp4` tratado como stream (`--fonte camera --max-frames 40`), sem rebobinar, 40 quadros com `timestamp_ms` monotônico e todos os payloads aceitos por `FrameTelemetry`.
- **API real:** Uvicorn + `scripts/simulate_api.py` concluíram sem erro (exit 0); execução `source_mode=camera` passou de `receiving` para `stale` após 5,2 s sem frame e `telemetry/latest.stale=True`.
- **Launcher:** `app_demo.py` instanciado e destruído sem erro, com seletor Arquivo/Câmera ou URL, calibração, resolução, fps e backend; campos persistem no config.
- **Pendente de hardware real:** webcam/USB, celular via RTSP/Wi-Fi, latência ponta a ponta, perda de stream por cabo/rede, clipes ao vivo e desempenho em GPU NVIDIA. Este ambiente não tem CUDA; a produção real deve ser revalidada na máquina NVIDIA.

Evidências: `validacao_fase2/` e `validacao_fase3/`; plano em `PLANO_ENTRADA_AO_VIVO.md`.

## Validação anterior (Linux, Python 3.13.5)

Ambiente: Linux, Python 3.13.5, OpenCV 4.13.0, tracker MIL (fallback por ausência de CSRT/KCF), FastAPI 0.128.2, Uvicorn 0.48.0, Pydantic 2.13.5. Windows e Python 3.11 ainda não executados neste ambiente. Ultralytics não instalado; não houve validação de inferência YOLO real.

- 33 testes automatizados passaram: os 28 anteriores mais cinco de publicação, retentativa idempotente, fila limitada, API offline e isolamento/disponibilidade de clipes.
- Uvicorn real e vídeo original `ine.mp4`: 8 frames com stub sem pessoas, telemetria e resumo aceitos, zero erros do publicador.
- Segundo ensaio com vídeo original e detecção controlada de pessoa virtual: 38 frames, alerta no frame 30, resposta HTTP de sucesso, clipe MP4 de 688.888 bytes retornado pela rota de evidência, métricas recebidas, execução encerrada, zero erros de publicação. Não é resultado de desempenho ou precisão YOLO.
- Benchmark separado com 30 alertas simulados HTTP localhost: mediana 1,066 ms; p95 2,233 ms; mínimo 0,940 ms; máximo 2,842 ms. Dados em `reports/benchmark-local.json`. Não mede latência ponta a ponta, rede móvel, inferência ou vibração; não usar como garantia industrial.
- Dashboard incluído; JS verificado sintaticamente. Não testado em dispositivo móvel real.

A validação final de YOLO/GPU no ambiente da equipe, calibração física, precisão/recall, operação em câmera ao vivo, latência ponta a ponta e recepção efetiva de alerta no celular continua necessária. A implementação é MVP de comunicação para vídeo e demonstração controlada, não certificação de segurança.
