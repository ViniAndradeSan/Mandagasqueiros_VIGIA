# Validação da entrega

Ambiente: Linux, Python 3.13.5, OpenCV 4.13.0, tracker MIL (fallback por ausência de CSRT/KCF), FastAPI 0.128.2, Uvicorn 0.48.0, Pydantic 2.13.5. Windows e Python 3.11 ainda não executados neste ambiente. Ultralytics não instalado; não houve validação de inferência YOLO real.

- 33 testes automatizados passaram: os 28 anteriores mais cinco de publicação, retentativa idempotente, fila limitada, API offline e isolamento/disponibilidade de clipes.
- Uvicorn real e vídeo original `ine.mp4`: 8 frames com stub sem pessoas, telemetria e resumo aceitos, zero erros do publicador.
- Segundo ensaio com vídeo original e detecção controlada de pessoa virtual: 38 frames, alerta no frame 30, resposta HTTP de sucesso, clipe MP4 de 688.888 bytes retornado pela rota de evidência, métricas recebidas, execução encerrada, zero erros de publicação. Não é resultado de desempenho ou precisão YOLO.
- Benchmark separado com 30 alertas simulados HTTP localhost: mediana 1,066 ms; p95 2,233 ms; mínimo 0,940 ms; máximo 2,842 ms. Dados em `reports/benchmark-local.json`. Não mede latência ponta a ponta, rede móvel, inferência ou vibração; não usar como garantia industrial.
- Dashboard incluído; JS verificado sintaticamente. Não testado em dispositivo móvel real.

A validação final de YOLO/GPU no ambiente da equipe, calibração física, precisão/recall, operação em câmera ao vivo, latência ponta a ponta e recepção efetiva de alerta no celular continua necessária. A implementação é MVP de comunicação para vídeo e demonstração controlada, não certificação de segurança.
