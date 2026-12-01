# Relatório de validação — altura por gancho + zona conservadora

Data: 30/11/2026
Base: `atualização/altura_gancho_zona_conservadora.patch`
Escopo: aplicar os 11 arquivos, rodar o motor de ponta a ponta com `--dump` e comparar com o gabarito sintético.

---

## 1. Resumo executivo

- O patch foi aplicado com sucesso (11 arquivos, sem conflitos).
- A tabela de aceite **se reproduz de ponta a ponta quando o FOV está correto**: erro de altura no transporte caiu para **0,08 m** no sintético (aceite: ≤ 0,15 m).
- Com o FOV do `calib.json` (86,1°), o mesmo vídeo erra **0,51 m**. O FOV real do sintético é **75,0°**, informado pelo próprio gerador (`sintetico_gt(1).json`). O 86,1° veio do GeoCalib e está ~11° errado.
- No clipe real (`ine.mp4`) o método novo **não é confiável**: o `S` do gancho sai em 6,01 m, a divergência chega a 4,4 m e a fusão passa a confiar no gancho, levando a altura a **5,6 m** com saltos de ~5 m.
- Dois bugs conhecidos foram reproduzidos no vídeo: **alerta duplicado** no mesmo evento e **zona fantasma** após a carga pousar.
- O modo `manual` recebe a **maior** incerteza (±7,5°). Ou seja, informar o FOV certo (75°) produz uma zona mais conservadora do que o FOV errado do GeoCalib (86,1°, ±4,0°).

---

## 2. Aplicação

### Arquivos aplicados

| Arquivo | Situação |
|---|---|
| `app/schemas/common.py` | modificado |
| `app/schemas/metrics.py` | modificado |
| `app/schemas/telemetry.py` | modificado |
| `engine/config.py` | modificado |
| `engine/fov.py` | novo |
| `engine/geo3d.py` | modificado |
| `engine/pipeline.py` | modificado |
| `engine/rendering.py` | modificado |
| `engine/risk.py` | modificado |
| `examples/frame.json` | modificado |
| `scripts/avalia_aproximacao.py` | novo |

### Verificações

- `git apply --check` → OK (exit 0).
- `git apply` → OK.
- Conteúdo dos 11 arquivos comparado com `atualização/` → idêntico (diferença apenas de CRLF/LF).
- `python -m compileall engine app scripts` → OK.
- `pytest`/`pydantic` não estão instalados neste ambiente e não foi possível baixar (sem rede). Isso **não afeta o `engine/`**: os três processamentos rodaram normalmente. Instale com `python -m pip install -r requirements-api.txt` quando a rede voltar.

---

## 3. Metodologia dos testes

Todos com `--headless --reusar-calib --dump --device cpu`, usando o modelo `yolo26n.pt` e `imgsz 928`.

| Run | Vídeo | FOV usado | Saída |
|---|---|---|---|
| 1 | `ine.mp4` (real, 640×480, 30 s) | 70° manual | `saida_valida_ine/` |
| 2 | `sintetico(1).mp4` (1920×1080, 32 s) | 86,1° (lente do calib) | `saida_valida_sint/` |
| 3 | `sintetico(1).mp4` | 75,0° (verdade do gerador) | `saida_valida_sint75/` |

Comando base:

```powershell
python demo_integrada_v3.py --video <video> --headless --reusar-calib --dump `
  --saida <pasta> --device cpu
```

No run 3, a lente foi removida do calib e o FOV informado explicitamente:

```powershell
# remove "lente" do JSON de calibração
python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib `
  --dump --saida saida_valida_sint75 --fov 75 --device cpu
```

> Observação: `--fov` é ignorado quando o calib contém `lente` (o `Geo3D` usa `K` da lente). Por isso foi necessário remover a lente do JSON para testar 75°.

---

## 4. Resultados

### 4.1 Sintético — erro de altura contra o gabarito

Gabarito: `z_cg = 2,45 m` no platô (12–20 s).

| FOV | Erro médio no transporte | Viés (final − GT) |
|---|---|---|
| 86,1° (GeoCalib) | **0,51 m** | −0,51 m (baixo demais) |
| 75,0° (real) | **0,08 m** | −0,08 m |

Erro médio em todos os quadros suspensos com FOV 75°: **0,12 m**.

Conclusão: o 0,13 m do `resultado_aceite.txt` se reproduz de ponta a ponta **somente com o FOV correto**. O FOV também contamina o `S` do gancho:

| FOV | `S` medido | `S` verdadeiro |
|---|---|---|
| 86,1° | 2,12 m | 1,70 m |
| 75,0° | 1,84 m | 1,70 m |

### 4.2 Linhas de console

**Run 1 — `ine.mp4`:**

```
[fov] 70 graus (manual), incerteza +-7.5 | foco da lente x homografia: 32.9% de diferenca
[fov] AVISO: FOV NAO CALIBRADO (70 graus, valor informado/padrao); foco da lente (457 px)
      difere 33% do estimado pela homografia (307 px). Delimitacao aproximada e conservadora...
[3D] altura da carga: prumo + gancho
[3D] foco 457px (FOV 70 graus informado/padrao) | camera a 12.4 m do piso | FOV horizontal 70 graus
     | altura da carga por prumo (escala so por consenso) | escala calibrada k=2.59 m
     | gancho a 6.01 m do centro da carga | ponte NAO informada: cabo = 4 m
```

**Run 2 — `sintetico(1).mp4`, calib 86,1°:**

```
[lente] correcao de distorcao reaplicada da calibracao salva
[calibracao] horizonte da homografia em y=-332px (imagem 1080px); prumo y=796px
[fov] 86 graus (desconhecida), incerteza +-4.0 | foco da lente x homografia: 5.4% de diferenca
[fov] AVISO: FOV de lente com origem desconhecida (86 graus); recalibre para registrar a origem;
      FOV 86 graus fora da faixa tipica de celular (70-85)...
[3D] altura da carga: prumo + gancho
[3D] foco 1027px (lente) | camera a 7.0 m do piso | FOV horizontal 86 graus
     | altura da carga por prumo (escala so por consenso) | escala calibrada k=0.70 m
     | gancho a 2.14 m do centro da carga
```

**Run 3 — `sintetico(1).mp4`, FOV 75°:**

```
[fov] 75 graus (manual), incerteza +-7.5 | foco da lente x homografia: 13.5% de diferenca
[fov] AVISO: FOV NAO CALIBRADO (75 graus, valor informado/padrao; sem lente.json nem GeoCalib)...
[3D] altura da carga: prumo + gancho
[3D] foco 1251px (FOV 75 graus informado/padrao) | camera a 7.0 m do piso
     | altura da carga por prumo (escala so por consenso) | escala calibrada k=0.66 m
     | gancho a 1.84 m do centro da carga
```

### 4.3 `resumo.json`

**Run 1 — `ine.mp4`**

| Campo | Valor |
|---|---|
| frames | 903 |
| fps médio | 5,3 |
| alertas críticos | 0 |
| `pct_prumo_congelado` | 69,0 |
| `pct_altura_por_gancho` | 72,6 |
| `fov` | 70,0° / manual / não calibrado / ±7,5 |
| `zona_conservadora` | média 1,20 m / máx 1,50 m |

**Run 2 — sintético 86,1°**

| Campo | Valor |
|---|---|
| frames | 960 |
| fps médio | 3,4 |
| alertas críticos | 3 |
| `pct_prumo_congelado` | 70,6 |
| `pct_altura_por_gancho` | 88,1 |
| `fov` | 86,1° / desconhecida / não calibrado / ±4,0 |
| `foco_diverge_pct` | 5,4 |
| `zona_conservadora` | média 1,06 m / máx 1,50 m |

**Run 3 — sintético 75°**

| Campo | Valor |
|---|---|
| frames | 960 |
| fps médio | 4,7 |
| alertas críticos | 3 |
| `pct_prumo_congelado` | 69,7 |
| `pct_altura_por_gancho` | 88,0 |
| `fov` | 75,0° / manual / não calibrado / ±7,5 |
| `foco_diverge_pct` | 13,5 |
| `zona_conservadora` | média 0,77 m / máx 1,24 m |

### 4.4 Primeira linha do `frames.jsonl`

**`ine.mp4`**

```json
"depth": {
  "prumo_m": 0.75, "escala_m": null, "final_m": 0.75, "peso_escala": 0.0,
  "erro_h_m": 0.1, "gancho_m": null, "divergencia_gancho_m": 0.0,
  "fonte_altura": "prumo", "prumo_ok": true, "largura_px": 50.0,
  "metodo": "geo3d_pendulum"
},
"fov": {"graus": 70.0, "fonte": "manual", "calibrado": false, "incerteza_graus": 7.5}
```

**`sintetico(1).mp4`, FOV 75°**

```json
"depth": {
  "prumo_m": 0.3, "escala_m": null, "final_m": 0.3, "peso_escala": 0.0,
  "erro_h_m": 0.1, "gancho_m": null, "divergencia_gancho_m": 0.0,
  "fonte_altura": "prumo", "prumo_ok": true, "largura_px": 90.1,
  "metodo": "geo3d_pendulum"
},
"fov": {"graus": 75.0, "fonte": "manual", "calibrado": false, "incerteza_graus": 7.5}
```

### 4.5 Alertas

| Run | Alertas (t, pessoas) |
|---|---|
| `ine.mp4` | nenhum |
| sintético 86,1° | 17,3 s [5, 11]; 17,4 s [5]; 31,3 s [5] |
| sintético 75° | 14,1 s [4]; 20,1 s [8]; 30,3 s [4] |

Gabarito: um único evento esperado, entre **13,9 s e 19,6 s**.

---

## 5. Problemas identificados

### 5.1 FOV errado domina o erro
O erro de altura no sintético cai de 0,51 m para 0,08 m só corrigindo o FOV de 86,1° para 75°. O FOV também define o `S` do gancho, então um FOV errado estraga a altura por dois caminhos.

### 5.2 FOV certo é tratado como pior que FOV errado
O modo `manual` tem incerteza ±7,5°; a lente de origem desconhecida tem ±4,0°. Com FOV 75° verdadeiro, a margem conservadora foi **menor** (0,77 m) do que com o FOV errado de 86,1° (1,06 m). Além disso, qualquer `manual` mantém o banner permanente, mesmo quando o valor está certo.

### 5.3 `--fov` é ignorado quando há lente no calib
`Geo3D` prioriza `K` da lente e ignora `--fov`. Para testar outro FOV é preciso editar o JSON.

### 5.4 Gancho não confiável no clipe real
Em `ine.mp4`:

- o gancho rastreado sobe ~111 px (y 216 → 105);
- a caixa da carga praticamente não sobe (topo 286 → 259, base 354 → 363);
- o `S` calculado é 6,01 m;
- a divergência prumo × gancho chega a 4,4 m e a fusão escolhe o gancho;
- a altura final vai a **5,6 m** e dá saltos de ~5 m quando a medição do gancho falha/volta.

Sem ver o vídeo não é possível dizer qual rastreador está errado, mas o resultado é fisicamente inconsistente. Com FOV desconhecido (70° manual), o gancho não deve ser tratado como mais confiável que o prumo.

### 5.5 Alerta duplicado
Nos dois runs do sintético houve dois alertas para o mesmo evento (14,1 s / 20,1 s, ou 17,3 s / 17,4 s). Pode ser o cooldown furado por jitter/ID trocando na borda da zona.

### 5.6 Zona fantasma após depositar
O terceiro alerta em ambos os runs ocorre por volta de **30–31 s**, quando o gabarito já marca a carga como apoiada desde 28 s. O `icada` por pixels continua ligado e mantém a zona vermelha.

---

## 6. Decisões pendentes

### 6.1 FOV 86,1° fora da faixa 70–85°
- No sintético, o FOV real é **75,0°** — 86,1° é erro do GeoCalib.
- Para a câmera real, o FOV ainda é desconhecido. É preciso o modelo da câmera ou uma calibração com tabuleiro.
- Recomendação: não aceitar 86,1° como verdade; e separar o aviso "calibrado fora da faixa" de "não calibrado", para não punir uma calibração boa.

### 6.2 O que fazer primeiro

| Situação | Prioridade |
|---|---|
| FOV da câmera não é fixo/confiável | **Estimar foco pelo movimento** — é o termo dominante e conserta também o `S` |
| FOV real confirmado e lente travada | **Modo cabo no `engine/`** — o ganho de precisão é pequeno e a zona fantasma passa a ser o problema mais grave |

Recomendação atual: **estimar o foco primeiro**, mas só depois de rodar um clipe real com FOV conhecido. Sem isso, qualquer uma das duas melhorias é validada no escuro.

---

## 7. Próximos passos

1. Rodar um clipe real em que a carga se aproxima da câmera, com `--dump` e FOV conhecido.
2. Enviar: saída do console (`[fov]` e `[3D]`), `resumo.json` e as primeiras linhas do `frames.jsonl`.
3. Informar o FOV real da câmera (modelo ou calibração com tabuleiro).
4. Só então escolher entre foco estimado e modo cabo.
5. Antes de produção: corrigir o `icada` por pixels (zona fantasma) e o cooldown/ID dos alertas.

---

## 8. Arquivos gerados

- `saida_valida_ine/` — `ine.mp4`
- `saida_valida_sint/` — sintético com FOV 86,1°
- `saida_valida_sint75/` — sintético com FOV 75°

Cada pasta contém `frames.jsonl`, `resumo.json`, `alertas.json`, `*_calib.json` e `clipes/`. Nenhum arquivo de `saida/` foi alterado.

> Limitação: os testes de aceite (`scripts/avalia_aproximacao.py`) usam a trajetória e os pixels exatos do gerador, com ruído sintético. Eles validam a geometria, mas não substituem o vídeo real.
