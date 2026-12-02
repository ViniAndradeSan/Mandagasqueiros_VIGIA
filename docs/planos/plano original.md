# V.I.G.I.A. — Plano de produção web (Demo Day 03/12)

Documento de execução. Objetivo: ter, até **quinta 03/12 às 12h**, um link público, interativo e sem permissões que mostre o V.I.G.I.A. funcionando com **dados reais do motor**, mais uma **câmera ao vivo** na mesa da equipe.

---

## 0. Regras do evento que mandam no projeto

| Regra da organização | Consequência técnica |
|---|---|
| Link do protótipo na OPIN até quinta 12h; sem prorrogação | Deploy final **até 11h**; 12h é só margem |
| Não vale vídeo ou imagem da solução; tem que ser interativo | O hub, o modo técnico e os testes são clicáveis; o vídeo é parte da interface, não a entrega |
| Acesso público, sem pedir permissão | Sem login, sem pedir câmera/localização/rede local ao jurado |
| Avaliação prévia: qualidade, fluxo, desafio, **evidência de IA** | Modo técnico mostrando YOLO, IDs, geometria 3D, altura, FOV; alertas com clipe |
| QR Code no PDF; PDF só pela OPIN | QR com URL curta e **testado**; PDF conferido no celular antes de enviar |
| Chegada 18h30, início 19h; mesas com notebook próprio | Pré-voo da câmera ao vivo no local, com hotspot próprio |
| Surpresas; todos explicam | Cada integrante domina uma tela (ver seção 12) |

**Princípio de projeto:** o link público **nunca** depende de Python, GPU, câmera ou rede local. Tudo que for ao vivo é camada extra que desliga sozinha.

---

## 1. O que o jurado vai ver (produto)

### 1.1 Mapa de telas

```
#/                    Hub de câmeras (4 cartões)
#/cam/<id>            Tela da câmera (operador)  [+ modo técnico]
#/testes              Testes: cenários simulados + resultados medidos
#/sobre               Como funciona (pipeline) e limites — 1 tela curta
#/status              Pré-voo (uso interno da equipe)
```

### 1.2 Hub de câmeras

Quatro cartões em grade. Cada cartão: miniatura em loop, nome, local, semáforo (Monitorando / Aviso / Alerta / Sem imagem) e selo (**REPRODUÇÃO** ou **AO VIVO**).

| ID | Nome no cartão | Fonte | Papel na demo |
|---|---|---|---|
| `cam-offshore` | Convés offshore | `ine.mp4` processado | Atende o desafio Petrogas (cena real) |
| `cam-patio` | Pátio de testes | `sintetico(1).mp4`, FOV 75° confirmado | **Cena principal**: 1 alerta correto em 14,1 s, apoio depois de 28 s |
| `cam-equipe` | Bancada da equipe (gravada) | Vídeo gravado por nós quinta cedo e processado | Prova que o motor roda na nossa cena |
| `cam-ao-vivo` | Mesa da equipe | Câmera IP + motor local | **AO VIVO** só no notebook; no link público fica "SEM IMAGEM" |

Cada cartão gravado começa em um instante diferente (`startAt_s`) para que o hub mostre estados distintos ao mesmo tempo (um verde, um amarelo, um vermelho).

### 1.3 Tela da câmera (modo operador)

- Vídeo com overlay: zonas vermelha/amarela, pessoas (cor pelo nível), carga e gancho.
- Faixa de estado grande (Monitorando / Zona amarela / ALERTA / Sem imagem) com `aria-live`.
- Três contadores: Pessoas, Alertas, Carga (suspensa/apoiada).
- Lista **Alertas com evidência**: horário, pessoas, sinais, botão **Ver clipe** (abre o MP4 gerado pelo motor num modal).
- Selo REPRODUÇÃO / AO VIVO no canto do vídeo. Reproduz em loop, sem barra de tempo.
- **Aviso no celular:** botão "Ativar aviso". Ao ocorrer um alerta, toast + `navigator.vibrate([200,100,200])` (Android; no iPhone só o toast).

### 1.4 Modo técnico (botão "Informações técnicas")

Liga as camadas que provam a IA. Deve ficar **bem visível** e ser citado no pitch.

- Caixas do YOLO com **ID do rastreador** e confiança de nível (cor).
- Zonas (polígonos do motor), carga (bbox), gancho (ponto), pessoas `unknown` em cinza.
- Painel **Leituras do motor** (por frame): altura final `depth.final_m`, prumo `prumo_m`, gancho `gancho_m`, `fonte_altura`, `S_gancho_m`, `margem_conservadora_m`, sinais (`signals`), FOV (`graus`, `fonte`, `incerteza_graus`, `calibrado`).
- Painel **Resumo da execução** (de `resumo.json`): frames, alertas críticos, fps médio do motor, % indeterminado, ângulo máximo.
- Barra de tempo e velocidade (0,5×/1×/2×) — só aqui.
- Mini-diagrama fixo: `Câmera → YOLO + rastreador → homografia + geometria 3D → zonas → alerta + clipe → API → celular`.

### 1.5 Testes (botão "Ver testes")

Duas seções, com rótulos honestos:

**A) Cenários simulados (Laboratório)** — o seu simulador JS atual, mantido: intrusão, passa perto, balanço, sem imagem. Cada um com "O que prova" e linha do tempo. Cabeçalho: *"Simulação controlada para demonstrar regras do sistema."*

**B) Resultados medidos (motor real)** — cartões estáticos com números dos relatórios:
- Erro de altura no transporte: **0,076 m** (aceite ≤ 0,15 m), sintético 75°.
- Sem FOV calibrado: gancho em sombra; altura pelo prumo; zona conservadora maior.
- Alertas no pátio: **1** (14,1 s), dentro do evento real (13,9–19,6 s).
- Sem zona fantasma após o pouso (>28 s) no run de 75°.
- Limite explícito: *"Validado em vídeo sintético e demonstração controlada; não substitui certificação de segurança."*

---

## 2. Arquitetura

```
                 ┌───────────────────────── OFFLINE (Python, PC do Ivan/Vinicius) ────────────────────────┐
 ine.mp4 ──┐     │ demo_integrada_v3.py --headless --dump  →  frames.jsonl, alertas.json, resumo.json,   │
 sint.mp4 ─┼───► │                                            clipes/*.mp4, <nome>_calib.json            │
 equipe.mp4┘     └───────────────────────────────────┬───────────────────────────────────────────────────┘
                                                     │ tools/exportar_web.py (+ ffmpeg)
                                                     ▼
                                   web/public/media/*.mp4   web/public/data/*.json   (estático)
                                                     │
                      ┌──────────────────────────────┴──────────────────────────────┐
                      ▼                                                             ▼
        LINK PÚBLICO (Cloudflare Pages, HTTPS)                      NOTEBOOK NA MESA (http://127.0.0.1)
        mesmo build; só replay                                      mesmo build + modo ao vivo
        cartão ao vivo = SEM IMAGEM                                 celular(IP Webcam) → motor → API :8000
                                                                    front lê /api/v1/telemetry/latest
```

**Regra central:** existe **um único desenhista de overlay** (`overlay.ts`). Ele recebe um objeto `FrameView` e desenha. Replay e ao vivo apenas produzem `FrameView` de fontes diferentes.

---

## 3. Stack e decisões

| Item | Decisão | Motivo |
|---|---|---|
| Linguagem | **TypeScript** | Contratos tipados evitam erro de campo na véspera |
| Build | **Vite** (vanilla TS; React só se a equipe já preferir) | Zero config, build estático |
| UI | HTML + CSS do seu protótipo atual (tokens, fontes Barlow/IBM Plex) | Já está bom; reaproveitar |
| Render | `<video>` + `<canvas>` sobreposto | Leve, funciona em celular |
| Hospedagem pública | **Cloudflare Pages** (ou Netlify/Vercel como plano B) | Estático, HTTPS, rápido; vocês já usam Cloudflare |
| Ao vivo | Notebook local, **mesma origem HTTP** | Evita CORS, túnel e mixed content |
| Backend público | **Nenhum** | Não há o que quebrar |

---

## 4. Estrutura do repositório `web/`

```
web/
  index.html
  vite.config.ts
  package.json
  public/
    _headers                    # cache e tipos
    media/
      cam-offshore.mp4          # fundo (já com correção de lente, se houver)
      cam-offshore.thumb.mp4    # 360p, 8–10 s, ~400 KB
      cam-patio.mp4  cam-patio.thumb.mp4
      cam-equipe.mp4 cam-equipe.thumb.mp4
      clipes/<cam>_alerta_01.mp4
    data/
      manifest.json
      cam-offshore.json  cam-patio.json  cam-equipe.json
      resultados.json           # números do relatório (seção 1.5-B)
  src/
    main.ts                     # roteador por hash
    types.ts                    # FrameView, CamMeta, Alert, Telemetry (seção 5)
    core/
      frameSource.ts            # interface FrameSource
      replaySource.ts           # lê data/<cam>.json + sincroniza com <video>
      liveSource.ts             # polling da API local
      state.ts                  # estado do semáforo a partir de FrameView
      alerts.ts                 # detecção de novo alerta, toast, vibrate
    ui/
      hub.ts  camera.ts  tests.ts  about.ts  status.ts
      overlay.ts                # canvas: zonas, pessoas, carga, gancho
      techPanel.ts              # leituras, resumo, camadas
      clipModal.ts
    sim/
      sim.ts                    # seu simulador atual (JS) isolado como módulo
    styles.css
tools/                          # Python
  exportar_web.py
  gerar_thumbs.sh
  qr.py
  checar_dados.py
```

---

## 5. Contratos de dados

### 5.1 `manifest.json`

```json
{
  "versao": "2026-12-03",
  "cameras": [
    {"id":"cam-offshore","nome":"Convés offshore","local":"Plataforma — içamento","modo":"replay",
     "dados":"data/cam-offshore.json","startAt_s":6},
    {"id":"cam-patio","nome":"Pátio de testes","local":"Área de içamento","modo":"replay",
     "dados":"data/cam-patio.json","startAt_s":9},
    {"id":"cam-equipe","nome":"Bancada da equipe","local":"Mesa Hack IA++","modo":"replay",
     "dados":"data/cam-equipe.json","startAt_s":0},
    {"id":"cam-ao-vivo","nome":"Mesa da equipe","local":"AO VIVO","modo":"ao_vivo",
     "fallback":"cam-equipe"}
  ]
}
```

### 5.2 `data/<cam>.json` (exportado, compacto)

```json
{
  "meta": {
    "id":"cam-patio","video":"media/cam-patio.mp4","thumb":"media/cam-patio.thumb.mp4",
    "w":1920,"h":1080,"fps":30,"duracao_s":32.0,
    "fov":{"graus":75.0,"fonte":"confirmado","calibrado":true,"incerteza_graus":2.0},
    "motor":{"modelo":"yolo26n.pt","imgsz":928,"device":"cpu","fps_medio":4.7}
  },
  "frames": [
    {"t":0,"p":[[3,145,170,170,245,157,245,"g"]],
     "z":[{"l":"r","poly":[[[110,210],[210,210],[210,270],[110,270]]]},
          {"l":"y","poly":[[[80,190],[240,190],[240,290],[80,290]]]}],
     "L":[100,100,200,170],"H":[150,60],
     "st":"monitoring","lv":"green","ids":[],"sg":[],
     "d":{"z":0.80,"zp":0.80,"zg":null,"src":"prumo","S":null},"m":0.12}
  ],
  "alertas":[
    {"id":"alerta_01","t":14100,"pessoas":[4],"nivel":"red","sinais":["strong_sway"],
     "raio_balanco_m":2.4,"assessment":"geo3d_pendulum+scale","clip":"media/clipes/cam-patio_alerta_01.mp4"}
  ],
  "resumo": {"frames":960,"alertas_criticos":1,"fps_medio":4.7,"pct_indeterminado":0.0,"angulo_max_deg":5.9},
  "linha_tempo":[[0,13900,"ok"],[13900,19600,"red"],[19600,28000,"ok"],[28000,32000,"apoiada"]]
}
```

Campos de `frames[]` (nomes curtos para reduzir tamanho):

| Campo | Origem no `frames.jsonl` (= `FrameTelemetry`) | Observação |
|---|---|---|
| `t` | `timestamp_ms` | ms desde o início do vídeo |
| `p[]` | `vision.people[]` | `[id,x1,y1,x2,y2,fx,fy,nivel]`; nível `r/y/g/u` calculado pelo export: `u` se o id está em `unassessed_person_ids`, `r` se em `risk.risk.person_ids` com nível red |
| `z[]` | `risk.zones[]` | `l`=`r`/`y`; `poly` é **lista de polígonos** (cada um lista de `[x,y]`) |
| `L` | `vision.load.bbox` | `null` se `status != tracking` |
| `H` | `vision.hook.point` | idem |
| `st` / `lv` | `risk.risk.status` / `.level` | `monitoring` \| `intrusion_detected` \| `indeterminate` |
| `ids` | `risk.risk.person_ids` | |
| `sg` | `risk.signals` | `strong_sway` \| `people_grouped` \| `load_descending_fast` |
| `d` | `depth` | `z`=`final_m`, `zp`=`prumo_m`, `zg`=`gancho_m`, `src`=`fonte_altura`, `S`=`S_gancho_m` |
| `m` | `margem_conservadora_m` | |

Arredondar coordenadas para inteiro e tempos para ms. Meta: ≤ 600 KB por câmera (o Cloudflare ainda comprime com gzip/brotli).

> **Tarefa 0 (10 min):** conferir se o `frames.jsonl` do `--dump` tem exatamente o formato de `examples/frame.json`. Rodar `head -n 1 frames.jsonl | python -m json.tool`. Se houver diferença, ajustar **só** `exportar_web.py`; o front não muda.

### 5.3 `FrameView` (o que o overlay consome)

```ts
export type Nivel = 'r' | 'y' | 'g' | 'u';
export interface FrameView {
  t: number;                           // ms
  w: number; h: number;                // espaço de coordenadas do frame
  pessoas: { id:number; bbox:[number,number,number,number]; pe:[number,number]; nivel:Nivel }[];
  zonas: { l:'r'|'y'; poly:[number,number][][] }[];
  carga: [number,number,number,number] | null;
  gancho: [number,number] | null;
  estado: 'monitoring'|'intrusion_detected'|'indeterminate';
  nivel: 'green'|'yellow'|'red'|'none';
  sinais: string[];
  tec: { z?:number; zp?:number; zg?:number|null; src?:string; S?:number|null; m?:number };
  semImagem: boolean;
}
export interface FrameSource {
  frameAt(tms:number): FrameView | null;   // replay
  onFrame?(cb:(f:FrameView)=>void): void;  // live
}
```

---

## 6. Pipeline Python offline (quem roda o motor)

### 6.1 Rodar o motor em cada vídeo

```powershell
# sintético, FOV 75° confirmado (lente removida do calib para o --fov valer)
python demo_integrada_v3.py --video "sintetico(1).mp4" --headless --reusar-calib --dump `
  --saida web_saida\patio --fov 75 --fov-confirmado --device cuda

# real offshore (FOV desconhecido: gancho em sombra, zona conservadora)
python demo_integrada_v3.py --video ine.mp4 --headless --reusar-calib --dump `
  --saida web_saida\offshore --device cuda
```

- `--device cuda` na RTX do Ivan; se falhar, `cpu` (já validado).
- **Não** usar `--fov-confirmado` em vídeo cujo FOV não foi medido.
- Cena da equipe: calibrar primeiro com tabuleiro (`calibrar_lente.py`) e ArUco (`gerar_marcadores.py`), depois processar o vídeo gravado.

### 6.2 `tools/exportar_web.py` — o que ele faz

1. Lê `frames.jsonl`, `alertas.json`, `resumo.json`, `<nome>_calib.json`.
2. Gera `data/<cam>.json` no formato da seção 5.2.
3. **Alinhamento de lente:** se `calib.json` contém `lente`, o motor processou o quadro **corrigido**. O fundo do site deve ser o vídeo corrigido, senão o overlay desalinha:
   ```python
   from calib_auto import Lente
   lente = Lente.de_dict(calib["lente"]).ajustar_para(W, H)
   # para cada frame: frame = lente.aplicar(frame)  → gravar com cv2.VideoWriter
   ```
   Sem `lente` no calib, só recodificar o vídeo original.
4. Recodifica com ffmpeg:
   ```bash
   ffmpeg -i in.mp4 -vf scale=-2:720 -c:v libx264 -crf 26 -preset slow -pix_fmt yuv420p -movflags +faststart -an media/cam.mp4
   ffmpeg -ss <ini> -t 9 -i in.mp4 -vf scale=-2:360 -c:v libx264 -crf 30 -pix_fmt yuv420p -movflags +faststart -an media/cam.thumb.mp4
   ```
   O overlay usa `meta.w`/`meta.h` do espaço de coordenadas do motor e escala para o tamanho exibido; recodificar para 720p não quebra o alinhamento se a **proporção** for mantida.
5. Copia os clipes de `clipes/` para `media/clipes/` (recodificados a 480p).
6. Calcula `linha_tempo` (verde/amarelo/vermelho/apoiada) para a faixa do tempo e para o semáforo do cartão.

### 6.3 `tools/checar_dados.py` (gate de qualidade, roda antes de cada deploy)

Falha se qualquer item abaixo não for verdadeiro:

- Todos os `frames[].t` crescentes; `duracao_s` bate com o vídeo (±0,1 s).
- Nenhum polígono com coordenada fora de ±20000.
- Cada `alertas[].clip` existe e tem > 0 bytes; todos os mídias ≤ 12 MB (vídeo) e ≤ 1 MB (thumb).
- `cam-patio`: exatamente 1 alerta entre 13,9 s e 19,6 s e **nenhum** depois de 28 s.
- `cam-offshore`: relatório de quantas pessoas ficaram em amarelo/vermelho (ver 6.4).

### 6.4 Verificação do `ine.mp4` (tarefa específica)

O motor deu **0 alertas** nele. Antes de publicar, rodar um script curto que lista, por segundo, as pessoas detectadas e seu nível. Três resultados possíveis e o que fazer:

| Achado | Decisão |
|---|---|
| Ninguém entrou em zona vermelha | Manter como cena "Sem alerta (correto)" e usar `startAt_s` num trecho com pessoas perto. Dizer no pitch |
| Pessoa em zona vermelha e o motor não alertou | **Falso negativo**: não esconder; investigar com `--dump` (permanência 1 s, `T_GRACA`) ou trocar o trecho |
| Zona instável / saltos de altura | Mostrar só o modo técnico com aviso de FOV não calibrado; não usar como cena principal |

---

## 7. Replay no navegador (`replaySource.ts`)

- Sincronizar com `video.requestVideoFrameCallback`; fallback `requestAnimationFrame` lendo `video.currentTime`.
- Busca do frame por **busca binária** em `frames[].t` (os frames são a 30 fps, sem interpolar).
- Loop: ao terminar, volta para `startAt_s`. Para o relógio do alerta, `alertas.ts` usa `t` do vídeo, e ao dar loop **reseta** a contagem de alertas exibidos.
- `muted playsinline autoplay` (obrigatório no iPhone). Se o autoplay for bloqueado, botão grande "Iniciar".
- Hub: miniaturas `*.thumb.mp4` em loop; o semáforo vem de `linha_tempo` consultada pelo `currentTime` da miniatura. Nunca tocar os 3 vídeos grandes ao mesmo tempo.
- Tela da câmera: pausar vídeo e canvas quando a aba não está visível.

---

## 8. Câmera ao vivo (só no notebook)

### 8.1 Como habilita

O app só tenta o ao vivo quando **todas** as condições são verdadeiras:

```ts
const local = location.protocol === 'http:' &&
  /^(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)$/.test(location.hostname);
const ligaAoVivo = local || new URLSearchParams(location.search).get('live') === '1';
```

**Nunca** sondar `127.0.0.1` a partir do site público (o Chrome pode abrir um pedido de permissão de rede local e quebrar a regra "sem permissões"). No público, o cartão fica estático.

### 8.2 Servir o front junto com a API (mesma origem)

Opção A (preferida): `app/main.py` monta a pasta `web/dist`:
```python
from fastapi.staticfiles import StaticFiles
app.mount("/demo", StaticFiles(directory="web/dist", html=True), name="demo")
```
Acesso: `http://127.0.0.1:8000/demo/`. Responsável: Daniel ou Ivan. A rota `/` do dashboard antigo continua existindo.

Opção B (sem mexer na API): `python -m http.server 5173 -d web/dist` + `CORSMiddleware` na API liberando só `http://127.0.0.1:5173` e `http://localhost:5173`.

### 8.3 Fluxo de dados

1. Celular com IP Webcam → URL `http://<IP_CEL>:8080/video` (MJPEG), **640×480, 10 fps**.
2. Motor: o comando do guia de câmera Wi-Fi, com `--api-url http://127.0.0.1:8000 --camera-id mesa-ao-vivo --calib-nome celular-wifi --reusar-calib --largura-carga <medida real>`.
3. Front, a cada **200 ms**: `GET /api/v1/telemetry/latest` → `{telemetry:{run_id,frame}, stale, run_finished}`. Converte `frame` para `FrameView`.
4. A cada **1 s**: `GET /api/v1/status` (campo `state`: `waiting|receiving|stale|finished`) e `GET /api/v1/alerts?run_id=<uuid>&limit=20`.
5. Clipe: `GET /api/v1/alerts/{event_id}/clip`.

### 8.4 Máquina de estados do cartão ao vivo

| Condição | Cartão | Faixa |
|---|---|---|
| Sem API / `health` falha | cinza "AGUARDANDO MOTOR" | Sem imagem |
| `state=waiting` | cinza "CONECTANDO" | — |
| `state=receiving` | AO VIVO, semáforo do `risk.risk.level` | normal |
| `stale=true` (≥ 5,2 s sem quadro) | cinza "SEM IMAGEM" | **não mostra "seguro"**, não zera alertas |
| `risk.status=indeterminate` | cinza | "Risco não avaliado" |

### 8.5 Vídeo ao vivo — três planos, em ordem

| Plano | O que é | Esforço | Quando usar |
|---|---|---|---|
| **A** | Motor serve o quadro **já anotado** em MJPEG (`/live/stream.mjpg`), thread simples a partir do `rendering.py`; o front só exibe `<img>` | 1–2 h (Daniel/Ivan) | **Preferido**; resolve latência e correção de lente |
| **B** | `<img>` direto do IP Webcam + canvas com telemetria da API | 1 h (front) | Se o A não ficar pronto. Overlay atrasa 0,3–0,8 s; slider de atraso no modo técnico. **Só serve se a calibração for sem lente** |
| **C** | Janela OpenCV do motor ao lado do dashboard | 0 h | Garantia final |

Decisão até **quinta 10h**: se o plano A não estiver estável, usar B ou C. Não improvisar na mesa.

### 8.6 Checklist físico do ao vivo

- Celular em **tripé fixo**; mexeu → recalibrar.
- Hotspot ou roteador **da equipe** (o wifi do hotel pode isolar dispositivos). Celular-câmera e notebook na **mesma** rede.
- Testar a URL no VLC e no `cv2.VideoCapture` (script do guia) antes de iniciar.
- Resolução 640×480, 8–10 fps; desativar economia de bateria; tela do celular ligada; carregador no celular.
- Calibrar na chegada (18h30), com marcadores ArUco no chão e tabuleiro para a lente.
- Carga de teste: objeto leve pendurado em suporte; pessoa entra na zona **sem** qualquer risco real.

---

## 9. Desenho do overlay (`overlay.ts`)

- Canvas do mesmo tamanho do vídeo exibido, com `devicePixelRatio`.
- Escala: `sx = canvas.width / frame.w`, `sy = canvas.height / frame.h`.
- Ordem: zona amarela (alfa 0,18) → zona vermelha (alfa 0,28 + contorno) → carga → gancho → pessoas.
- Cores (já no seu CSS): verde `#38d68a`, amarelo `#ffc531`, vermelho `#ff4f4a`, cinza `#8a949e`.
- Pessoa `unknown` em cinza com legenda "não avaliada".
- Modo técnico adiciona: ID, bbox, `fov` e `signals` rotulados.
- `FOV não calibrado` (`fov.calibrado=false`): banner discreto "Delimitação aproximada e conservadora".
- Texto das legendas com contorno escuro (já feito no seu `lab()`).

---

## 10. Hospedagem, domínio e QR

1. `cd web && npm ci && npm run build` → `web/dist`.
2. Cloudflare Pages: projeto novo, publicar `web/dist` (upload direto ou GitHub). Arquivos ≤ 25 MB cada.
3. `public/_headers`:
   ```
   /media/*
     Cache-Control: public, max-age=86400
   /data/*
     Cache-Control: public, max-age=3600
   /*
     X-Content-Type-Options: nosniff
   ```
4. URL final curta (ex.: `vigia-demo.pages.dev`). Anotar no README.
5. `python tools/qr.py https://vigia-demo.pages.dev` → `qr.png` (correção de erro **Q**, 1200 px, margem 4 módulos). Colocar no slide 1 e no último, mínimo 6 cm.
6. Teste do link, **nesta ordem**, antes de enviar na OPIN:
   - Aba anônima no notebook.
   - Celular Android e iPhone em **4G** (wifi desligado).
   - Ler o QR do PDF projetado/impresso a 2–3 m.
   - Hub abre em < 3 s; vídeo toca; modal de clipe abre; modo técnico liga.
7. Enviar o link e o PDF na OPIN **até 11h**.

Plano B de hospedagem: publicar o **mesmo** `dist` também em Netlify e guardar a URL no slide de contingência (não no QR).

---

## 11. Cronograma (ordem de execução)

Sem horários inventados: são **blocos** e cada um só começa quando o anterior passa no seu gate.

| Bloco | Quem | Entrega | Gate |
|---|---|---|---|
| **B0** Inspeção de dados | Vinicius | `frames.jsonl` do patio e do offshore abertos; formato confere com `examples/frame.json` | Tarefa 0 da seção 5.2 |
| **B1** Rodar o motor (GPU) | Ivan | `web_saida/patio`, `web_saida/offshore` com `--dump` | `resumo.json` com 960 e 903 frames |
| **B2** Exportação | Vinicius | `exportar_web.py`, `data/*.json`, mídias recodificadas | `checar_dados.py` passa |
| **B3** Esqueleto web | Quem faz front | Vite + roteador + `FrameView` + `overlay.ts` + `replaySource.ts` | `cam-patio` toca com overlay alinhado |
| **B4** Hub + tela da câmera + alertas/clipe | Front | Seções 1.2–1.3 | Alerta em 14,1 s aparece e abre o clipe |
| **B5** Modo técnico + Testes | Front + Vinicius | Seções 1.4–1.5, `resultados.json` | Números do painel batem com `resumo.json` |
| **B6** Deploy v1 | Qualquer um | URL pública funcionando | Teste da seção 10 passa em 4G |
| **B7** Gravar e processar `cam-equipe` | Ivan + Vinicius | 3ª câmera | `checar_dados.py` passa |
| **B8** Ao vivo (plano A ou B) | Daniel/Ivan + Front | Cartão `cam-ao-vivo` | Seção 8.4 verificada: conectar, derrubar o app do celular, ver "SEM IMAGEM", reconectar |
| **B9** Deploy final + QR + PDF | Todos | Link e PDF na OPIN | **Antes das 11h de quinta** |
| **B10** Pré-voo no local | Todos | `#/status` verde | Chegada 18h30 |

**Congele o link público no B9.** Qualquer mudança depois disso só vale se passar de novo pela seção 10.

---

## 12. Quem explica o quê (todos precisam saber)

| Pessoa | Domina e explica |
|---|---|
| Vinicius | Geometria: homografia, altura (prumo/gancho), zona vermelha/amarela, FOV e limitações |
| Ivan | GPU, câmera ao vivo, calibração em campo, fps, pré-voo |
| Daniel | API, telemetria, alertas e evidência, publisher, contratos |
| Todos | O fluxo de 3 telas, o que é replay e o que é ao vivo, os limites honestos |

Roteiro curto do pitch (4 min): problema (30 s) → demo no hub: `cam-patio` com alerta e clipe (90 s) → modo técnico: "aqui está a IA" (60 s) → ao vivo na nossa mesa (30 s) → limites e próximos passos (30 s).

---

## 13. `#/status` — pré-voo da equipe

Uma página simples (não linkada no hub) com verde/vermelho para:

- Dados carregados (`manifest.json`, três JSONs) e versão.
- Vídeos tocam (autoplay ok).
- API local (`/api/v1/health`) — só em modo local.
- Quadro ao vivo recebido (idade do último quadro < 2 s).
- fps de render do canvas (> 24).
- Última verificação: horário.

---

## 14. Riscos e contingências

| Risco | Probabilidade | Contingência |
|---|---|---|
| Overlay desalinhado no vídeo com lente corrigida | Média | Exportar o vídeo corrigido (6.2.3); testar na tela do B3 |
| `ine.mp4` sem alerta ou com saltos | Média | Seção 6.4; nunca prometer alerta nele |
| Ao vivo instável na mesa | Média | Plano C (janela OpenCV) e cartão em "SEM IMAGEM" — o comportamento seguro também vira argumento |
| Wi-Fi do hotel isola dispositivos | Alta | Hotspot/roteador próprio |
| Autoplay bloqueado no iPhone | Média | `muted playsinline` + botão "Iniciar" |
| Arquivo grande demora no 4G | Média | Vídeo 720p ≤ 12 MB, thumbs ≤ 1 MB, `faststart` |
| Link ou QR falha | Baixa/alta consequência | URL curta, QR testado, segunda URL em Netlify, cópia local (`npm run preview`) |
| Jurado percebe simulação e perde confiança | Média | Selos REPRODUÇÃO/AO VIVO e seção de limites visíveis |
| FOV errado no ao vivo | Média | Calibrar lente; **nunca** `--fov-confirmado` por palpite |
| Zona fantasma depois de depositar | Conhecida | Já mitigada com FOV calibrado; mostrar no pátio 75° |

---

## 15. Critérios de aceite final (Definition of Done)

- [ ] Link abre em aba anônima, celular em 4G, sem login nem permissão.
- [ ] 3 câmeras gravadas com overlay alinhado e selo **REPRODUÇÃO**.
- [ ] `cam-patio`: 1 alerta em ~14 s com clipe que abre; nenhum alerta após 28 s.
- [ ] Cartão ao vivo mostra "SEM IMAGEM" no link público e **AO VIVO** no notebook.
- [ ] Modo técnico mostra YOLO + IDs + zonas + altura + FOV + resumo.
- [ ] Testes: seção A (simulação, rotulada) e seção B (números reais).
- [ ] Limites honestos visíveis em `#/sobre`.
- [ ] QR no PDF lido a 2–3 m; PDF enviado só pela OPIN; link enviado até 11h.
- [ ] Cada integrante explica sua tela sem olhar o roteiro.
- [ ] Cópia local do `dist` e do motor no notebook, com hotspot testado.

---

## 16. O que **não** fazer

- Não publicar a porta 8000 (a API não tem autenticação nem CORS).
- Não usar ngrok/túnel como link de avaliação.
- Não chamar nada de "ao vivo" que seja gravação.
- Não afirmar precisão ou certificação de segurança; a validação é em sintético e demonstração controlada.
- Não mexer nos cálculos de risco para "caber na interface" (o próprio guia da equipe pede isso).
- Não adicionar funcionalidade nova depois do B9.