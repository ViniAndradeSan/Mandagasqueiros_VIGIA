# Relatório de correções — guarda do gancho, FOV, icada e alertas

Data: 01/12/2026
Base entregue: `avaliação/correcoes_gancho_fov_icada.patch` + arquivos de `avaliação/`
Substituição aplicada sobre o commit `001b9ba` (que continha o patch anterior).

Este documento é o **adendo** ao `relatorio.md` de 30/11. O `relatorio.md` continua válido como
diagnóstico do estado anterior; os números de execução de lá foram substituídos pelos desta rodada.

---

## 1. O que foi substituído

12 arquivos copiados de `avaliação/` (hash SHA-256 idêntico ao original):

| Arquivo | Situação |
|---|---|
| `app/schemas/common.py` | modificado (`gancho_rejeitado`, `S_gancho_m`, `FovInfo.nota`) |
| `calib_auto.py` | modificado (lente com `rms_px` vira origem `tabuleiro`) |
| `engine/config.py` | modificado (guardas, histerese, cooldown por evento, apoio) |
| `engine/evidence.py` | modificado (cooldown por ID + por evento) |
| `engine/fov.py` | modificado (estados `tabuleiro`/`confirmado`, incerteza 10°) |
| `engine/geo3d.py` | modificado (`s_plausivel`, `AlturaGancho` com recalibração de S, `FusaoAltura`) |
| `engine/icada.py` | **novo** (detecção de carga apoiada de fato) |
| `engine/pipeline.py` | modificado (política de gancho, sombra, reancoragem) |
| `examples/frame.json` | modificado |
| `scripts/avalia_aproximacao.py` | modificado |
| `scripts/prova_correcoes.py` | **novo** |
| `scripts/prova_histerese.py` | **novo** |

Verificações:

- `python -m compileall engine app scripts calib_auto.py` → OK.
- `pydantic`/`pytest` continuam ausentes neste ambiente; os testes de schema da API não rodaram.
- `scripts/prova_histerese.py` → 5/5 OK.
- `scripts/prova_correcoes.py` → **23/27** critérios neste ambiente (o `resultado_provas.txt`
  entregue diz 25/27; ver seção 5).
- `scripts/avalia_aproximacao.py` → **16/17**, com o mesmo `FAIL C` de antes (FOV −3°).

> O patch em si não aplica com `git apply` porque os arquivos novos foram gerados com cabeçalho
> `--- a/...` em vez de `--- /dev/null`. A substituição foi feita pelos arquivos completos da pasta
> `avaliação/`, que são a fonte de verdade.

---

## 2. Mudanças de comportamento

1. **Gancho só entra na altura com FOV calibrado.**
   Fonte `tabuleiro` (lente com `rms_px`) ou `confirmado` (`--fov-confirmado`) ligam o gancho.
   `geocalib`, `arquivo`, `desconhecida` e `manual` mantêm o gancho em **sombra**: ele só ajuda a
   decidir se a carga apoiou; a altura publicada é o prumo.
   `--gancho-sempre` força o uso do gancho mesmo sem FOV calibrado.

2. **S plausível + rejeição por divergência.**
   `S` fora de `[0,3; 4,0]` m (ou acima de `altura_ponte − z0 − 0,3`) desliga o gancho.
   Com prumo válido, divergência > 1,0 m rejeita o gancho e volta ao prumo imediatamente.
   Histerese de 5 quadros para ligar/desligar e limite de 1,5 m/s na altura fundida.

3. **Recalibração de S no início do içamento.**
   Mede `S = altura do gancho − altura do prumo` com o prumo válido e a carga baixa, aceita a mediana
   se estável (< 0,1 m) e plausível, e congela. Só troca o S da calibração se a diferença for > 0,3 m
   (cabo frouxo na calibração).

4. **Confiança no FOV.**
   Incerteza: `tabuleiro` 1,5°; `confirmado` 2,0°; `geocalib`/`arquivo`/`desconhecida`/`manual` 10,0°.
   FOV confirmado fora da faixa 70–85° gera apenas `nota`, sem banner. O foco pela homografia virou
   diagnóstico (`foco_diverge_pct`), não entra mais na incerteza.

5. **Cooldown em dois níveis.**
   Por ID (`T_COOLDOWN_S`) e por evento (`T_COOLDOWN_EVENTO_S = 10 s`). ID trocando na borda da zona
   não gera segundo alerta; é anexado ao `person_ids` do evento atual.

6. **Icada com apoio real.**
   Além da regra de pixels, desliga quando a altura está baixa e a carga está parada por ~1 s numa
   janela (não por velocidade instantânea). Ao apoiar, reancora `c0`/prumo para o próximo içamento.

---

## 3. Resultados de ponta a ponta

Comandos (CPU, `yolo26n.pt`, `imgsz 928`):

```powershell
python demo_integrada_v3.py --video ine.mp4 --headless --reusar-calib --dump `
  --saida saida_nova_ine --device cpu

python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump `
  --saida saida_nova_sint75 --fov 75 --fov-confirmado --device cpu

python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump `
  --saida saida_nova_sint86 --device cpu
```

No run de 75°, a lente foi removida do `sintetico(1)_calib.json` para o `--fov 75` valer
(o `--fov` é ignorado quando o calib tem `lente`).

### 3.1 `ine.mp4` (real, FOV 70 manual)

| Campo | Valor |
|---|---|
| FOV | 70,0° / `manual` / não calibrado / ±10,0° |
| altura | só prumo; gancho em sombra, `S` da calibração 6,01 m implausível → desligado |
| `final_m` | 0,75–1,26 m; **maior salto 0,03 m** (antes ia a 5,6 m com saltos de ~5 m) |
| `fonte_altura` | `prumo(fov nao calibrado)` em 901/903 quadros |
| `pct_altura_por_gancho` | 0,0% |
| `pct_prumo_congelado` | 69,3% |
| margem conservadora | 1,00 m média / 1,00 m máxima |
| alertas | 0 |

O `[3D]` ainda imprime `gancho a 6.01 m do centro da carga` (é o `pend.S` da calibração), embora a
`AlturaGancho` tenha descartado esse S. O JSON sai correto (`S_gancho_m = null`), mas a linha de
console induz a erro.

### 3.2 `sintetico(1).mp4` — FOV 75° confirmado

| Campo | Valor |
|---|---|
| FOV | 75,0° / `confirmado` / calibrado / ±2,0°, sem banner |
| `S_gancho_m` | 1,84 m (constante) |
| `pct_altura_por_gancho` | 76,1% |
| `fonte_altura` | `gancho(prumo congelado)` 559, `prumo` 229, `prumo+gancho` 126, `gancho` 46 |
| erro no transporte (12–20 s) | **0,076 m** médio / 0,238 m máximo |
| erro em todos os suspensos | 0,121 m médio / 0,635 m máximo (pico no início, antes do gancho entrar) |
| `final_m` | 0,17–2,54 m; maior salto 0,33 m; nenhum > 1 m |
| após o pouso (> 28 s) | 0,24–0,30 m contra 0,25 m do gabarito |
| margem conservadora | 0,43 m média / 1,10 m máxima |
| alertas | **1**: 14,1 s, pessoa 4 — dentro do evento 13,9–19,6 s |

Sem alerta depois de 28 s: a zona fantasma dos 30–31 s desapareceu neste caso.

### 3.3 `sintetico(1).mp4` — FOV 86,1° da lente antiga, não confirmado

| Campo | Valor |
|---|---|
| FOV | 86,1° / `desconhecida` / não calibrado / ±10,0° + banner |
| altura | só prumo; gancho em sombra (`pct_altura_por_gancho = 0`) |
| erro no transporte (12–20 s) | 0,359 m médio / 0,359 m máximo |
| erro em todos os suspensos | 0,363 m médio / 1,052 m máximo |
| `final_m` | 0,30–2,81 m; maior salto 0,44 m; nenhum > 1 m |
| margem conservadora | 1,35 m média / 1,50 m máxima |
| alertas | 14,1 s [5] **e 29,2 s [5]** |

O alerta de 29,2 s é **falso**: o gabarito marca a carga apoiada desde 28 s. O `final_m` ainda estava
em 1,41 m às 27 s e só caiu para 0,59 m às 28 s. A causa é a própria guarda: o prumo estava "válido"
mas errado (FOV 86,1°), o gancho em sombra media ~0,3 m, a divergência passava de 1 m e a fusão
**rejeitava o gancho**, mantendo `z_sombra` no prumo de 1,41 m. Sem altura baixa, o `Icada` não
desliga e a zona continua ativa.

Isso confirma o `LIMITE` que o próprio `prova_correcoes.py` imprime: **o apoio depende de uma altura
confiável**. Com FOV errado, a sombra do gancho não resolve a zona fantasma. No run de 75° confirmado
o problema não aparece.

---

## 4. Provas sintéticas

`scripts/prova_histerese.py` — todos OK:

- T0: divergência 1,1 m com prumo válido → prumo, rejeitado.
- T1: 4 quadros válidos continuam no prumo; o 5º liga `prumo+gancho`.
- T2: divergência 1,1 m após 5 válidos → volta imediata ao prumo.
- T3: um quadro válido isolado não reativa o gancho.
- T4: `S` 0,2 / 4,2 / 6,01 rejeitados; 0,31 / 4,0 aceitos.
- T5: prumo congelado não é juiz; divergência é informativa.

`scripts/prova_correcoes.py` — 23/27 neste ambiente:

| Critério | Resultado |
|---|---|
| 2.1a falha detectável / sem salto > 1 m | PASS (0,59 m contra 1,89 m; salto 0,54 m) |
| 2.1b `S` de 6 m persistente | PASS (gancho desligado, 0,33 m) |
| 2.1b `S` implausível que depois fica consistente | **FAIL**: S 1,90 m, erro 0,21 m (limite 0,20 m) |
| 2.1c histerese com medição piscando | PASS (0 trocas, salto 0,30 m) |
| 2.3 FOV 75 confirmado, erro ≤ 0,15 m | **FAIL** em `afasta_e_devolve`: 0,16 m; em `aproxima`: 0,15 m |
| 2.1 FOV 86,6 não confirmado não piora | PASS (0,14 vs 0,14; 0,64 vs 0,64) |
| 2.2 recalibrar S com FOV verdadeiro | PASS (0,27 → 0,17 m; S 1,90 m) |
| 2.2 recalibrar S com FOV errado | **FAIL**: 0,64 → 0,75 m |
| 2.3 confiança no FOV (7 critérios) | PASS |
| 2.4 cooldown/icada (8 critérios) | PASS |
| 2.4 ID trocando no evento | PASS |

Os dois FAILs estruturais são os mesmos do arquivo do autor. Os outros dois são diferenças de 1 cm no
limite de 0,15 m (provável diferença de versão de NumPy/ambiente). Importante: o `deposita_longe` em
sombra gera um alerta em **26,3 s** com pessoa 2; o critério só olha "depois de 28 s", então ele passa,
mas é um falso positivo — o mesmo problema descrito em 3.3.

---

## 5. Aceite `scripts/avalia_aproximacao.py`

Resultado: **16/17**. O único FAIL é o mesmo de antes:

```
FAIL C. aproxima, FOV -3 graus: erro transporte nao pior que o atual (+0,03): 0.31 m (atual 0.20)
```

Coeficiente medido: **0,073 m por grau** de FOV errado; `config.FOV_M_POR_GRAU = 0,1`.

Atenção: a coluna **"novo" dessa tabela ainda funde o gancho mesmo com FOV `manual` (não calibrado)**.
Ela não aplica a política nova do pipeline (gancho em sombra). Por isso, em `afasta_e_devolve +3/+7` e
`-7`, o "novo" aparece pior que o "atual" (0,33/0,69/0,82 contra 0,20/0,19/0,41) — no pipeline real
esses casos usariam só o prumo. A tabela correta para a política nova é a do `prova_correcoes.py`
(86,6 não confirmado = 0,64 contra 0,64 do atual). O harness precisa ser alinhado ou a coluna renomeada.

---

## 6. Pendências e decisões

1. **Zona fantasma com FOV não calibrado continua.** É o problema mais grave que sobrou. O apoio
   precisa de uma medida que não dependa do FOV. Alternativas:
   - usar o gancho apenas como **queda relativa** (quanto o gancho desceu desde o início), não como
     altura absoluta;
   - detectar apoio pela base da carga voltar à linha do chão **debaixo da posição atual** (homografia),
     não pela linha do prumo inicial;
   - ou exigir FOV calibrado para operar (política mais conservadora).

2. **Alinhar `avalia_aproximacao.py` à política de sombra** ou deixar explícito que a coluna "novo" é a
   fusão antiga. Hoje ela contradiz o pipeline.

3. **Limiares das provas.** O 0,21 m do 2.1b e o 0,16 m do 2.3 são 1 cm acima do limite. Decidir se
   aperta o código ou se aceita a tolerância (o erro de transporte real no vídeo foi 0,076 m).

4. **`--fov-confirmado` errado é perigoso.** O próprio teste mostra 1,03–1,43 m de erro quando o
   operador confirma 86,6° num vídeo de 75°. O flag precisa de aviso explícito ou de um arquivo de
   calibração como prova.

5. **Console enganoso.** `[3D] ... gancho a 6.01 m` continua sendo impresso em `ine.mp4` mesmo com o
   gancho desligado. Mostrar `alt_g.S`/`DESLIGADO` em vez do `pend.S`.

6. **Documentar `fonte_altura`.** O schema lista `prumo | gancho | prumo+gancho | gancho(retido)`, mas
   o pipeline agora emite também `prumo(fov nao calibrado)` e `gancho(prumo congelado)`.

7. **FOV real da câmera do `ine.mp4`.** Continua desconhecido. O padrão 70° tem 32,9% de divergência
   com a homografia e a incerteza de ±10° produz margem de 1,0 m, que cobre o erro esperado, mas não
   substitui a calibração. Falta o modelo da câmera ou um vídeo do tabuleiro.

---

## 7. Arquivos gerados nesta rodada

- `saida_nova_ine/` — `ine.mp4` no modo sombra.
- `saida_nova_sint75/` — sintético com FOV 75 confirmado (gancho ativo).
- `saida_nova_sint86/` — sintético com a lente antiga de 86,1° (sombra).
- `saida_nova_aceite.txt` — saída do `avalia_aproximacao.py`.

Cada pasta de vídeo contém `frames.jsonl`, `resumo.json`, `alertas.json`, `*_calib.json`,
`console.log` e `clipes/`. Nenhum arquivo de `saida/` foi alterado.
