# V.I.G.I.A. — Plano de produção web v2 (PC + Vercel)

Demo Day **quinta 03/12**. Link na OPIN até **11h** (12h é só margem). Hoje é quarta 02/12.

Este documento substitui o plano anterior. Mantém o que estava certo (replay estático como base, selos honestos, gates por bloco) e acrescenta o que faltava: **a ponte entre o PC do motor e o site na Vercel**, para o cartão "AO VIVO" funcionar também no link público, sem login e sem pedir permissão ao jurado.

---

## 0. Veredito sobre o plano anterior

### O que está bom e fica

- **Link público que nunca depende de GPU/câmera/rede local.** Correto. Continua valendo.
- **Um único desenhista de overlay** (`overlay.ts`) alimentado por `FrameView`. Replay e ao vivo só trocam a fonte.
- **Contrato de dados** batendo com `examples/frame.json` (conferi: `vision.people[].foot_point`, `risk.zones[].polygon` como lista de polígonos, `risk.risk.person_ids`, `risk.unassessed_person_ids`, `depth.*`, `fov.*`, `margem_conservadora_m`).
- Selos REPRODUÇÃO / AO VIVO, seção de limites, `stale` nunca mostra "seguro".
- Gates por bloco e `checar_dados.py` antes de cada deploy.

### O que muda (e por quê)

| # | Problema no plano anterior | Mudança na v2 |
|---|---|---|
| 1 | Hospedagem em Cloudflare Pages, mas vocês pediram Vercel e o guia do Ivan já assume Vercel | **Vercel** vira a hospedagem única. Funções serverless (`/api`) viabilizam o ao vivo público |
| 2 | Ao vivo só no notebook; no link público o cartão fica morto | **Ponte PC → Vercel** (push de saída, sem túnel). O cartão vira AO VIVO no link público enquanto a ponte estiver ligada, e cai sozinho para SEM IMAGEM |
| 3 | `GET /telemetry/latest` sem `run_id` | No OpenAPI, `run_id` é **obrigatório** em `status`, `telemetry/latest`, `alerts` e `alerts/{id}/clip`. O front/ponte precisa descobrir o run via `GET /runs` |
| 4 | Plano A do vídeo ao vivo (`/live/stream.mjpg`) soa pronto | A API **não tem stream** (guia: "não é URL de streaming"). É trabalho novo no motor. Fica como opcional |
| 5 | `app.mount("/demo", ...)` no FastAPI | `app/` **não veio no repomix**; não consegui verificar `main.py`. Mantido como opção, mas o caminho principal passa a ser `npm run preview` local |
| 6 | 11 blocos para menos de 24 h, tudo com mesma prioridade | **Linha de corte** (seção 3): o que é obrigatório, o que é desejável, o que se corta sem dó |
| 7 | Sondar `127.0.0.1` do site público | Eliminado: o site só chama a **própria origem** (`/api/...`). Zero permissão de rede local, zero CORS |
| 8 | Risco "preview protegido" da Vercel não citado | Gate explícito de **Deployment Protection** (seção B9). Armadilha clássica: o jurado cai numa tela de login da Vercel |

### Riscos que continuam abertos (não escondo)

- **`cam-equipe` gravada na quinta cedo** disputa tempo com o deploy das 11h. Candidata a corte.
- **Ao vivo depende de internet no PC** (hotspot próprio). Mitigado: cai para SEM IMAGEM e o notebook roda local sem internet.
- **Nenhum número de GPU/RTX 5050 foi validado** por mim. Ver B2.
- **`ine.mp4` com 0 alertas** continua sendo verificação obrigatória (B5), nunca promessa.

---

## 1. Decisões travadas

| Item | Decisão |
|---|---|
| Front | Vite + TypeScript vanilla, hash routing (`#/`, `#/cam/<id>`, `#/testes`, `#/sobre`, `#/status`) |
| Hospedagem | Vercel, projeto com **Root Directory = `web`** |
| Funções | `web/api/*.ts` (Node runtime) — só 3 rotas: `ingest`, `live`, `clip` |
| Estado ao vivo | Upstash Redis (Marketplace da Vercel), com TTL curto |
| Clipes ao vivo | Vercel Blob (opcional, bloco B11) |
| Ponte | `bridge/vigia_bridge.py`: lê API local, envia por HTTPS de saída |
| Túnel (ngrok/Cloudflare) | **Não usado** como caminho principal. Fica como plano alternativo (apêndice C) |
| Login | **Nenhum** no link público. Leitura pública, escrita só com token |
| Motor | Não se mexe em cálculo de risco. Só leitura de telemetria |
| Congelamento | Depois do B13, só correção de bug que passe de novo pela seção 12 |

### Arquitetura final

```
OFFLINE (PC Ivan/Vinicius)                       ┌───────────────────────────────┐
ine.mp4, sintetico.mp4, equipe.mp4               │  VERCEL (HTTPS, público)       │
  └─ demo_integrada_v3 --headless --dump         │                                │
      └─ tools/exportar_web.py ──► web/public/ ──► │  estático: SPA + media + data  │
                                                  │                                │
AO VIVO (PC na mesa)                              │  /api/ingest  (POST, token)  ◄─┼── bridge
celular(IP Webcam) ─► motor ─► API :8000          │  /api/live    (GET, público) ──┼─► navegador
                        ▲                         │  /api/clip    (POST/GET)       │
                        └── bridge (lê 127.0.0.1) │  Redis (TTL) + Blob (clipes)   │
                            └─ HTTPS de saída ────►                                │
                                                  └───────────────────────────────┘

NOTEBOOK NA MESA: mesmo build em http://127.0.0.1:5173 (npm run preview)
  lê direto http://127.0.0.1:8000 (sem internet) — plano local de contingência
```

Três fontes de `FrameView`, um só overlay:

| Fonte | Onde roda | Origem do dado |
|---|---|---|
| `ReplaySource` | link público e local | `data/<cam>.json` + `<video>` |
| `CloudLiveSource` | link público | `GET /api/live` (alimentado pela ponte) |
| `LocalLiveSource` | só `127.0.0.1` | API local direto |

---

## 2. Mapa de telas (inalterado, resumo)

| Rota | Conteúdo |
|---|---|
| `#/` | Hub com 4 cartões: `cam-offshore`, `cam-patio`, `cam-equipe` (REPRODUÇÃO) e `cam-ao-vivo` (AO VIVO ou SEM IMAGEM) |
| `#/cam/<id>` | Vídeo + overlay, faixa de estado (`aria-live`), 3 contadores, alertas com "Ver clipe", botão "Informações técnicas" |
| `#/testes` | A) simulador rotulado como simulação · B) resultados medidos do motor |
| `#/sobre` | Pipeline em 1 tela + limites honestos |
| `#/status` | Pré-voo da equipe (não linkada) |

---

## 3. Linha de corte e ordem de execução

Cada bloco só começa quando o anterior passa no seu **gate**. Sem horário inventado.

| Prioridade | Blocos | Se faltar tempo |
|---|---|---|
| **MUST** (sem isso não há entrega) | B0 → B1 → B2 → B3 → B4 → B6 → B7 → B8 → B9 → B13 | Nunca cortar |
| **SHOULD** (diferencial forte) | B5 (checagem do `ine`) · B10 + B11 (ponte e ao vivo público) | Cortar B11 clipes ao vivo antes de cortar B10 |
| **COULD** | `cam-equipe` gravada · vídeo ao vivo anotado (B12) · `#/status` completo | Cortam primeiro. `cam-ao-vivo` cai no fallback |

**Ordem sugerida:** MUST inteiro com só `cam-patio` + `cam-offshore` → deploy v1 (B9) → ao vivo (B10) → resto.

Responsáveis (mantidos do plano anterior): **Vinicius** dados/geometria · **Ivan** GPU/câmera/pré-voo · **Daniel** API/ponte/funções · **Front** quem estiver livre.

---

## B0 — Contas, ferramentas e segredos

**Quem:** Daniel + Ivan · **Gate:** `vercel whoami`, `node -v`, `ffmpeg -version` e `python --version` respondem em todas as máquinas que vão operar.

1. Conta Vercel (a do time) e repositório Git (GitHub) com a pasta `web/`.
2. Node 20+ e `npm`. Instalar CLI: `npm i -g vercel`.
3. `ffmpeg` no PATH do PC que exporta.
4. Python do **motor** e Python da **API** (ambientes distintos, como no guia). A ponte roda no ambiente da API (só precisa de `requests`).
5. Gerar segredos (PowerShell):
   ```powershell
   [Convert]::ToBase64String((1..32 | ForEach-Object { Get-Random -Maximum 256 }) -as [byte[]])
   ```
   Guardar **fora do Git** num gerenciador de senhas e num `.env.local` ignorado:
   - `INGEST_TOKEN` (ponte → Vercel)
6. Criar `.gitignore` com: `node_modules`, `dist`, `.env*`, `web_saida/`, `.vercel`.

---

## B1 — Inspeção do contrato (30 min no máximo)

**Quem:** Vinicius · **Gate:** os 3 comandos abaixo rodaram e as diferenças (se houver) estão anotadas.

1. **Formato do dump** (tarefa 0 do plano anterior):
   ```powershell
   Get-Content web_saida\patio\frames.jsonl -TotalCount 1 | python -m json.tool
   ```
   Comparar com `examples/frame.json`. Se divergir, ajustar **só** `exportar_web.py`.
2. **Contrato da API** (já verificado no OpenAPI 0.4.0, conferir na instância de vocês em `http://127.0.0.1:8000/docs`):

   | Endpoint | Obrigatório | Retorno útil |
   |---|---|---|
   | `GET /api/v1/runs` | — | lista de `RunInfo`: `run_id`, `camera_id`, `source_mode`, `created_at`, `finished_at` |
   | `GET /api/v1/status` | `run_id` | `state` (`waiting/receiving/stale/finished`), `telemetry_age_s`, `alerts_count` |
   | `GET /api/v1/telemetry/latest` | `run_id` | `{telemetry:{run_id,received_at,frame}, stale, run_finished}` |
   | `GET /api/v1/alerts` | `run_id`, opc. `offset`,`limit` | lista de `AlertRecord` (`event_id`, `event`, `received_at`) |
   | `GET /api/v1/alerts/{event_id}/clip` | `event_id`, `run_id` | MP4 |

3. **Anotar** se o `GET /runs` devolve array simples ou objeto com chave. A ponte (B10) trata os dois, mas confirmar evita surpresa.

---

## B2 — Rodar o motor offline (GPU)

**Quem:** Ivan · **Gate:** `resumo.json` com 960 frames (pátio) e 903 (offshore); log mostra o device usado.

1. Antes de tudo, testar CUDA de verdade (o guia avisa que `nvidia-smi` não prova PyTorch em GPU):
   ```powershell
   python -c "import torch;print(torch.cuda.is_available());x=torch.zeros(1).cuda();print(x.device)"
   ```
   Se falhar, usar `--device cpu` (já validado pelo time). **Não gastar mais de 15 min tentando consertar CUDA.**
2. Pátio, FOV 75° confirmado:
   ```powershell
   python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump `
     --saida web_saida\patio --fov 75 --fov-confirmado --device cuda
   ```
3. Offshore, FOV desconhecido (**sem** `--fov-confirmado`):
   ```powershell
   python demo_integrada_v3.py --video ine.mp4 --headless --reusar-calib --dump `
     --saida web_saida\offshore --device cuda
   ```
4. Conferir em cada pasta: `frames.jsonl`, `alertas.json`, `resumo.json`, `clipes/`, `<nome>_calib.json`.
5. **Lente:** abrir o `_calib.json`. Se tiver chave `lente`, o motor processou o quadro **corrigido** e o vídeo do site também precisa ser o corrigido (B3, passo 4). Anotar sim/não.

---

## B3 — Exportador `tools/exportar_web.py`

**Quem:** Vinicius · **Gate:** `data/cam-patio.json` ≤ 600 KB, abre no `python -m json.tool`, e `frames[0].t == 0`.

### 3.1 Mapeamento (campo curto ← campo do `FrameTelemetry`)

| Curto | Origem | Regra |
|---|---|---|
| `t` | `timestamp_ms` | inteiro |
| `p[]` | `vision.people[]` | `[id,x1,y1,x2,y2,fx,fy,nivel]` |
| nível `r` | `risk.risk.person_ids` com `level=="red"` | |
| nível `u` | `risk.unassessed_person_ids` | tem prioridade sobre `r`/`y` |
| nível `y` | `foot_point` dentro de polígono amarelo e não vermelho | **derivado só para exibição** (point-in-polygon); não altera risco |
| nível `g` | demais | |
| `z[]` | `risk.zones[]` | `l = r|y`; `poly` = lista de polígonos |
| `L` | `vision.load.bbox` | `null` se `status != "tracking"` |
| `H` | `vision.hook.point` | idem |
| `st`,`lv`,`ids` | `risk.risk.status/level/person_ids` | |
| `sg` | `risk.signals` | |
| `d` | `depth` | `z=final_m, zp=prumo_m, zg=gancho_m, src=fonte_altura, S=S_gancho_m` |
| `m` | `margem_conservadora_m` | |

### 3.2 Núcleo do script

```python
#!/usr/bin/env python3
"""exportar_web.py — frames.jsonl + alertas.json + resumo.json -> data/<cam>.json"""
import argparse, json, shutil, subprocess
from pathlib import Path

def dentro(pt, polys):
    x, y = pt
    for poly in polys:
        ok, n = False, len(poly)
        for i in range(n):
            x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
                ok = not ok
        if ok:
            return True
    return False

def r(v):  # arredonda
    return None if v is None else round(v, 2)

def compactar(fr):
    vis, risk = fr.get("vision", {}), fr.get("risk", {})
    dep, rr = fr.get("depth") or {}, risk.get("risk", {})
    vermelhos = set(rr.get("person_ids", [])) if rr.get("level") == "red" else set()
    nao_aval = set(risk.get("unassessed_person_ids", []))
    zonas = [{"l": "r" if z["level"] == "red" else "y",
              "poly": [[[round(x), round(y)] for x, y in p] for p in z["polygon"]]}
             for z in risk.get("zones", [])]
    amarelas = [p for z in zonas if z["l"] == "y" for p in z["poly"]]
    pessoas = []
    for p in vis.get("people", []):
        pid, (x1, y1, x2, y2), (fx, fy) = p["id"], p["bbox"], p["foot_point"]
        if pid in nao_aval: n = "u"
        elif pid in vermelhos: n = "r"
        elif dentro((fx, fy), amarelas): n = "y"
        else: n = "g"
        pessoas.append([pid, round(x1), round(y1), round(x2), round(y2), round(fx), round(fy), n])
    load, hook = vis.get("load") or {}, vis.get("hook") or {}
    return {
        "t": int(fr["timestamp_ms"]), "p": pessoas, "z": zonas,
        "L": [round(v) for v in load["bbox"]] if load.get("status") == "tracking" else None,
        "H": [round(v) for v in hook["point"]] if hook.get("status") == "tracking" else None,
        "st": rr.get("status"), "lv": rr.get("level"), "ids": rr.get("person_ids", []),
        "sg": risk.get("signals", []),
        "d": {"z": r(dep.get("final_m")), "zp": r(dep.get("prumo_m")), "zg": r(dep.get("gancho_m")),
              "src": dep.get("fonte_altura"), "S": r(dep.get("S_gancho_m"))},
        "m": r(fr.get("margem_conservadora_m")),
    }

def linha_tempo(frames):
    """verde/amarelo/vermelho derivados dos frames. 'apoiada' NÃO é inferida: vem de eventos.json."""
    seg, atual, ini = [], None, 0
    for f in frames:
        if f["lv"] == "red" and f["st"] == "intrusion_detected": e = "red"
        elif any(p[7] == "y" for p in f["p"]): e = "yellow"
        else: e = "ok"
        if e != atual:
            if atual is not None: seg.append([ini, f["t"], atual])
            atual, ini = e, f["t"]
    if atual is not None: seg.append([ini, frames[-1]["t"], atual])
    return seg

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", required=True)      # web_saida/patio
    ap.add_argument("--cam", required=True)          # cam-patio
    ap.add_argument("--video", required=True)        # original (ou já corrigido)
    ap.add_argument("--saida", default="web/public")
    ap.add_argument("--thumb-ini", type=float, default=0)
    a = ap.parse_args()
    ent, out = Path(a.entrada), Path(a.saida)
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "media" / "clipes").mkdir(parents=True, exist_ok=True)

    frames = [compactar(json.loads(l)) for l in (ent / "frames.jsonl").open(encoding="utf8") if l.strip()]
    frames.sort(key=lambda f: f["t"])
    resumo = json.loads((ent / "resumo.json").read_text(encoding="utf8"))
    alertas_raw = json.loads((ent / "alertas.json").read_text(encoding="utf8"))
    calib = next(iter(ent.glob("*_calib.json")), None)
    calib = json.loads(calib.read_text(encoding="utf8")) if calib else {}
    fov = next((json.loads(l).get("fov") for l in (ent / "frames.jsonl").open(encoding="utf8") if l.strip()), None)

    # --- mídia (720p, faststart, sem áudio) ---
    dst = out / "media" / f"{a.cam}.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", a.video, "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "26",
                    "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(dst)], check=True)
    subprocess.run(["ffmpeg", "-y", "-ss", str(a.thumb_ini), "-t", "9", "-i", a.video, "-vf", "scale=-2:360",
                    "-c:v", "libx264", "-crf", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
                    str(out / "media" / f"{a.cam}.thumb.mp4")], check=True)

    alertas = []
    for i, al in enumerate(alertas_raw if isinstance(alertas_raw, list) else alertas_raw.get("alertas", []), 1):
        ev = al.get("event", al)
        clip_src = ent / ev["clip"] if ev.get("clip") else None
        clip_rel = None
        if clip_src and clip_src.exists():
            clip_rel = f"media/clipes/{a.cam}_alerta_{i:02d}.mp4"
            subprocess.run(["ffmpeg", "-y", "-i", str(clip_src), "-vf", "scale=-2:480", "-c:v", "libx264",
                            "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
                            str(out / clip_rel)], check=True)
        alertas.append({"id": f"alerta_{i:02d}", "t": ev["timestamp_ms"], "pessoas": ev["person_ids"],
                        "nivel": ev["level"], "sinais": ev.get("signals", []),
                        "raio_balanco_m": ev.get("swing_radius_m"), "assessment": ev.get("assessment"),
                        "clip": clip_rel})

    doc = {
        "meta": {"id": a.cam, "video": f"media/{a.cam}.mp4", "thumb": f"media/{a.cam}.thumb.mp4",
                 "w": calib.get("w") or calib.get("largura"), "h": calib.get("h") or calib.get("altura"),
                 "fps": 30, "duracao_s": round(frames[-1]["t"] / 1000, 1),
                 "fov": {k: (fov or {}).get(k) for k in ("graus", "fonte", "calibrado", "incerteza_graus")},
                 "motor": {"fps_medio": resumo.get("fps_medio"), "modelo": resumo.get("modelo"),
                           "imgsz": resumo.get("imgsz")}},
        "frames": frames, "alertas": alertas,
        "resumo": {"frames": resumo.get("frames"), "alertas_criticos": resumo.get("alertas_criticos"),
                   "fps_medio": resumo.get("fps_medio"), "pct_indeterminado": resumo.get("pct_indeterminado"),
                   "angulo_max_deg": resumo.get("angulo_max_observado_deg")},
        "linha_tempo": linha_tempo(frames),
    }
    (out / "data" / f"{a.cam}.json").write_text(json.dumps(doc, separators=(",", ":")), encoding="utf8")
    print("ok", a.cam, len(frames), "frames", len(alertas), "alertas")

if __name__ == "__main__":
    main()
```

> `meta.w/h`: **não confie no nome da chave**. Abra o `_calib.json` e use o espaço de coordenadas real do motor (o mesmo das caixas do YOLO). Se faltar, leia da primeira imagem processada. Erro aqui = overlay desalinhado.

### 3.3 Correção de lente (só se B2.5 = sim)

```python
from calib_auto import Lente
import cv2, json
calib = json.load(open("web_saida/patio/<nome>_calib.json"))
cap = cv2.VideoCapture(video); W,H = int(cap.get(3)), int(cap.get(4))
lente = Lente.de_dict(calib["lente"]).ajustar_para(W, H)
out = cv2.VideoWriter("tmp_corrigido.mp4", cv2.VideoWriter_fourcc(*"mp4v"), cap.get(5), (W, H))
while True:
    ok, f = cap.read()
    if not ok: break
    out.write(lente.aplicar(f))
out.release()
```
Passar `tmp_corrigido.mp4` como `--video` do exportador.

### 3.4 Rodar

```powershell
python tools\exportar_web.py --entrada web_saida\patio --cam cam-patio --video "sintetico(1).mp4" --thumb-ini 9
python tools\exportar_web.py --entrada web_saida\offshore --cam cam-offshore --video ine.mp4 --thumb-ini 6
```

Os segmentos **"apoiada"** (carga depositada, ex.: após 28 s no pátio) vêm de um `web_saida/<cam>/eventos.json` curado por Vinicius, `[[ini_ms, fim_ms, "apoiada"]]`, e o script acrescenta em `linha_tempo`. Não inferir por heurística.

---

## B4 — Gate de qualidade `tools/checar_dados.py`

**Quem:** Vinicius · **Gate:** retorna código 0. **Roda antes de todo deploy.**

```python
import json, sys
from pathlib import Path
raiz = Path("web/public"); erros = []
def falha(m): erros.append(m); print("FALHA:", m)

for f in sorted((raiz / "data").glob("cam-*.json")):
    d = json.loads(f.read_text(encoding="utf8")); cam = d["meta"]["id"]
    ts = [x["t"] for x in d["frames"]]
    if ts != sorted(ts): falha(f"{cam}: t não crescente")
    for fr in d["frames"]:
        for z in fr["z"]:
            for poly in z["poly"]:
                if any(abs(c) > 20000 for pt in poly for c in pt): falha(f"{cam}: polígono absurdo t={fr['t']}")
    for rel in [d["meta"]["video"], d["meta"]["thumb"], *[a["clip"] for a in d["alertas"] if a["clip"]]]:
        p = raiz / rel; lim = 12e6 if "thumb" not in rel and "clipes" not in rel else 1e6
        if not p.exists() or p.stat().st_size == 0: falha(f"{cam}: {rel} ausente/vazio")
        elif p.stat().st_size > max(lim, 3e6 if "clipes" in rel else lim): falha(f"{cam}: {rel} grande")
    if f.stat().st_size > 600_000: falha(f"{cam}: json > 600 KB")
    if cam == "cam-patio":
        a = [x["t"] for x in d["alertas"]]
        if sum(13900 <= t <= 19600 for t in a) != 1: falha("cam-patio: esperado 1 alerta em 13,9–19,6 s")
        if any(t > 28000 for t in a): falha("cam-patio: alerta após 28 s")
print("OK" if not erros else f"{len(erros)} falha(s)"); sys.exit(1 if erros else 0)
```

---

## B5 — Verificação do `ine.mp4` (SHOULD)

**Quem:** Vinicius · **Gate:** decisão registrada em uma linha no README.

```python
import json, collections
d = json.load(open("web/public/data/cam-offshore.json"))
por_s = collections.defaultdict(lambda: collections.Counter())
for fr in d["frames"]:
    for p in fr["p"]: por_s[fr["t"] // 1000][p[7]] += 1
for s in sorted(por_s): print(s, dict(por_s[s]))
```

| Achado | Decisão |
|---|---|
| Ninguém em `r` | Cena "sem alerta (correto)". `startAt_s` num trecho com pessoas perto. Dizer no pitch |
| Pessoa em `r` e **sem** alerta | **Falso negativo.** Não esconder. Investigar permanência/`T_GRACA` com Vinicius ou trocar o trecho |
| Zona instável / saltos de altura | Só no modo técnico, com aviso de FOV não calibrado. Não é cena principal |

---

## B6 — Esqueleto do site

**Quem:** Front · **Gate:** `cam-patio` toca com overlay **alinhado** (zona vermelha sobre o chão, caixa sobre a pessoa) em desktop e celular.

### 6.1 Criar o projeto

```powershell
cd web
npm create vite@latest . -- --template vanilla-ts
npm i
npm i @upstash/redis @vercel/blob
```
Copiar tokens CSS e fontes (Barlow / IBM Plex) do `V_I_G_I_A_1_.html`. As cores já estão lá: `--green #38d68a`, `--yellow #ffc531`, `--red #ff4f4a`, `--grey #8a949e`, `--cyan #4fd1f5`, `--accent #ff8a24`, fundo `#0d1115`.

### 6.2 Estrutura

```
web/
  index.html  package.json  vite.config.ts  vercel.json  tsconfig.json
  api/            ingest.ts  live.ts  clip.ts          # B10/B11
  public/
    media/  data/  (gerados no B3)
  src/
    main.ts  types.ts  styles.css
    core/  frameSource.ts  replaySource.ts  cloudLiveSource.ts  localLiveSource.ts
           state.ts  alerts.ts  toFrameView.ts
    ui/    hub.ts  camera.ts  tests.ts  about.ts  status.ts
           overlay.ts  techPanel.ts  clipModal.ts
    sim/   sim.ts                                      # simulador JS atual, isolado
```

### 6.3 `src/types.ts`

```ts
export type Nivel = 'r' | 'y' | 'g' | 'u';
export interface FrameView {
  t: number; w: number; h: number;
  pessoas: { id: number; bbox: [number, number, number, number]; pe: [number, number]; nivel: Nivel }[];
  zonas: { l: 'r' | 'y'; poly: [number, number][][] }[];
  carga: [number, number, number, number] | null;
  gancho: [number, number] | null;
  estado: 'monitoring' | 'intrusion_detected' | 'indeterminate';
  nivel: 'green' | 'yellow' | 'red' | 'none';
  sinais: string[];
  tec: { z?: number | null; zp?: number | null; zg?: number | null; src?: string; S?: number | null; m?: number | null };
  fov?: { graus?: number; fonte?: string; calibrado?: boolean; incerteza_graus?: number; aviso?: string | null };
  semImagem: boolean;
}
export interface AlertaView { id: string; t: number; pessoas: number[]; nivel: string; sinais: string[]; clip?: string | null }
export interface CamMeta { id: string; nome: string; local: string; modo: 'replay' | 'ao_vivo'; dados?: string; startAt_s?: number; fallback?: string }
export interface FrameSource {
  frameAt?(tms: number): FrameView | null;
  onFrame?(cb: (f: FrameView) => void): void;
  alertas?(): AlertaView[];
  destroy(): void;
}
```

### 6.4 `overlay.ts` — o único desenhista

Regras (herdadas do plano anterior):

- Canvas do tamanho do vídeo exibido × `devicePixelRatio`. Escala `sx = canvas.width / frame.w`, `sy = canvas.height / frame.h`.
- Ordem: amarela (α 0,18) → vermelha (α 0,28 + contorno) → carga → gancho → pessoas.
- `nivel === 'u'` em cinza, legenda "não avaliada".
- `fov.calibrado === false` → banner discreto "Delimitação aproximada e conservadora".
- Modo técnico: acrescenta ID, bbox, sinais, FOV.
- Legenda com contorno escuro (reaproveitar o `lab()` do protótipo).

```ts
export function desenhar(ctx: CanvasRenderingContext2D, f: FrameView, tecnico: boolean) {
  const { width: W, height: H } = ctx.canvas; ctx.clearRect(0, 0, W, H);
  const sx = W / f.w, sy = H / f.h;
  const cor = { r: '#ff4f4a', y: '#ffc531', g: '#38d68a', u: '#8a949e' } as const;
  for (const l of ['y', 'r'] as const)
    for (const z of f.zonas.filter(z => z.l === l)) for (const poly of z.poly) {
      ctx.beginPath(); poly.forEach(([x, y], i) => i ? ctx.lineTo(x * sx, y * sy) : ctx.moveTo(x * sx, y * sy)); ctx.closePath();
      ctx.fillStyle = l === 'r' ? 'rgba(255,79,74,.28)' : 'rgba(255,197,49,.18)'; ctx.fill();
      if (l === 'r') { ctx.strokeStyle = cor.r; ctx.lineWidth = 2; ctx.stroke(); }
    }
  if (f.carga) { const [a, b, c, d] = f.carga; ctx.strokeStyle = '#4fd1f5'; ctx.lineWidth = 2; ctx.strokeRect(a * sx, b * sy, (c - a) * sx, (d - b) * sy); }
  if (f.gancho) { ctx.fillStyle = '#ff8a24'; ctx.beginPath(); ctx.arc(f.gancho[0] * sx, f.gancho[1] * sy, 5, 0, 7); ctx.fill(); }
  for (const p of f.pessoas) {
    const [a, b, c, d] = p.bbox; ctx.strokeStyle = cor[p.nivel]; ctx.lineWidth = 2;
    ctx.strokeRect(a * sx, b * sy, (c - a) * sx, (d - b) * sy);
    if (tecnico || p.nivel === 'u') rotulo(ctx, tecnico ? `ID ${p.id}` : 'não avaliada', a * sx, b * sy - 4);
  }
}
function rotulo(ctx: CanvasRenderingContext2D, s: string, x: number, y: number) {
  ctx.font = '600 12px "IBM Plex Sans", sans-serif'; ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,.8)';
  ctx.strokeText(s, x, y); ctx.fillStyle = '#e8edf2'; ctx.fillText(s, x, y);
}
```

### 6.5 `replaySource.ts`

Pontos que não podem faltar:

- `video.requestVideoFrameCallback` (fallback `requestAnimationFrame` lendo `currentTime`).
- Busca binária: **último frame com `t ≤ currentTime*1000`** (se houver menos de 30 fps, repete o anterior; não interpola).
- `muted playsinline autoplay loop`; ao dar loop, volta a `startAt_s` e **reseta** a lista de alertas exibidos.
- Se autoplay for bloqueado: botão grande "Iniciar".
- Pausar vídeo e canvas quando `document.hidden`.

```ts
export function acharFrame(frames: { t: number }[], tms: number) {
  let lo = 0, hi = frames.length - 1, r = 0;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (frames[m].t <= tms) { r = m; lo = m + 1 } else hi = m - 1 }
  return r;
}
```

### 6.6 Conversão de telemetria da API → `FrameView` (`toFrameView.ts`)

Serve ao `CloudLiveSource` e ao `LocalLiveSource`. Usa os caminhos do `examples/frame.json`:

| `FrameView` | Caminho em `telemetry.frame` |
|---|---|
| `pessoas[].bbox` / `.pe` | `vision.people[].bbox` / `.foot_point` |
| `nivel` da pessoa | mesma regra do B3 (`unassessed_person_ids` → `u`; `risk.risk.person_ids` + red → `r`; senão `y` se pé em polígono amarelo; senão `g`) |
| `zonas` | `risk.zones[]` (`level` → `l`) |
| `carga` / `gancho` | `vision.load.bbox` / `vision.hook.point` (só se `status == "tracking"`) |
| `estado` / `nivel` | `risk.risk.status` / `.level` |
| `tec` | `depth.final_m, prumo_m, gancho_m, fonte_altura, S_gancho_m` + `margem_conservadora_m` |
| `fov` | `fov.*` |

> **Dimensões `w`/`h`:** o frame da API não traz `w/h` no exemplo. A ponte (B10) injeta `w` e `h` do `_calib.json` ao publicar, e o front local lê de uma constante por câmera. Sem isso o overlay do ao vivo desalinha.

---

## B7 — Hub, tela da câmera, alertas e clipe

**Quem:** Front · **Gate:** o alerta de 14,1 s aparece na lista, o botão "Ver clipe" abre o MP4 no modal, e o semáforo do cartão muda ao longo do loop.

1. **Hub:** grade de 4 cartões; miniatura `*.thumb.mp4` em loop; selo; semáforo vindo de `linha_tempo` consultada pelo `currentTime` da miniatura. **Nunca tocar os vídeos grandes juntos.**
2. **Câmera:** vídeo + canvas, faixa de estado grande com `aria-live="polite"`, contadores (Pessoas, Alertas, Carga suspensa/apoiada).
3. **Alertas:** lista com horário, pessoas, sinais, botão "Ver clipe" (`<dialog>` com `<video controls playsinline>`).
4. **Aviso no celular:** botão "Ativar aviso". Ao novo alerta: toast + `navigator.vibrate([200,100,200])` quando existir (iPhone: só toast). A ativação é clique do usuário; **não** pedir permissão automaticamente.
5. **Deduplicação:** `alerts.ts` guarda `event_id`/`id` já exibidos; histórico carregado ao conectar **não** dispara vibração (QA-17 do guia).
6. **Faixa de estado:** `semImagem` ou `indeterminate` ⇒ cinza "Sem imagem" / "Risco não avaliado". **Nunca verde.**

---

## B8 — Modo técnico, Testes, Sobre

**Quem:** Front + Vinicius · **Gate:** números do painel técnico = `resumo.json` do pátio; `resultados.json` revisado por Vinicius.

**Modo técnico** (botão visível, citado no pitch):

- Overlay com ID do rastreador, confiança de nível por cor, zonas, carga, gancho, `unknown` cinza.
- **Leituras do motor** (por frame): altura final, prumo, gancho, `fonte_altura`, `S_gancho_m`, margem conservadora, sinais, FOV (`graus`, `fonte`, `incerteza_graus`, `calibrado`).
- **Resumo da execução** de `resumo`: frames, alertas críticos, fps médio, % indeterminado, ângulo máximo.
- Barra de tempo e velocidade 0,5×/1×/2× — **só aqui**.
- Diagrama fixo: `Câmera → YOLO + rastreador → homografia + geometria 3D → zonas → alerta + clipe → API → celular`.

**Testes** — `public/data/resultados.json` com os números dos relatórios:

- Erro de altura no transporte: **0,076 m** (aceite ≤ 0,15 m), sintético 75°.
- Sem FOV calibrado: gancho em sombra, altura pelo prumo, zona conservadora maior.
- Pátio: **1 alerta** em 14,1 s, dentro do evento real (13,9–19,6 s).
- Sem zona fantasma após o pouso (> 28 s) no run de 75°.
- Rodapé fixo: *"Validado em vídeo sintético e demonstração controlada; não substitui certificação de segurança."*
- Seção A (simulador) com cabeçalho *"Simulação controlada para demonstrar regras do sistema."*

**Sobre:** pipeline + limites (sem precisão/confiança inventadas; nenhuma métrica sem teste; sem afirmar certificação).

---

## B9 — Deploy v1 na Vercel (só estático)

**Quem:** Daniel · **Gate:** abre em **aba anônima**, **celular em 4G (Wi-Fi desligado)**, sem login, hub em < 3 s.

1. `web/vercel.json`:
   ```json
   {
     "headers": [
       { "source": "/media/(.*)", "headers": [{ "key": "Cache-Control", "value": "public, max-age=86400" }] },
       { "source": "/data/(.*)",  "headers": [{ "key": "Cache-Control", "value": "public, max-age=3600" }] },
       { "source": "/(.*)",       "headers": [{ "key": "X-Content-Type-Options", "value": "nosniff" }] }
     ]
   }
   ```
   (Hash routing dispensa `rewrites`.)
2. Criar projeto: Vercel → Add New → Project → importar o repo → **Root Directory: `web`** → framework Vite (build `npm run build`, output `dist`).
3. **Nome do projeto curto** (ex.: `vigia-demo`) → URL de produção `vigia-demo.vercel.app`. **Esta** é a URL do QR. Não usar URL de deployment (`vigia-demo-abc123-...vercel.app`).
4. **Deployment Protection (armadilha):** Project → Settings → Deployment Protection. Garantir que o ambiente **Production** não exige Vercel Authentication. Preview pode ficar protegido; produção não.
5. Deploy: `git push` na branch de produção, ou `vercel --prod` pelo CLI (plano B se o Git falhar).
6. Rodar `python tools/checar_dados.py` **antes** de enviar.
7. Teste em ordem: aba anônima notebook → Android 4G → iPhone 4G → modal de clipe → modo técnico → `#/testes`.
8. Registrar a URL no README. Publicar o **mesmo** `dist` em Netlify e guardar a URL no slide de contingência (não no QR).

---

## B10 — Backend Vercel + ponte PC (ao vivo público)

**Quem:** Daniel (funções e ponte) · Ivan (rodar na mesa) · **Gate:** ligar a ponte → `GET https://vigia-demo.vercel.app/api/live` retorna `{"ok":true, "idade_s": <2}`; desligar a ponte → em ≤ 6 s retorna `stale:true`.

### 10.1 Redis (Upstash via Marketplace)

Vercel → Storage / Marketplace → Upstash Redis → conectar ao projeto. Isso injeta variáveis de ambiente (**confira os nomes**: podem ser `KV_REST_API_URL/KV_REST_API_TOKEN` ou `UPSTASH_REDIS_REST_URL/TOKEN`; o código abaixo lê os dois). Conferir a cota do plano gratuito antes de depender dela.

Adicionar `INGEST_TOKEN` em Settings → Environment Variables (Production) e fazer **novo deploy**.

### 10.2 `web/api/_redis.ts`

```ts
import { Redis } from '@upstash/redis';
export const redis = new Redis({
  url: process.env.UPSTASH_REDIS_REST_URL ?? process.env.KV_REST_API_URL!,
  token: process.env.UPSTASH_REDIS_REST_TOKEN ?? process.env.KV_REST_API_TOKEN!,
});
export function autorizado(req: Request) {
  const a = req.headers.get('authorization') ?? '';
  const esperado = `Bearer ${process.env.INGEST_TOKEN}`;
  if (!process.env.INGEST_TOKEN || a.length !== esperado.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ esperado.charCodeAt(i);
  return d === 0;
}
```

### 10.3 `web/api/ingest.ts` (escrita, só com token)

```ts
import { redis, autorizado } from './_redis';

export async function POST(req: Request) {
  if (!autorizado(req)) return new Response('forbidden', { status: 403 });
  const raw = await req.text();
  if (raw.length > 60_000) return new Response('payload grande', { status: 413 });
  let b: any; try { b = JSON.parse(raw); } catch { return new Response('json inválido', { status: 400 }); }
  const agora = Date.now();
  if (b.frame) {                                           // FrameView compacto, já convertido pela ponte
    await redis.set('live:frame', { ...b.frame, recebido_ms: agora, run_id: b.run_id, cam: b.cam }, { ex: 15 });
  }
  if (Array.isArray(b.alertas)) {                          // alertas novos (dedupe por id no cliente)
    for (const a of b.alertas.slice(0, 10)) await redis.hset('live:alertas', { [String(a.id)]: JSON.stringify(a) });
    await redis.expire('live:alertas', 6 * 3600);
  }
  if (b.run_id) await redis.set('live:run', b.run_id, { ex: 6 * 3600 });
  return Response.json({ ok: true });
}
```

### 10.4 `web/api/live.ts` (leitura pública)

```ts
import { redis } from './_redis';

export async function GET() {
  const frame: any = await redis.get('live:frame');
  const alertasMap = (await redis.hgetall('live:alertas')) as Record<string, any> | null;
  const alertas = Object.values(alertasMap ?? {}).map(v => (typeof v === 'string' ? JSON.parse(v) : v))
    .sort((a: any, b: any) => a.t - b.t);
  const idade_s = frame ? (Date.now() - frame.recebido_ms) / 1000 : null;
  const stale = idade_s === null || idade_s >= 5.2;        // mesmo limiar da API do motor
  return new Response(JSON.stringify({ ok: true, frame: stale ? null : frame, stale, idade_s, alertas }), {
    headers: {
      'content-type': 'application/json',
      // o CDN junta todos os jurados em ~1 consulta/s ao Redis
      'cache-control': 'public, s-maxage=1, stale-while-revalidate=2',
    },
  });
}
```

Decisões importantes:

- **`stale` ⇒ `frame: null`**: o cliente não tem como mostrar "seguro" com dado velho.
- **TTL de 15 s** no frame: se a ponte morrer, o dado some sozinho.
- Cache de 1 s no CDN protege o Redis e a cota, mesmo com muitos celulares.
- Nenhum dado pessoal: só IDs de rastreador, caixas e zonas.

### 10.5 `bridge/vigia_bridge.py` (roda no PC, ambiente da API)

```python
#!/usr/bin/env python3
"""Ponte PC -> Vercel. Lê a API local e publica FrameView + alertas por HTTPS de saída.
Uso:
  set VIGIA_INGEST_URL=https://vigia-demo.vercel.app/api/ingest
  set VIGIA_INGEST_TOKEN=...
  python bridge/vigia_bridge.py --cam mesa-ao-vivo --w 640 --h 480
"""
import argparse, os, time, json, sys
import requests

API = "http://127.0.0.1:8000/api/v1"
S = requests.Session()

def get(path, **params):
    r = S.get(f"{API}/{path}", params=params, timeout=2.0)
    r.raise_for_status()
    return r.json()

def run_ativo(cam):
    runs = get("runs")
    runs = runs if isinstance(runs, list) else runs.get("runs", runs.get("items", []))
    cand = [r for r in runs if r.get("camera_id") == cam and not r.get("finished_at")]
    return max(cand, key=lambda r: r["created_at"]) if cand else None

def dentro(pt, polys):
    x, y = pt
    for poly in polys:
        ok, n = False, len(poly)
        for i in range(n):
            x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
                ok = not ok
        if ok: return True
    return False

def para_view(fr, w, h):
    v, rk = fr.get("vision", {}), fr.get("risk", {}); rr = rk.get("risk", {}); dep = fr.get("depth") or {}
    verm = set(rr.get("person_ids", [])) if rr.get("level") == "red" else set()
    nao = set(rk.get("unassessed_person_ids", []))
    zonas = [{"l": "r" if z["level"] == "red" else "y",
              "poly": [[[round(x), round(y)] for x, y in p] for p in z["polygon"]]} for z in rk.get("zones", [])]
    amar = [p for z in zonas if z["l"] == "y" for p in z["poly"]]
    pes = []
    for p in v.get("people", []):
        n = "u" if p["id"] in nao else "r" if p["id"] in verm else "y" if dentro(p["foot_point"], amar) else "g"
        pes.append({"id": p["id"], "bbox": [round(c) for c in p["bbox"]], "pe": [round(c) for c in p["foot_point"]], "nivel": n})
    ld, hk = v.get("load") or {}, v.get("hook") or {}
    return {"t": fr["timestamp_ms"], "w": w, "h": h, "pessoas": pes, "zonas": zonas,
            "carga": ld.get("bbox") if ld.get("status") == "tracking" else None,
            "gancho": hk.get("point") if hk.get("status") == "tracking" else None,
            "estado": rr.get("status"), "nivel": rr.get("level", "none"), "sinais": rk.get("signals", []),
            "tec": {"z": dep.get("final_m"), "zp": dep.get("prumo_m"), "zg": dep.get("gancho_m"),
                    "src": dep.get("fonte_altura"), "S": dep.get("S_gancho_m"), "m": fr.get("margem_conservadora_m")},
            "fov": {k: (fr.get("fov") or {}).get(k) for k in ("graus", "fonte", "calibrado", "incerteza_graus", "aviso")},
            "semImagem": False}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", default="mesa-ao-vivo"); ap.add_argument("--w", type=int, required=True)
    ap.add_argument("--h", type=int, required=True); ap.add_argument("--hz", type=float, default=2.0)
    a = ap.parse_args()
    url, tok = os.environ["VIGIA_INGEST_URL"], os.environ["VIGIA_INGEST_TOKEN"]
    hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    vistos, run = set(), None
    while True:
        t0 = time.time()
        try:
            if not run: run = run_ativo(a.cam)
            if run:
                rid = run["run_id"]
                lt = get("telemetry/latest", run_id=rid)
                corpo = {"run_id": rid, "cam": a.cam, "alertas": []}
                if not lt.get("stale") and not lt.get("run_finished"):
                    corpo["frame"] = para_view(lt["telemetry"]["frame"], a.w, a.h)
                for rec in get("alerts", run_id=rid, limit=20):
                    if rec["event_id"] not in vistos:
                        vistos.add(rec["event_id"]); e = rec["event"]
                        corpo["alertas"].append({"id": rec["event_id"], "t": e["timestamp_ms"], "pessoas": e["person_ids"],
                                                 "nivel": e["level"], "sinais": e.get("signals", []), "clip": None})
                if "frame" in corpo or corpo["alertas"]:
                    r = S.post(url, headers=hdr, data=json.dumps(corpo), timeout=3.0)
                    if r.status_code != 200: print("ingest", r.status_code, r.text[:80])
                if lt.get("run_finished"): run = None
        except Exception as e:                      # nunca derruba o loop; só registra
            print("ponte:", type(e).__name__, e); run = None
        time.sleep(max(0.0, 1.0 / a.hz - (time.time() - t0)))

if __name__ == "__main__":
    main()
```

Notas:

- A ponte **só lê** a API local e **só escreve** em `/api/ingest`. A API (porta 8000) continua em `127.0.0.1`, **nunca exposta**.
- Se a API local ou a internet cair, a ponte só registra e tenta de novo; o motor não é afetado.
- `hz = 2` basta (o front interpola visualmente; o aviso nasce do alerta, não do frame).
- Ligar a ponte **só quando a demo começar** (poupa cota e reduz ruído).
- O parâmetro `--cam` precisa bater com o `--camera-id` usado no motor (`mesa-ao-vivo` no plano original).

---

## B11 — Clipes dos alertas ao vivo (COULD)

**Quem:** Daniel · **Gate:** alerta ao vivo na Vercel mostra "Ver clipe" e o MP4 toca no celular em 4G.

Sem este bloco, o alerta ao vivo no link público aparece **sem** botão de clipe (mostrar "clipe disponível no notebook da mesa"). O alerta continua válido.

1. Rota `web/api/clip.ts` (POST com token, recebe MP4 ≤ ~4 MB — a Vercel limita o corpo de funções, **conferir o limite atual**; clipes a 480p, 3–5 s cabem):
   ```ts
   import { put } from '@vercel/blob';
   import { redis, autorizado } from './_redis';
   export async function POST(req: Request) {
     if (!autorizado(req)) return new Response('forbidden', { status: 403 });
     const id = new URL(req.url).searchParams.get('id'); if (!id || !/^[\w-]{1,64}$/.test(id)) return new Response('id', { status: 400 });
     const buf = await req.arrayBuffer(); if (buf.byteLength > 4_000_000) return new Response('grande', { status: 413 });
     const b = await put(`clipes/${id}.mp4`, buf, { access: 'public', contentType: 'video/mp4', addRandomSuffix: true });
     const raw = await redis.hget('live:alertas', id);
     if (raw) { const a = typeof raw === 'string' ? JSON.parse(raw) : raw; a.clip = b.url; await redis.hset('live:alertas', { [id]: JSON.stringify(a) }); }
     return Response.json({ ok: true, url: b.url });
   }
   ```
   Criar um **Blob store** no projeto (Storage → Blob) e conferir a variável `BLOB_READ_WRITE_TOKEN`.
2. Na ponte: depois de postar um alerta novo, tentar `GET /alerts/{event_id}/clip?run_id=...` (o clipe pode estar em gravação ⇒ **404 = tentar de novo em 2 s, até 10 vezes**), recodificar para 480p se necessário e `POST /api/clip?id=<event_id>` com o mesmo Bearer.
3. O front já abre `alerta.clip` no `clipModal` — não muda nada.

---

## B12 — Vídeo ao vivo anotado (COULD)

**Quem:** Daniel/Ivan · **Gate:** `<img src="/live/stream.mjpg">` mostra o quadro anotado no notebook com atraso < 1 s.

A API **não tem stream** (limitação documentada no guia). Opções, na ordem de preferência:

| Plano | O que é | Quando |
|---|---|---|
| **A** | Thread no motor serve o quadro já anotado (`rendering.py`) em MJPEG local; o front local mostra `<img>` | Preferido para o **notebook da mesa**. 1–2 h, é código novo no motor |
| **B** | `<img>` direto do IP Webcam + canvas com telemetria da API; slider de atraso (0,3–0,8 s) no modo técnico | Só se a calibração for **sem lente** (senão desalinha) |
| **C** | Janela OpenCV do motor ao lado do site | Garantia final, 0 h |

**Vídeo ao vivo no link público: não.** Vai só telemetria. O cartão público mostra o **overlay sobre fundo escuro com grade** (vista da câmera sem imagem), rotulado "AO VIVO · telemetria". Isso é honesto, funciona sem upload de vídeo e ainda prova a IA.

**Decisão até quinta 10h:** A estável? senão B ou C. Não improvisar na mesa.

---

## B13 — Front do ao vivo e máquina de estados

**Quem:** Front · **Gate (o teste que importa):** conectar a ponte → cartão AO VIVO; **derrubar o app do celular** → "SEM IMAGEM" em ≤ 6 s; reconectar → volta; **nunca** aparece "Monitorando" com dado velho.

### 13.1 Qual fonte usar

```ts
const host = location.hostname;
const local = location.protocol === 'http:' && /^(localhost|127\.0\.0\.1)$/.test(host);
// local     -> LocalLiveSource (http://127.0.0.1:8000, mesmo notebook, sem internet)
// público   -> CloudLiveSource (fetch('/api/live'), mesma origem)
// NUNCA sondar 127.0.0.1 a partir do site público
```

`CloudLiveSource`: `fetch('/api/live', {cache:'no-store'})` a cada **500 ms**, com `AbortSignal.timeout(2500)`. `LocalLiveSource`: `GET /runs` (achar o run da câmera) → `telemetry/latest?run_id=` a cada 200 ms → `status` e `alerts` a cada 1 s.

### 13.2 Estados do cartão ao vivo

| Condição | Cartão | Faixa na câmera |
|---|---|---|
| `/api/live` falha ou timeout | cinza "SEM IMAGEM" | Sem imagem |
| `frame == null` / `stale:true` | cinza "SEM IMAGEM" | Sem imagem. **Não** mostra "seguro" e **não zera** os alertas já exibidos |
| `frame` presente | AO VIVO, semáforo de `frame.nivel` | normal |
| `estado == "indeterminate"` | cinza | "Risco não avaliado" |

Fallback visual quando SEM IMAGEM: mostrar o loop `cam-equipe` com o selo **REPRODUÇÃO** (nunca "AO VIVO") e legenda "câmera ao vivo indisponível". Se `cam-equipe` não existir, só o cartão cinza.

### 13.3 Dedupe

`alerts.ts` usa o `id` do alerta como chave; ao reconectar, o histórico entra na lista **sem** vibrar nem toast.

---

## B14 — QA ponta a ponta

**Quem:** Todos · **Gate:** todos os itens abaixo `OK`, com data, aparelho e navegador registrados.

Os IDs QA-xx vêm do roteiro do guia do Ivan; os WEB-xx são novos.

| ID | Teste | Esperado |
|---|---|---|
| WEB-01 | Aba anônima, desktop | Hub < 3 s, sem login Vercel |
| WEB-02 | Android 4G (Wi-Fi off) | Vídeo toca, overlay alinhado, vibra no alerta |
| WEB-03 | iPhone 4G | Autoplay ok (ou botão "Iniciar"), toast sem vibrar |
| WEB-04 | Pátio em loop | 1 alerta ~14 s, clipe abre, nenhum alerta após 28 s |
| WEB-05 | Modo técnico | Caixas + IDs + zonas + altura + FOV + resumo |
| WEB-06 | `#/testes` | Seções A (rotulada simulação) e B (números reais) |
| WEB-07 | POST em `/api/ingest` **sem** token | 403 |
| WEB-08 | POST em `/api/ingest` **com** token e payload > 60 KB | 413 |
| WEB-09 | `/api/live` sem ponte | `stale:true`, `frame:null` |
| WEB-10 | Ponte ligada, motor com simulador (`scripts/simulate_api.py --keep-open`) | Cartão AO VIVO, alerta aparece, sem duplicata |
| WEB-11 | Parar o motor / matar o app do celular | SEM IMAGEM em ≤ 6 s (QA-11) |
| WEB-12 | Tirar a internet do PC (cortar hotspot 30 s) e religar | Ponte volta sozinha; motor não trava (QA-12) |
| WEB-13 | Muitos celulares ao mesmo tempo (5 abas) | `/api/live` responde rápido; Redis sem estourar |
| WEB-14 | Nenhum segredo no bundle | `grep -r INGEST_TOKEN web/dist` retorna vazio |
| QA-10 | Carga perdida | "Risco não avaliado", não verde |
| QA-17 | Reconectar | Histórico sem vibração repetida |
| QA-18 | Clipe indisponível | Mensagem de espera, sem quebrar |

Se algum WEB-0x falhar, **não** seguir para B15.

---

## B15 — Deploy final, QR, PDF e OPIN (**antes das 11h**)

**Quem:** Todos · **Gate:** link e PDF enviados na OPIN, confirmação vista.

1. `python tools/checar_dados.py` → OK.
2. `cd web && npm ci && npm run build` sem erros.
3. Deploy de produção. Conferir a URL em aba anônima.
4. **QR:** `python tools/qr.py https://vigia-demo.vercel.app` → `qr.png` (correção **Q**, 1200 px, margem 4 módulos). No slide 1 e no último, mínimo 6 cm.
   ```python
   # tools/qr.py
   import sys, qrcode
   q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=30, border=4)
   q.add_data(sys.argv[1]); q.make(fit=True); q.make_image().save("qr.png")
   ```
5. Testar o QR **do PDF**, projetado/impresso, a 2–3 m, em Android e iPhone.
6. Conferir o PDF no celular (fontes, QR nítido).
7. Enviar link + PDF **só pela OPIN**.
8. **Congelar.** Qualquer mudança depois só vale se refizer a seção B14 (WEB-01 a WEB-06 no mínimo).

---

## B16 — Dia do evento: pré-voo e runbook

**Quem:** Ivan (lidera) · **Gate:** `#/status` verde.

### 16.1 Antes de sair

- Notebook com: repositório, `.venv-api`, ambiente do motor, `web/dist` (build), `yolo26n.pt`, `lente_camera.json`, vídeos, `.env` com `INGEST_TOKEN`.
- `npm run preview -- --host 127.0.0.1 --port 5173` testado **offline**.
- Roteador/hotspot **da equipe**; celular-câmera em tripé com carregador.

### 16.2 Ordem de ligar (18h30)

1. Hotspot da equipe; notebook e celular-câmera na **mesma** rede.
2. Celular: IP Webcam, 640×480, 8–10 fps, tela ligada, sem economia de bateria. Testar `http://<IP_CEL>:8080/video` no VLC.
3. Terminal 1: API → `iniciar-api.bat` (sem `--reload`, sem múltiplos workers).
4. Terminal 2: motor com `--api-url http://127.0.0.1:8000 --camera-id mesa-ao-vivo --calib-nome celular-wifi --reusar-calib --largura-carga <medida real>`.
5. Calibrar (ArUco no chão + tabuleiro p/ lente). **Mexeu no tripé → recalibrar.**
6. Terminal 3: ponte (`--cam mesa-ao-vivo --w 640 --h 480`).
7. Conferir: `https://vigia-demo.vercel.app/#/status` e `.../api/live` com `idade_s < 2`.
8. Notebook mostra o site local; **um celular da equipe** abre o link público em 4G para confirmar que o ao vivo chega fora da rede.

### 16.3 `#/status` (não linkada no hub)

Verde/vermelho para: dados carregados (`manifest.json`, JSONs) + versão · vídeos tocam (autoplay) · `/api/live` (idade do último quadro < 2 s) · API local `health` (só modo local) · fps do canvas > 24 · hora da última verificação.

### 16.4 Ordem de desligar

Ponte → motor → API → fechar hotspot. A ponte para **antes** do motor para não publicar estado quebrado.

### 16.5 Se algo falhar na mesa

| Falha | Ação |
|---|---|
| Ponte/internet cai | Cartão vira SEM IMAGEM sozinho. Usar o notebook em modo local (`127.0.0.1`) |
| Ao vivo instável | Plano C (janela OpenCV) + cartão SEM IMAGEM, e **usar isso como argumento**: o sistema recusa mostrar "seguro" sem dado |
| Link público fora | Netlify (slide de contingência) → `npm run preview` local |
| Autoplay bloqueado | Botão "Iniciar" |

---

## Roteiro do pitch (4 min)

Problema (30 s) → hub: `cam-patio` com alerta e clipe (90 s) → **modo técnico: "aqui está a IA"** (60 s) → ao vivo na nossa mesa (30 s) → limites e próximos passos (30 s).

| Quem | Domina e explica |
|---|---|
| Vinicius | Homografia, altura (prumo/gancho), zonas, FOV e limitações |
| Ivan | GPU, câmera ao vivo, calibração em campo, fps, pré-voo |
| Daniel | API, telemetria, ponte, alertas/evidência, contratos |
| Todos | Fluxo de 3 telas, o que é replay e o que é ao vivo, limites honestos |

---

## Apêndice A — Variáveis de ambiente

| Variável | Onde | Para quê | Segredo? |
|---|---|---|---|
| `INGEST_TOKEN` | Vercel (Production) | Autoriza `POST /api/ingest` e `/api/clip` | **Sim** |
| `UPSTASH_REDIS_REST_URL` / `_TOKEN` (ou `KV_REST_API_*`) | Vercel, injetadas pela integração | Redis | **Sim** |
| `BLOB_READ_WRITE_TOKEN` | Vercel, injetada pelo Blob store | Upload de clipes | **Sim** |
| `VIGIA_INGEST_URL` | PC (shell) | URL de ingest da ponte | Não |
| `VIGIA_INGEST_TOKEN` | PC (shell) | Mesmo valor de `INGEST_TOKEN` | **Sim** |
| `VIGIA_API_URL` / `VIGIA_CAMERA_ID` | PC (motor) | Já existem no motor | Não |

Regra: **nada de segredo em variável `VITE_`** (vai para o bundle do navegador).

## Apêndice B — Problemas comuns

| Sintoma | Causa provável | Ação |
|---|---|---|
| Jurado vê login da Vercel | Deployment Protection em Production ou URL de deployment no QR | B9 passo 3–4 |
| `/api/live` sempre `stale` | Ponte parada, `INGEST_TOKEN` diferente, `--cam` ≠ `camera_id` do motor | Ver log da ponte (`ingest 403`?) |
| 404 em `telemetry/latest` | Run novo sem frame ainda | Tratar como "conectando" |
| 404 no clipe | Ainda gravando | Retentar 2 s × 10 |
| Overlay desalinhado | `meta.w/h` errado ou vídeo sem correção de lente | B3 nota e 3.3 |
| Overlay ao vivo desalinhado | `--w/--h` da ponte ≠ resolução usada pelo motor | Passar os valores reais |
| HTTP 409/422 no publicador | Frame menor/conflitante ou payload inválido | QA-05/06 do guia |
| `WinError 10048` | Porta 8000 ocupada | `Get-NetTCPConnection -LocalPort 8000` |
| Vídeo não toca no iPhone | Falta `muted playsinline` ou `faststart` | Revisar `<video>` e ffmpeg |
| Função Vercel dá 500 | Variável faltando / novo deploy não feito após criar variável | Logs da função no painel |

## Apêndice C — Alternativa: túnel + proxy (do guia do Ivan)

Só se o Redis não funcionar. Mantém `POST` local e expõe leitura por túnel com política (ngrok `basic-auth` + `deny` para escrita), com proxy server-side na Vercel e **allowlist de rotas**. Por que **não** é o caminho principal:

- Exige o PC **receber** conexões da internet (superfície de ataque, depende do plano/credenciais do ngrok).
- O guia registra que o túnel autenticado **não foi testado** por quem escreveu.
- Cota gratuita do ngrok citada no guia: 20 mil requisições/mês — polling de vários jurados consome rápido.
- Wi-Fi de evento que isola dispositivos não atrapalha a ponte (só saída), mas pode atrapalhar o celular-câmera → por isso hotspot próprio em ambos os casos.

## Apêndice D — O que **não** fazer

- Não publicar a porta 8000 (a API não tem autenticação nem CORS).
- Não usar `--fov-confirmado` em vídeo cujo FOV não foi medido.
- Não chamar de "AO VIVO" nada que seja gravação.
- Não afirmar precisão, confiança ou certificação; nenhum número de GPU/latência externa foi validado ainda — medir antes de citar.
- Não alterar cálculos de risco para "caber na interface".
- Não pedir login, câmera, localização ou rede local ao jurado.
- Não adicionar funcionalidade depois do B15.

## Apêndice E — Definition of Done

- [ ] Produção da Vercel abre em aba anônima e em 4G (Android e iPhone), sem login nem permissão.
- [ ] `cam-patio`: 1 alerta em ~14 s, clipe abre, nenhum alerta após 28 s.
- [ ] `cam-offshore` com decisão do B5 registrada.
- [ ] Modo técnico: YOLO + IDs + zonas + altura + FOV + resumo.
- [ ] `#/testes` com A (simulação rotulada) e B (números reais) e `#/sobre` com limites.
- [ ] `/api/ingest` recusa sem token (403); nenhum segredo no bundle.
- [ ] Ao vivo: AO VIVO com a ponte ligada; SEM IMAGEM em ≤ 6 s quando cai; nunca "seguro" com dado velho.
- [ ] QR lido a 2–3 m; PDF e link enviados só pela OPIN antes das 11h.
- [ ] Cópia local (`dist` + motor) testada **offline** com hotspot.
- [ ] Cada integrante explica sua parte sem olhar o roteiro.
