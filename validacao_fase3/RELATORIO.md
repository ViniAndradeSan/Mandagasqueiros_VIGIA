# Validação Fase 3 — API e dashboard com câmera

Data: 2026-12-01  
Branch: `feat/entrada-ao-vivo`

## Contrato

- `SourceMode.CAMERA` já existe em `app/schemas/runs.py`; nenhum contrato foi alterado.
- `engine/pipeline.py` deriva o modo real da fonte: `source_mode="camera" if fonte.ao_vivo else "video"`.
- Dashboard (`app/static/index.html`) já exibe `source_mode` e trata `stale`/`receiving`/`waiting`/`finished`; o teste real confirma o cenário de câmera.

## Testes automatizados

```powershell
python -m pytest -q
# 48 passed, 1 warning
```

Novo teste em `tests/test_state_api.py`:
- `camera` é aceito como `source_mode`;
- execução começa `waiting`, vai para `receiving` com telemetria e vira `stale` após 5 s sem frame;
- `telemetry/latest.stale == True` e `status.run.source_mode == "camera"`.

## Smoke HTTP real

Uvicorn em `127.0.0.1:8021` + `scripts/simulate_api.py`:

```text
POST runs: 201
POST telemetry: 200
POST alerts: 201 / 200 (idempotente, mesmo event_id)
POST metrics: 200
GET status/telemetry/latest/alerts/metrics: 200
POST runs/{id}/finish: 200
simulate_api exit: 0
```

Execução `source_mode=camera` via HTTP:

```text
imediato: receiving | source_mode: camera
apos 5.2s: stale | latest.stale: True
FASE3_API_OK
```

## Observações

- Nenhuma alteração de contrato HTTP foi necessária.
- Sem push realizado.