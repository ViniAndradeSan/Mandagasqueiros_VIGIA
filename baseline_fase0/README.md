# Linha de base — Fase 0 (entrada ao vivo)

Data: 01/12/2026
Branch: `feat/entrada-ao-vivo`
Objetivo: congelar o comportamento do modo vídeo (arquivo) **antes** da camada de fonte, para comparar a regressão nas Fases 2 e 5.

## Ambiente

- Python 3.14.3, `opencv-python` 5.1.0, `torch` 2.12.1 **CPU** (sem CUDA), `ultralytics` com `yolo26n.pt`.
- Dependências da API instaladas com `python -m pip install -r requirements-api-dev.txt`.

## Testes

```powershell
python -m pytest -q
```

Resultado: **33 passed** (arquivo `pytest.txt`).

## Comandos executados

Os comandos são os mesmos documentados em `relatorio_correcoes.md` (L84-91), variando apenas `--saida`:

```powershell
python demo_integrada_v3.py --video ine.mp4 --headless --reusar-calib --dump `
  --saida baseline_fase0/ine --device cpu

python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump `
  --saida baseline_fase0/sint75 --fov 75 --fov-confirmado --device cpu
```

## Calibrações

As calibrações foram copiadas das execuções que originaram esta linha de base (o `pipeline.py` procura `--saida/<stem>_calib.json`):

| Diretório | Origem da calibração |
|---|---|
| `ine/ine_calib.json` | `saida_nova_ine/ine_calib.json` (FOV 70 manual, largura 1,5 m) |
| `sint75/sintetico(1)_calib.json` | `saida_nova_sint75/sintetico(1)_calib.json` (sem `lente`, para o `--fov 75` valer; largura 0,6 m) |

## Resultado de referência (execução anterior equivalente)

`ine.mp4` (`saida_nova_ine/resumo.json`):

| Campo | Valor |
|---|---|
| frames | 903 |
| alertas_criticos | 0 |
| fps_medio | 6,5 |
| angulo_max_observado_deg | 11,4 |
| escala_px_por_m | 25,8 |
| largura_carga_m | 1,5 |

`sintetico(1).mp4` com FOV 75 confirmado (`saida_nova_sint75/resumo.json`):

| Campo | Valor |
|---|---|
| frames | 960 |
| alertas_criticos | 1 |
| fps_medio | 5,2 |
| angulo_max_observado_deg | 8,2 |
| escala_px_por_m | 105,1 |
| largura_carga_m | 0,6 |

Critério de regressão: `frames`, `alertas_criticos`, `pct_indeterminado`, `pct_aproximado`, `angulo_max_observado_deg`, `escala_px_por_m`, `largura_carga_m`, blocos `profundidade`/`fov`/`zona_conservadora` idênticos. `fps_medio` pode variar (é medida de hardware), mas deve ficar na mesma faixa.

## Resultado desta execução (01/12/2026)

| Diretório | frames | alertas | fps_medio | SHA-256 do `frames.jsonl` |
|---|---|---|---|---|
| `ine/` | 903 | 0 | 6,0 | `f99211c7b3b59040693a5ab030dfa26ef0e17899299b754359e59634c706b5aa` |
| `sint75/` | 960 | 1 | 4,5 | `771929ac2c5af0402a40305bbb5b0aa9f63ba4fe1f2c843ea6f889c2bca4ea6d` |

Comparação com as execuções de referência (`saida_nova_ine/` e `saida_nova_sint75/`):

- `frames.jsonl`: **byte a byte idêntico** nos dois vídeos.
- `resumo.json`: única diferença é `fps_medio` (6,0 vs 6,5 e 4,5 vs 5,2 — variação de hardware/CPU).
- `alertas.json`: única diferença é o caminho do clipe (`baseline_fase0/...` vs `saida_nova_...`).
- `pytest -q`: **33 passed**.
