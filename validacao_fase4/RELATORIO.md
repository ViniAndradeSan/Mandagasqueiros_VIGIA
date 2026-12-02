# Validação Fase 4 — Launcher e documentação

Data: 2026-12-01  
Branch: `feat/entrada-ao-vivo`

## Launcher `app_demo.py`

- Novo seletor **Fonte**: `Arquivo` / `Câmera ou URL`.
- Campo único para vídeo, índice (`0`, `1`) ou URL (`rtsp://`, `http://`).
- Campos de câmera: calibração (`--calib-nome`), resolução (`--resolucao`), fps alvo (`--fps-alvo`) e backend (`--backend-camera`).
- Config persistida em `app_demo_config.json`; configs antigas continuam válidas (fonte assume `Arquivo`).
- `Escolher…` volta a fonte para `Arquivo`; `GeoCalib` no launcher continua restrito a arquivo de vídeo (em câmera o motor calibra no primeiro quadro).
- A checagem de calibração existente usa o mesmo `nome_calibracao` do motor, então o launcher e o pipeline apontam para o mesmo `saida/<nome>_calib.json`.
- `preset_sintetico` força fonte `Arquivo`.

### Teste de montagem do comando (sem abrir vídeo)

App instanciado com `withdraw()`, `subprocess.Popen` substituído por dublê, `SAIDA`/`CONFIG` em pasta temporária.

Câmera/URL:

```text
--video rtsp://192.168.0.20:8554/live --fonte camera
--calib-nome celular-hotel --resolucao 1280x720
--fps-alvo 30.0 --backend-camera dshow
```

Arquivo:

```text
--video ine.mp4 --fonte arquivo
(sem --calib-nome / --resolucao / --fps-alvo / --backend-camera)
```

Resultado: `LAUNCHER_CMD_OK`.

## `iniciar-demo-api.bat`

- Sem argumentos: fluxo antigo (`sintetico(1).mp4`, cópia de calibração, `--device` automático).
- Com argumentos: `iniciar-demo-api.bat <índice|URL> [nome-calib]` executa `--fonte camera`, `--calib-nome`, `--reusar-calib`, mesma pasta `saida/demo-api`.
- Exemplos documentados no próprio `.bat` e no `README-API.md`.

## Documentação

- `README-API.md`: nova seção “Câmera ao vivo (USB ou rede)”, exemplos USB/RTSP/headless, `source_mode=camera`, `stale` e `sem_imagem`; módulos `engine/source.py` e `engine/telemetry.py`.
- `VALIDACAO.md`: seção de entrada ao vivo (2026-12) com regressão byte a byte, 48 testes, API e launcher; pendências de hardware real/GPU registradas.

## Testes

```powershell
python -m pytest -q
# 48 passed, 1 warning
```

Sem push realizado.