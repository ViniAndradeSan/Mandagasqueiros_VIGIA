# V.I.G.I.A. | Guia de integração e QA

**Entrega técnica para Ivan — Frontend e QA**  
**Backend:** FastAPI 0.4.0 (versão da aplicação) · Python 3.11 recomendado  
**Base:** `VIGIA_MVP_completo.zip` / `VIGIA_MVP_incremental.zip` · 28/11/2026

> Objetivo: instalar e executar o motor local na RTX 5050, validar a API REST e integrar o frontend hospedado na Vercel. Este guia usa o código efetivamente entregue. O login externo, a associação individual, a proteção do túnel e o frontend Next.js são tarefas de integração, não funcionalidades já prontas no ZIP.

## 1. Arquitetura e responsabilidades

```text
PC de Ivan (Windows / RTX 5050)
  ine.mp4 -> YOLO / OpenCV / zoneamento (engine/)
                         |
                   Publisher (thread)
                         | POST HTTP local
               FastAPI 127.0.0.1:8000
                         | GET via HTTPS
               ngrok (autenticação + somente leitura)
                         |
               Next.js server-side na Vercel
                   | sessão + autorização por conta
               navegador / celular (mesma origem Vercel)
```

- **Daniel:** API REST, contratos, publicador, estado e evidências.
- **Ivan:** ambiente GPU, frontend, integração, QA, medições de desempenho e validação em dispositivos.
- **Vinicius:** algoritmos de zoneamento, profundidade e risco.

O processamento de IA não ocorre na Vercel. O servidor Python e o motor devem permanecer ativos na máquina de Ivan, juntamente com o túnel. A API entrega JSON e clipes concluídos, não transmissão de vídeo ao vivo. A tela Tkinter e o dashboard HTML local já existem; o frontend externo deverá ser integrado por Ivan. Não alterar cálculos de risco para adequá-los à interface.

### O que já existe e o que falta

| Já entregue no ZIP | A configurar/implementar e validar |
|---|---|
| Motor modular, publicador HTTP, 13 operações REST, Swagger | GPU real e instalação no Windows de Ivan |
| Telemetria, alertas, execuções, métricas, clipes | Túnel HTTPS protegido e testes de acesso |
| Dashboard HTML local com polling e vibração geral opcional | Frontend externo, login, autorização e IDs individuais |
| Simulador, smoke test controlado e suíte de testes | QA de ponta a ponta com YOLO e celular |

**Atenção:** a API atual não possui autenticação própria nem middleware CORS. Não publicar a porta 8000 diretamente na internet. O túnel protegido descrito na seção 7 é uma alternativa de demonstração sem alterar o motor; se a proteção não funcionar, mantenha a demo local.

## 2. Arquivos e instalação no Windows

### 2.1. Preparação

1. Extraia `VIGIA_MVP_completo.zip`. Entre na pasta interna `Projector`, onde está `demo_integrada_v3.py`. Se já estiver trabalhando no repositório da equipe, use o ZIP incremental somente após comparar os arquivos alterados (principalmente o motor). Não sobrescreva trabalho recente de outros integrantes.
2. Instale Python 3.11 de 64 bits para a API, se necessário. Pode utilizar outro ambiente compatível para o motor. Instale/atualize o driver NVIDIA, caso necessário.
3. Abra o projeto no VS Code, usando PowerShell. Confira:

```powershell
py -0p
nvidia-smi
```

Confirme que aparecem Python 3.11 e a RTX 5050. `nvidia-smi` sozinho não comprova que PyTorch consegue executar inferência na GPU.

Arquivos essenciais:

```text
Projector/
  app/main.py                  # FastAPI
  app/api/routes/              # endpoints
  app/schemas/                 # contratos Pydantic
  app/services/state.py        # estado da API
  app/static/index.html        # dashboard local de referência
  engine/                     # motor modularizado
  integration/publisher.py     # publicação HTTP local
  demo_integrada_v3.py         # entrada CLI do motor
  app_demo.py                  # launcher desktop original
  ine.mp4                     # vídeo de demonstração
  yolo26n.pt                   # pesos incluídos
  saida/ine_calib.json          # calibração do vídeo incluído
  examples/                   # payloads JSON do simulador
  scripts/                    # simulação, smoke e benchmark
  tests/                      # testes automatizados
  requirements-api.txt
  requirements-api-dev.txt
  requirements-engine.txt
  iniciar-api.bat
  iniciar-demo-api.bat
  README-API.md
  VALIDACAO.md
```

### 2.2. Instalar e iniciar a API (terminal 1)

```powershell
py -3.11 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m pytest -q
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Alternativa: ` .\iniciar-api.bat ` cria o ambiente caso ausente e inicia o servidor; se o ambiente já existir, o script não reinstala as dependências. Execute o pip manualmente após atualizar o projeto.

Mantenha o terminal aberto. Durante a demo, **não use `--reload` nem múltiplos workers**, pois o estado reside na RAM de um único processo.

| Endereço local | Função |
|---|---|
| http://127.0.0.1:8000/ | Dashboard HTML de referência |
| http://127.0.0.1:8000/docs | Swagger interativo |
| http://127.0.0.1:8000/openapi.json | Contrato completo para gerar tipos/cliente |
| http://127.0.0.1:8000/api/v1/health | Saúde HTTP (não verifica YOLO) |

### 2.3. Instalar o motor e validar GPU (terminal 2)

Se Ivan já possui um ambiente de visão computacional funcional, preserve-o. Caso contrário, crie um separado. Exemplo com Python 3.11:

```powershell
py -3.11 -m venv .venv-engine
.\.venv-engine\Scripts\python.exe -m pip install --upgrade pip
.\.venv-engine\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
.\.venv-engine\Scripts\python.exe -m pip install -r requirements-engine.txt
```

A build CUDA 12.8 é a primeira opção usada pelo instalador original; confirme disponibilidade e compatibilidade com o driver no [seletor oficial PyTorch](https://pytorch.org/get-started/locally/). Se necessário, utilize a build CUDA compatível indicada lá (o instalador original também tenta cu130). O `iniciar.bat` original usa o Python encontrado no PATH, pode reinstalar Torch e abre a interface desktop; não é necessário executá-lo se o ambiente manual já está funcionando.

```powershell
.\.venv-engine\Scripts\python.exe -c "import torch; print(torch.__version__, torch.version.cuda); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'); print(torch.ones(1, device='cuda') if torch.cuda.is_available() else 'CUDA indisponivel')"
.\.venv-engine\Scripts\python.exe -c "import cv2, ultralytics, shapely, numpy; print(cv2.__version__); print('CSRT:', hasattr(cv2,'TrackerCSRT_create') or hasattr(getattr(cv2,'legacy',None),'TrackerCSRT_create'))"
```

Esperado: CUDA `True`, nome da RTX 5050 e tensor criado em CUDA. Se o import de OpenCV falhar ou CSRT não estiver disponível, verifique conflito entre pacotes OpenCV: o projeto precisa da versão `opencv-contrib-python` com interface gráfica. Evite manter variantes concorrentes no mesmo ambiente; reinstale a contrib e repita a validação. A instalação não garante o FPS desejado: medir com o modelo real.

## 3. Rodar e validar antes de conectar o frontend

### 3.1. Simulação sem GPU

Com a API ligada, em outro terminal:

```powershell
.\.venv-api\Scripts\python.exe scripts\simulate_api.py --keep-open
```

A simulação cria uma execução `source_mode=simulation`, publica um frame, um alerta fictício com `person_ids=[3]`, repete o alerta (mesmo `event_id`) e envia métricas. Copie o `RUN_ID` impresso. Em cinco segundos sem frame novo, o estado vira `stale`. Sem `--keep-open`, a execução termina como `finished`. O clipe fictício não existe no disco, portanto o download deve retornar 404. Esse teste não usa YOLO.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
$rid = 'COLE_O_RUN_ID'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/runs" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/status?run_id=$rid" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/telemetry/latest?run_id=$rid" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/alerts?run_id=$rid&offset=0&limit=100" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/metrics?run_id=$rid" | ConvertTo-Json -Depth 20
```

### 3.2. Executar o motor real com o vídeo incluído

Na raiz, com a API ligada e o ambiente do motor preparado:

```powershell
New-Item -ItemType Directory -Force saida\demo-api | Out-Null
Copy-Item saida\ine_calib.json saida\demo-api\ine_calib.json -Force
.\.venv-engine\Scripts\python.exe demo_integrada_v3.py --video ine.mp4 --modelo yolo26n.pt --device cuda --reusar-calib --ja-icada --saida saida/demo-api --dump --api-url http://127.0.0.1:8000
```

Se usa o Python do motor no PATH, o atalho ` .\iniciar-demo-api.bat ` faz a cópia da calibração e chama `python` com parâmetros semelhantes, usando seleção automática de dispositivo. No comando explícito acima, ajuste o caminho do interpretador se o ambiente tiver outro nome.

- O publicador imprime `[api] RUN_ID=...`; confira esse ID no dashboard e no Swagger. O motor cria a execução automaticamente; o frontend não precisa enviar POST.
- O motor pode recorrer à CPU mesmo quando `--device cuda` é solicitado. Verifique o log e `nvidia-smi` durante a execução.
- `Q` encerra pela janela do motor, permite finalizar os clipes e enviar o resumo. Aguarde o log final de entregas/erros antes de desligar a API.
- `--headless` executa sem janela quando a calibração salva existe. Para um ensaio curto, acrescente `--headless --max-frames 38`; não use `Q` nesse modo.
- Para outros vídeos, calibre corretamente o novo cenário; não reutilize a calibração de `ine.mp4` em outro ângulo/câmera. Use uma pasta de saída distinta por execução se quiser preservar resultados.
- Se usar o launcher original: configure `$env:VIGIA_API_URL='http://127.0.0.1:8000'` antes de `python app_demo.py` no ambiente do motor e selecione o vídeo/pesos locais. O JSON de configuração pode conter caminhos de outra máquina.

**Não acrescente `/api/v1` a `VIGIA_API_URL` do motor.** O publicador acrescenta o prefixo sozinho. O motor sempre envia dados ao localhost; não há motivo para publicar telemetria pelo túnel.

O vídeo original não garante que ocorra um alerta real. Para validar o circuito de alerta e clipe independentemente da qualidade do modelo, use o teste controlado, com o motor real desligado:

```powershell
.\.venv-engine\Scripts\python.exe scripts\smoke_engine_stub.py
```

Este ensaio usa o vídeo real com detecção virtual, `source_mode=simulation`, câmera `smoke-stub`. Deve imprimir `SMOKE CONTROLADO OK` quando a calibração e o tracker forem compatíveis. Não o apresente como inferência YOLO real. Se falhar, preserve o log e informe Daniel/Vinicius.

## 4. Referência completa da API REST

Base local de consumo: `http://127.0.0.1:8000/api/v1`. A especificação OpenAPI em `/openapi.json` e `app/schemas/` são as referências de tipos. A versão entregue possui **13 operações** (GET/POST separados). O arquivo `VIGIA_OpenAPI_0.4.0.json` acompanha este guia para consulta offline.

| Método | Caminho relativo à base | Entrada | Retorno | Consumidor |
|---|---|---|---|---|
| GET | `/health` | — | 200 objeto status/service | Frontend, QA |
| GET | `/runs` | — | 200 array RunInfo | Frontend |
| POST | `/runs` | RunCreate JSON | 201 RunInfo | Motor / QA local |
| POST | `/runs/{run_id}/finish` | UUID no path, sem body obrigatório | 200 RunInfo | Motor / QA local |
| GET | `/status` | `run_id` na query | 200 RunStatus | Frontend |
| GET | `/telemetry/latest` | `run_id` na query | 200 LatestTelemetry | Frontend |
| POST | `/telemetry` | `{run_id, frame}` | 200 TelemetryRecord | Motor / QA local |
| GET | `/alerts` | `run_id`, `offset=0`, `limit=50` | 200 array AlertRecord | Frontend |
| POST | `/alerts` | `{run_id, event}` | 201 novo / 200 repetido | Motor / QA local |
| GET | `/alerts/{event_id}` | UUID no path e `run_id` na query | 200 AlertRecord | Frontend |
| GET | `/alerts/{event_id}/clip` | UUID no path e `run_id` na query | MP4 (200; pode haver 206 com Range) | Frontend autorizado |
| GET | `/metrics` | `run_id` na query | 200 MetricsRecord | Frontend |
| POST | `/metrics` | `{run_id, metrics}` | 200 MetricsRecord | Motor / QA local |

### 4.1. RunInfo e escolha da sessão

`GET /runs` retorna **array** em ordem de criação, não objeto `{data: [...]}`. Exemplo ilustrativo com IDs fictícios:

```json
[
  {
    "camera_id": "camera-01",
    "source_mode": "video",
    "run_id": "a8152bb4-ad76-4abc-b5a6-d5dc8551ec8f",
    "created_at": "2026-11-28T20:00:00Z",
    "finished_at": null
  }
]
```

`source_mode` aceita `simulation`, `video`, `camera` no contrato, mas o pipeline entregue é voltado ao vídeo; não há integração validada de câmera ao vivo. `finished_at=null` indica sessão não encerrada; não garante que está recebendo frames. Selecione explicitamente a execução correta pelo `run_id` (e câmera). Exiba as fontes e separe sessões simuladas e reais. Não confunda UUID da execução com ID de pessoa.

### 4.2. Status da execução

`GET /status?run_id=UUID`:

```json
{
  "run": {
    "camera_id": "camera-01",
    "source_mode": "video",
    "run_id": "a8152bb4-ad76-4abc-b5a6-d5dc8551ec8f",
    "created_at": "2026-11-28T20:00:00Z",
    "finished_at": null
  },
  "state": "receiving",
  "latest_frame_id": 30,
  "last_telemetry_at": "2026-11-28T20:00:01Z",
  "telemetry_age_s": 0.4,
  "stale_after_s": 5.0,
  "alerts_count": 1,
  "metrics_available": false
}
```

| `state` | Comportamento da interface |
|---|---|
| `waiting` | Aguardando primeiro frame; não mostrar avaliação verde |
| `receiving` | Há telemetria recente; conferir também `stale`, `run_finished` e o risco |
| `stale` | Última telemetria antiga; exibir perda de atualização, sem avaliação atual |
| `finished` | Execução concluída; informações históricas |

Falha HTTP ou túnel offline: mostrar "Sem comunicação", invalidar avaliação atual. `health=ok` não implica motor operante. O limite de 5 s é demonstrativo, não certificação de segurança.

### 4.3. Telemetria (estrutura completa)

`GET /telemetry/latest?run_id=UUID` retorna o último frame, não histórico. O JSON abaixo é exemplo elaborado a partir de `examples/frame.json` com o envelope real da API:

```json
{
  "telemetry": {
    "run_id": "a8152bb4-ad76-4abc-b5a6-d5dc8551ec8f",
    "received_at": "2026-11-28T20:00:01Z",
    "frame": {
      "frame_id": 30,
      "timestamp_ms": 1000,
      "vision": {
        "load": {"bbox":[100,100,200,170],"status":"tracking","velocity_px_s":[12.0,0.0]},
        "hook": {"point":[150,60],"status":"tracking"},
        "people": [
          {"id":3,"bbox":[145,170,170,245],"foot_point":[157,245]},
          {"id":-1,"bbox":[300,160,330,240],"foot_point":[315,240]}
        ]
      },
      "risk": {
        "scale": {"person_height_px":75.0,"source":"homography_local_scale"},
        "zones": [
          {"level":"red","polygon":[[[110,210],[210,210],[210,270],[110,270],[110,210]]]},
          {"level":"yellow","polygon":[[[80,190],[240,190],[240,290],[80,290],[80,190]]]}
        ],
        "risk": {"status":"intrusion_detected","level":"red","person_ids":[3],"assessment":"homography_2d"},
        "signals": ["strong_sway"],
        "unassessed_person_ids": [-1]
      }
    }
  },
  "stale": false,
  "run_finished": false
}
```

Mapeamento para o frontend:

| Caminho (a partir de `telemetry.frame`) | Significado |
|---|---|
| `frame_id` | Índice inteiro de frame, pode haver saltos pela fila de publicação |
| `timestamp_ms` | Tempo no vídeo em ms; não é hora do dia |
| `vision.people` | Array de pessoas; `id=-1` é não identificado pelo rastreador |
| `vision.load.bbox` | `[x1,y1,x2,y2]`, em pixels |
| `vision.load.velocity_px_s` | `[vx,vy]`, pixels por segundo, não m/s |
| `vision.load.status` / `vision.hook.status` | `tracking` ou `lost`; posição antiga não é atual se `lost` |
| `vision.hook.point` | `[x,y]` ou `null` |
| `risk.zones` | Exatamente duas zonas, `red` e `yellow`; `polygon` contém zero ou mais polígonos (listas de pontos em pixels) |
| `risk.risk.level` | `green`, `yellow`, `red`, `none` |
| `risk.risk.status` | `monitoring`, `intrusion_detected`, `indeterminate` |
| `risk.risk.person_ids` | IDs de exposição crítica ativa, não necessariamente um novo evento |
| `risk.risk.assessment` | `homography_2d` ou `unavailable` |
| `risk.signals` | `strong_sway`, `people_grouped`, `load_descending_fast` |
| `risk.unassessed_person_ids` | IDs que não puderam ser avaliados; pode incluir -1 |

O duplo `risk.risk` é intencional e vem do contrato real. Não achatá-lo sem adaptador explícito. A API não informa largura/altura do frame nem disponibiliza JPEG ao vivo: para renderizar overlay em vídeo, Ivan precisa coordenar a fonte e resolução originais; não assumir que pixels correspondem ao tamanho do elemento HTML.

**Regras de exibição:** `indeterminate` / `none`, carga perdida, `stale`, `finished` e falha de comunicação não podem ser apresentados como segurança confirmada. Verde significa somente "sem intrusão indicada". Vermelho pode ocorrer antes de haver novo evento crítico; não gerar notificação individual com base apenas na cor global. Para eventos usar `/alerts`.

### 4.4. Alertas e clipes

`GET /alerts?run_id=UUID&offset=0&limit=100` retorna array de registros, ordenado por inserção (mais antigos primeiro). Padrão 50, máximo 100 por página; `offset` não pode ser negativo. Use `alerts_count` do status para paginar; avance `offset` pelo número de registros de fato recebidos, não pelo número após filtragem individual.

```json
[
  {
    "run_id": "a8152bb4-ad76-4abc-b5a6-d5dc8551ec8f",
    "event_id": "45aa3d96-83a9-40cf-b124-7d50a3d57b40",
    "received_at": "2026-11-28T20:00:01Z",
    "event": {
      "frame_id": 30,
      "timestamp_ms": 1000,
      "person_ids": [3],
      "level": "red",
      "assessment": "homography_2d",
      "approximate": false,
      "scale": {"person_height_px":75.0,"source":"homography_local_scale"},
      "swing_radius_m": 2.4,
      "load_moving": true,
      "unassessed_people": 1,
      "signals": ["strong_sway"],
      "clip": "alerta_01_t1.0s.mp4"
    }
  }
]
```

- `event_id` é o identificador para deduplicação de notificações; persistir somente preferências/IDs vistos no navegador, se necessário, nunca credenciais.
- `received_at` é o horário UTC de recebimento na API. `event.timestamp_ms` é tempo de mídia. Não calcular latência fim a fim subtraindo esses campos.
- `event.clip` é nome de arquivo (ou `null`), não URL. O arquivo pode estar em gravação quando o alerta chega. Monte a rota autorizada de clipe usando UUID do evento e da execução; se 404, informe "clipe ainda indisponível" e permita tentar novamente.
- Os clipes concluídos são copiados para `data/evidence/{run_id}/`. Se alterar `VIGIA_EVIDENCE_ROOT`, ambos os processos precisam usar a mesma pasta local. A API não entrega arquivos arbitrários.
- Os IDs são tracks ByteTrack por execução, não IDs de funcionário autenticado.

### 4.5. Métricas

`GET /metrics?run_id=UUID` responde `{"run_id": "...", "metrics": {...}, "received_at": "..."}`. O campo `metrics` espelha o resumo enviado pelo motor. Pode retornar 404 até receber o resumo, normalmente no encerramento.

| Campo | Significado |
|---|---|
| `video`, `modelo`, `video_processado` | Nomes de arquivos; `video_processado` pode ser null, não é URL de streaming |
| `frames`, `alertas_criticos` | Contagens do motor; podem divergir dos alertas entregues via HTTP se houver falha |
| `fps_medio` | FPS médio de processamento, número ou null |
| `pct_indeterminado`, `pct_aproximado` | Percentuais 0–100 |
| `angulo_max_observado_deg`, `cobertura_balanco_pct` | Graus e percentual; podem ser null |
| `escala_px_por_m`, `escala_fonte` | Escala e origem (`homography_local_scale`, `homography_human_scale`, `homography_default`) |
| `imgsz`, `largura_carga_m` | Tamanho de entrada do modelo e largura da carga em metros |

Não há confiança individual por detecção, profundidade individual, FPS instantâneo ou latência de entrega por evento nesse contrato. Se o frontend precisar dessas métricas, alinhar alteração com Daniel e Vinicius antes de inventar campos.

### 4.6. Escrita para testes locais

O frontend de monitoramento deve usar somente GET. Para QA, criar execução pelo Swagger ou por PowerShell:

```powershell
$run = Invoke-RestMethod -Method Post -Uri "$base/runs" -ContentType 'application/json' -Body '{"camera_id":"qa-01","source_mode":"simulation"}'
$rid = $run.run_id
$frame = Get-Content examples\frame.json -Raw | ConvertFrom-Json
$event = Get-Content examples\alert.json -Raw | ConvertFrom-Json
$metrics = Get-Content examples\metrics.json -Raw | ConvertFrom-Json
Invoke-RestMethod -Method Post -Uri "$base/telemetry" -ContentType 'application/json' -Body (@{run_id=$rid;frame=$frame} | ConvertTo-Json -Depth 30)
Invoke-RestMethod -Method Post -Uri "$base/alerts" -ContentType 'application/json' -Body (@{run_id=$rid;event=$event} | ConvertTo-Json -Depth 30)
Invoke-RestMethod -Method Post -Uri "$base/metrics" -ContentType 'application/json' -Body (@{run_id=$rid;metrics=$metrics} | ConvertTo-Json -Depth 30)
Invoke-RestMethod -Method Post -Uri "$base/runs/$rid/finish"
```

### 4.7. Respostas e tratamento de erro

| HTTP | Interpretação / ação |
|---|---|
| 200/201 | Sucesso; 201 cria recurso, 200 em alerta repetido é idempotência |
| 404 | Sessão/evento inexistente, nenhum frame/métrica recebido ou clipe indisponível. Se a sessão sumiu, redescobrir `/runs`. |
| 409 | Frame fora de ordem, payload conflitante ou sessão encerrada; erro de publicação, não reenviar indefinidamente |
| 422 | Formato inválido ou UUID/query ausente; inspecionar `detail` |
| 503 | Limite em memória ou indisponibilidade; pausar e informar operador |
| 401/403 | Proteção do túnel ou da camada Vercel (não existem na API local atual) |
| 429/502/504, timeout, HTML em vez de JSON | Possível quota, túnel offline, gateway ou interrupção; não exibir avaliação atual |

Erros de negócio retornam `{"detail":"..."}`; erros de validação FastAPI normalmente retornam `detail` como lista. Trate `response.ok` e `Content-Type` antes de usar `.json()`.

## 5. Fluxo de integração do frontend

### 5.1. Ordem de consumo

1. Autenticar conta na camada Vercel (quando implementada).
2. Descobrir execuções autorizadas por `GET /runs`. Supervisor seleciona execução; trabalhador recebe somente aquela à qual foi associado.
3. Buscar `GET /status` e `GET /telemetry/latest` para o painel; tratar 404 de telemetria inicial como espera.
4. Buscar alertas com paginação e deduplicação por `event_id`. Exibir histórico na primeira consulta sem disparar vibração retroativa.
5. Consultar métricas ao encerrar ou quando `metrics_available=true`. Para clipes, utilizar o endpoint autorizado da Vercel.
6. Repetir consultas em polling sem sobreposição; começar com 1 s para alertas durante a demo curta e aumentar intervalo das demais consultas para 3–5 s. Evitar buscar todas as páginas a cada segundo. Limpar timer ao desmontar ou trocar a execução.

Ao mudar `run_id`, descarte respostas pendentes da execução anterior, limpe o cursor e refaça o baseline. Uma execução encerrada deve manter histórico sem novos avisos de risco atual. Ao restabelecer a conexão após falha, exiba eventos recuperados como histórico se não houver certeza de quando ocorreram. A API não fornece push, WebSocket, confirmação de entrega ou garantia de alerta em segundo plano.

### 5.2. Tipos TypeScript essenciais

Use o OpenAPI para gerar tipos completos (ex.: `npx openapi-typescript VIGIA_OpenAPI_0.4.0.json -o src/types/vigia-api.d.ts`, ajustando caminho ao projeto), ou escreva tipos manualmente. O trecho abaixo é uma projeção útil para telas, não o schema inteiro:

```ts
export type RunInfo = {
  run_id: string; camera_id: string;
  source_mode: 'simulation' | 'video' | 'camera';
  created_at: string; finished_at: string | null;
};
export type RunStatus = {
  run: RunInfo;
  state: 'waiting' | 'receiving' | 'stale' | 'finished';
  latest_frame_id: number | null;
  last_telemetry_at: string | null;
  telemetry_age_s: number | null;
  stale_after_s: number; alerts_count: number; metrics_available: boolean;
};
export type AlertRecord = {
  run_id: string; event_id: string; received_at: string;
  event: { frame_id: number; timestamp_ms: number; person_ids: number[];
    level: 'red'; clip: string | null; swing_radius_m: number;
    approximate: boolean; load_moving: boolean; signals: string[];
  };
};
```

### 5.3. Polling e estado (exemplo de lógica)

O navegador deve consumir rotas próprias do frontend, por exemplo `/api/vigia/status` e `/api/vigia/alerts`, não o endereço público do túnel. Essas rotas ainda precisam ser construídas. O código ilustrativo abaixo assume que já existem e que `/api/vigia/alerts` devolve um envelope próprio com `items` (alertas filtrados) e `nextOffset` (cursor calculado sobre a página original do backend).

```ts
// Dentro da lógica de uma sessão selecionada. Reiniciar ao trocar runId.
let offset = 0;
let baseline = false;
const seen = new Set<string>();
let stopped = false;
let timer: ReturnType<typeof setTimeout>;
const controller = new AbortController();

async function tick(runId: string) {
  try {
    const q = new URLSearchParams({ run_id: runId });
    const statusRes = await fetch(`/api/vigia/status?${q}`, {
      cache: 'no-store', signal: controller.signal,
    });
    if (!statusRes.ok) throw new Error(`HTTP ${statusRes.status}`);
    const status: RunStatus = await statusRes.json();
    let page: { items: AlertRecord[]; nextOffset: number };
    const initial = !baseline;
    do {
      q.set('offset', String(offset)); q.set('limit', '100');
      const res = await fetch(`/api/vigia/alerts?${q}`, {
        cache: 'no-store', signal: controller.signal,
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      page = await res.json();
      for (const item of page.items) {
        if (seen.has(item.event_id)) continue;
        seen.add(item.event_id);
        // Adicionar item ao histórico da tela.
        if (!initial && status.state === 'receiving') {
          // Notificar apenas evento novo e autorizado.
          // Respeitar ativação explícita de áudio/vibração.
        }
      }
      if (page.nextOffset <= offset) break;
      offset = page.nextOffset;
    } while (offset < status.alerts_count);
    baseline = true;
    // Atualizar o estado da UI; consultar telemetria em ciclo próprio.
  } catch (err) {
    if (!stopped) {
      baseline = false; // recuperação sem vibração retroativa
      // Exibir falha de comunicação; 404 de sessão exige redescobrir runs.
    }
  } finally {
    if (!stopped) timer = setTimeout(() => tick(runId), 1000);
  }
}
// tick(runId); ao desmontar/trocar: stopped=true; clearTimeout(timer); controller.abort();
```

O trecho é exemplo de integração, não um componente React pronto. Na UI, coloque o estado e a limpeza em `useEffect`/hook próprio, não em variáveis globais compartilhadas entre usuários. Não faça polling de métricas ou clipes a cada frame. Um alerta visual/sonoro/vibração é indicação auxiliar, não confirmação de recebimento. Use ativação por clique e teste suporte do aparelho.

## 6. Identificação individual (proposta de MVP, ainda não implementada)

Não utilizar cadastro em banco nem reconhecimento facial nesta demonstração. Criar contas fictícias predefinidas com credenciais de demonstração e papéis `worker` e `supervisor`. Associar cada conta a `camera_id`, `run_id` e `track_id` daquela sessão. Um ID de rastreamento não identifica uma pessoa em sessões distintas.

Exemplo de configuração no servidor Vercel (`VIGIA_USERS_JSON`):

```json
[
  {"username":"funcionario01","password_hash":"HASH_GERADO","role":"worker","track_id":3},
  {"username":"funcionario02","password_hash":"HASH_GERADO","role":"worker","track_id":7},
  {"username":"supervisor","password_hash":"HASH_GERADO","role":"supervisor","track_id":null}
]
```

Os valores acima são placeholders. Usar hash de senha com biblioteca confiável (ex. Argon2id ou scrypt com salt), sessão autenticada com cookie HttpOnly, Secure em produção, SameSite e expiração; limitar tentativas de login. Nunca armazenar senha, hash ou chave do túnel em LocalStorage, código cliente, `NEXT_PUBLIC_*` ou `VITE_*`.

Para evitar precisar redeployar a cada novo `run_id`, a escolha de execução pode ser configurada pelo supervisor em uma etapa autenticada de pareamento. Como a Vercel não fornece armazenamento persistente em memória por instância, **não usar um objeto global de JavaScript como banco de associações**. Solução simples: gerar associação em cookie assinado por sessão do usuário após pareamento autorizado (com expiração e validação de `run_id`); caso seja preciso remapear remotamente vários usuários, usar armazenamento compartilhado ou configuração estática na Vercel e novo deploy. Sem essa implementação, restringir a demo a associações pré-configuradas e aprovar o ID manualmente em cada nova sessão. Nunca aceitar um `track_id` arbitrário fornecido pelo trabalhador.

A autorização deve acontecer no servidor, inclusive no acesso a clipes:

```ts
// Pseudocódigo executável quando session/assignment vierem de autenticação real.
function canSeeAlert(session: { role: string },
  assignment: { run_id: string; track_id: number } | null,
  alert: AlertRecord) {
  if (session.role === 'supervisor') return true; // somente runs autorizados pelo servidor
  return session.role === 'worker' && assignment !== null &&
    assignment.track_id >= 0 && assignment.run_id === alert.run_id &&
    alert.event.person_ids.includes(assignment.track_id);
}
```

O supervisor pode ver todas as ocorrências autorizadas; trabalhador recebe somente as suas. Não repassar o payload bruto de telemetria, lista de pessoas ou métricas globais ao trabalhador se isso revelar dados de terceiros. Retornar uma projeção mínima, remover outros IDs do alerta, e não dar acesso a clipes com imagens de terceiros sem política explícita. O botão de login sozinho não é uma barreira de autorização. Se rastreamento for perdido, ID mudar ou execução reiniciar, exigir nova associação; não sinalizar "você está seguro" por ausência de alerta.

## 7. Acesso pela internet: ngrok + Vercel

### 7.1. Abrir túnel protegido (terminal 3, PC de Ivan)

O ngrok é a opção de demonstração recomendada por ter domínio de desenvolvimento atribuído à conta. [Instalação oficial](https://ngrok.com/download/windows) e [documentação de domínios](https://ngrok.com/docs/gateway/domains/index). Faça login, instale o agente e configure o authtoken individual, sem compartilhá-lo:

```powershell
ngrok version
ngrok config add-authtoken SEU_TOKEN
```

Crie um arquivo local `ngrok-policy.yml` fora do Git (não inclui-lo no ZIP público). Configure uma senha longa e aleatória, diferente da senha de qualquer funcionário. Política de exemplo baseada na documentação oficial de [autenticação](https://ngrok.com/docs/gateway/traffic-policy/examples/add-authentication) e [bloqueio de métodos](https://ngrok.com/docs/gateway/traffic-policy/examples/block-unwanted-requests):

```yaml
on_http_request:
  - expressions:
      - "req.method != 'GET'"
    actions:
      - type: deny
        config:
          status_code: 403
  - actions:
      - type: basic-auth
        config:
          credentials:
            - "vigia-vercel:SUBSTITUA_POR_SENHA_ALEATORIA_LONGA"
```

A política bloqueia gravações públicas e exige autenticação HTTP Basic para leituras. O motor continua enviando POST diretamente ao localhost, sem alteração. As credenciais dessa política são exclusivas do servidor Next.js; não distribuir aos trabalhadores. Não confundir authtoken ngrok (para iniciar o agente) com usuário/senha da política (para requisições HTTP).

```powershell
ngrok http 8000 --traffic-policy-file ngrok-policy.yml
```

Copie a URL HTTPS exibida no terminal. Se a política não for aceita pela conta/agente, **não remova as proteções para continuar**: atualize o agente ou escolha alternativa protegida. Não foi possível testar um túnel real sem a conta de Ivan. Confirme a disponibilidade, os créditos e limites do plano no painel ngrok.

### 7.2. Teste obrigatório de segurança

No PowerShell, substitua o domínio pelo real. `curl.exe -u vigia-vercel` solicita a senha sem escrevê-la no comando:

```powershell
$public = 'https://SEU-DOMINIO.ngrok-free.dev'
# Deve falhar: sem credencial
curl.exe -i -H 'ngrok-skip-browser-warning: 1' "$public/api/v1/health"
# Deve retornar 200 e JSON
curl.exe -i -u vigia-vercel -H 'ngrok-skip-browser-warning: 1' "$public/api/v1/health"
# Mesmo autenticado, escrita externa deve ser bloqueada (403)
curl.exe -i -u vigia-vercel -H 'ngrok-skip-browser-warning: 1' -X POST -H 'Content-Type: application/json' -d '{}' "$public/api/v1/runs"
```

Só prosseguir se a leitura sem credenciais for negada, a leitura autenticada retornar JSON 200 e a escrita não chegar ao FastAPI. Verifique também pelo celular usando 4G/5G (via frontend autenticado, não com senha do túnel). Use apenas dados de teste autorizados e encerre o túnel após a demo.

Cloudflare é uma alternativa: use um túnel nomeado protegido por Cloudflare Access e service token para o servidor Vercel, mais controle de métodos/rotas (não incluído neste guia como configuração pronta). Não utilize Quick Tunnel sem proteção para dados de trabalhadores. Para integração server-to-server consulte https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/.

### 7.3. Variáveis de ambiente do frontend

Na Vercel: Project → Settings → Environment Variables. Em desenvolvimento local, `.env.local` (ignorado pelo Git). Exemplo, não são segredos reais:

```dotenv
VIGIA_BACKEND_URL=https://SEU-DOMINIO.ngrok-free.dev/api/v1
VIGIA_TUNNEL_USER=vigia-vercel
VIGIA_TUNNEL_PASSWORD=SUBSTITUIR
VIGIA_USERS_JSON=[...]
VIGIA_SESSION_SECRET=SEGREDO_ALEATORIO_INDEPENDENTE
```

`VIGIA_BACKEND_URL` acima é a base do cliente Next.js, **com `/api/v1`**; não é o `VIGIA_API_URL` do motor. Configure as variáveis no ambiente Production/Preview correspondente e faça novo deploy após alterações. Use apenas no servidor. Veja [documentação Vercel](https://vercel.com/docs/environment-variables/managing-environment-variables).

### 7.4. Cliente HTTP server-side (Next.js App Router)

Estrutura recomendada no frontend de Ivan, ainda não incluída no ZIP do backend:

```text
frontend/
  app/api/vigia/status/route.ts
  app/api/vigia/alerts/route.ts
  app/api/vigia/runs/route.ts
  app/api/vigia/telemetry/route.ts
  app/api/vigia/metrics/route.ts
  app/api/vigia/clips/[eventId]/route.ts
  lib/vigia-server.ts
  lib/auth.ts                  # login/sessão/pareamento a implementar
```

`lib/vigia-server.ts` (helper de exemplo para consultas JSON; precisa ser chamado apenas por rotas autenticadas):

```ts
import 'server-only';

const allowed = new Set(['health', 'runs', 'status', 'telemetry/latest', 'alerts', 'metrics']);

export async function vigiaGet(path: string, query: Record<string, string> = {}) {
  if (!allowed.has(path)) throw new Error('Rota não permitida');
  const base = process.env.VIGIA_BACKEND_URL;
  const user = process.env.VIGIA_TUNNEL_USER;
  const password = process.env.VIGIA_TUNNEL_PASSWORD;
  if (!base || !user || !password) throw new Error('Backend não configurado');
  const url = new URL(`${base.replace(/\/$/, '')}/${path}`);
  for (const [key, value] of Object.entries(query)) url.searchParams.set(key, value);
  const token = Buffer.from(`${user}:${password}`).toString('base64');
  const res = await fetch(url, {
    method: 'GET', cache: 'no-store', redirect: 'error',
    headers: {
      Authorization: `Basic ${token}`,
      'ngrok-skip-browser-warning': '1',
      Accept: 'application/json',
    },
    signal: AbortSignal.timeout(4000),
  });
  if (!res.headers.get('content-type')?.includes('application/json')) {
    throw new Error(`Resposta upstream não JSON: ${res.status}`);
  }
  return { status: res.status, body: await res.json() };
}
```

Use runtime Node.js no Next.js (Buffer); instale `server-only` se necessário. O helper não implementa login nem autorização. **Não crie um proxy catch-all que aceite método, destino ou caminho arbitrário.** Implemente handlers específicos, validando UUID, limite/offset e acesso à sessão. Propague erros apropriados sem divulgar segredos.

Exemplo do fluxo de `GET /api/vigia/alerts` (esqueleto; `requireSession`, `authorizeRun` e `canSeeAlert` devem ser implementados/conectados ao login, não são funções do backend entregue):

```ts
// Pseudocódigo de Route Handler — completar autenticação antes de publicar.
// 1. requireSession(request) -> 401 se ausente
// 2. validar run_id, offset (>=0), limit (1..100)
// 3. authorizeRun(session, run_id) -> 403 se não associado/autorizado
// 4. const result = await vigiaGet('alerts', {run_id, offset, limit});
// 5. se result.status != 200, propagar erro controlado
// 6. const raw = result.body; // array da FastAPI
// 7. items = raw.filter(alert => canSeeAlert(session, assignment, alert));
// 8. trabalhador: remover IDs alheios e campos desnecessários de items
// 9. retornar {items, nextOffset: offsetNumerico + raw.length}
//    com Cache-Control: private, no-store
```

A rota de status também deve verificar acesso à execução e fornecer apenas campos autorizados. Se ocultar `alerts_count` do trabalhador por privacidade, ajuste o polling para avançar até uma página curta/vazia, sem usar a contagem global. Para detalhes de um alerta e clipes, valide IDs e autorização no servidor antes de consultar o endpoint de evidência. O proxy de clipe deve lidar com Range (quando necessário), Content-Type/Content-Range e streaming dentro dos limites do ambiente Vercel; validar o tamanho real e reprodução em celular. Não enviar a URL Basic Auth ou as credenciais ao navegador. Para a primeira demo, pode restringir clipes ao supervisor e usar o dashboard local como fallback.

Se o frontend atual for React/Vite estático, crie funções server-side equivalentes na Vercel ou um backend intermediário. Não coloque credenciais em variáveis `VITE_` ou `NEXT_PUBLIC_`. O acesso do navegador à mesma origem Vercel evita CORS entre navegador e FastAPI; o CORS não é mecanismo de autenticação. O endereço `127.0.0.1` na Vercel NÃO aponta para o PC de Ivan.

### 7.5. Custos de polling e latência

O [limite documentado](https://ngrok.com/docs/pricing-limits) do plano gratuito consultado em 28/11/2026 é de até 20 mil requisições HTTP e 1 GB de transferência de saída por mês, além de limites de uso/crédito. Quatro consultas upstream por segundo por cliente multiplicam rapidamente a carga. Exemplo: 3 celulares × 2 consultas/s × 300 s = 1.800 requisições em 5 minutos. Faça polling apenas quando necessário, reduza páginas repetidas e monitore a quota. Não confundir RTT do túnel com FPS do modelo.

## 8. QA — roteiro de aceitação

Execute em ordem; registre data, versão do ZIP/commit, Python, Torch, CUDA, GPU, vídeo, navegador, aparelho e resultado. Os testes abaixo são instruções de QA, não resultados de validação em Ivan.

| ID | Teste | Critério esperado |
|---|---|---|
| QA-01 | API inicia / health / Swagger | HTTP 200, 13 operações disponíveis |
| QA-02 | `pytest -q` | 33 testes passam na versão entregue |
| QA-03 | Simulador com `--keep-open` | run criado, alerta ID 3, sem duplicata, depois stale |
| QA-04 | Nova execução sem frame | status waiting; latest 404 tratado como espera |
| QA-05 | Frame menor ou conflitante | 409; último frame não sobrescrito |
| QA-06 | Payload inválido (ex. UUID errado) | 422, nenhum dado inválido aceito |
| QA-07 | Sessões diferentes | IDs de execução e alertas isolados |
| QA-08 | Smoke controlado | evento, clipe MP4 e métricas; identificar como simulação |
| QA-09 | YOLO com RTX 5050 | verificar CUDA real, log, FPS médio, ausência de erro e publicação |
| QA-10 | Carga perdida / none | frontend mostra avaliação indeterminada, não verde |
| QA-11 | Parar motor ou interromper frames | stale após 5 s se sessão não encerrada; finished no encerramento normal |
| QA-12 | Desligar API/túnel em teste separado | frontend sem comunicação; motor não trava por HTTP; dados podem ser perdidos |
| QA-13 | Túnel sem credencial / POST autenticado | acesso negado; GET autenticado 200 |
| QA-14 | Frontend Vercel em Wi-Fi e rede móvel | JSON via proxy, sessão válida, nenhum segredo no bundle/network do cliente |
| QA-15 | Conta ID 3 e conta ID 7 | alerta de ID 3 só chega à conta correspondente e ao supervisor autorizado |
| QA-16 | Alterar run/track e acessar conta alheia | revalidar associação; URL e query manipuladas não dão acesso |
| QA-17 | Alertas duplicados, histórico e reconnect | sem múltiplas vibrações para o mesmo event_id; histórico não vira aviso atual |
| QA-18 | Clipe concluído / indisponível | MP4 reproduzível ou mensagem de espera 404; acesso de outro run negado |
| QA-19 | Áudio e vibração em celular físico | testar ativação, navegador compatível, tela ativa e indisponibilidade |
| QA-20 | Encerrar com Q | resumo disponível, finished, logs de entregas e erros registrados |

Benchmark local (API ligada, gera alertas simulados e consome uma execução na RAM):

```powershell
.\.venv-api\Scripts\python.exe scripts\benchmark_api.py --count 30
```

Para o relatório de QA, separar: FPS de processamento real; tempo de exposição no vídeo; RTT HTTP local; RTT público Vercel/túnel; atraso do polling; tempo observado até sinal no celular. Testar mais de uma repetição e registrar mediana/P95, falhas, dispositivo e método. O RTT local anteriormente registrado (1,066 ms mediano, 2,233 ms P95, n=30) é apenas resultado simulado local, não resultado ponta a ponta ou na RTX 5050. Não divulgar métrica de precisão ou confiança sem teste correspondente.

## 9. Resolução de problemas

| Sintoma | Ação |
|---|---|
| `ModuleNotFoundError` | Verificar interpretador: API e motor têm ambientes distintos; instalar requirements no ambiente correto |
| `CUDA=False` ou erro de kernel GPU | Atualizar driver, verificar build PyTorch CUDA/arquitetura e testar tensor antes do YOLO |
| `WinError 10048` / porta ocupada | `Get-NetTCPConnection -LocalPort 8000`; identificar o processo, não encerrá-lo sem saber qual é; ajustar todas as URLs se mudar porta |
| API responde, mas não há runs | Iniciar motor com `--api-url http://127.0.0.1:8000`; conferir RUN_ID/log. Criar run via simulador para isolar problema |
| `HTTP 404` após reiniciar API | Estado antigo perdido. Reiniciar o motor para criar novo run; o publicador não reconecta automaticamente a outra sessão |
| `HTTP 422` no publicador | Conferir `detail`, exemplos e schema; checar alterações de contrato no motor |
| `HTTP 503` | Limite 32 runs / 1000 alertas por run ou falha gateway. Preservar evidências/logs; reiniciar API somente entre sessões e sabendo que perderá estado |
| `HTTP 401/403` externo | Verificar credenciais/política ngrok; confirmar método GET; não colocar senha no cliente |
| Vercel recebe HTML / 502 / timeout | Verificar túnel, PC ativo, localhost, domínio, quotas, header de aviso e logs; não tratar HTML como JSON |
| Erro CORS no navegador | Verificar se chamou diretamente o túnel em vez de rota Vercel; não desabilitar segurança para resolver |
| Clipe retorna 404 | Pode estar em gravação, faltar arquivo, ser simulação ou run inválido. Conferir `data/evidence/{run_id}` e root compartilhado |
| Nenhum alerta com vídeo real | Conferir zona, exposição, calibração, detecção e cooldown com Vinicius; usar smoke controlado para testar comunicação |
| Celular não vibra | Checar suporte, clique de ativação, aba ativa, permissões e estado da sessão; manter alerta visual |

## 10. Limitações e critérios de entrega

- API em RAM: 32 execuções e 1.000 alertas por execução, sem rotação automática. Reiniciar perde registros e referências aos clipes; os arquivos físicos podem permanecer. Não usar múltiplos workers ou reload em demonstração.
- O publicador coalesce telemetria, possui fila limitada de 128 eventos/clipes, retentativas limitadas e encerramento com tempo máximo. Não garante replay, reconexão automática ou entrega individual. Conferir arquivos locais e logs.
- A API não possui autenticação própria, HTTPS interno, login de usuários, CORS, stream ao vivo, push, MQTT ou confirmação de recebimento. A configuração externa é um caminho de demonstração, não uma segurança industrial completa.
- A associação manual de track ID por execução é uma simulação de identidade, não reconhecimento real do trabalhador.
- Nenhum resultado de precisão YOLO, calibração física, FPS em RTX 5050, vibração móvel ou latência externa foi validado aqui. O sistema auxilia supervisão, não substitui isolamento, sinalização, supervisão ou outras medidas de segurança.

**Checklist de entrega para Daniel e equipe:** API e motor iniciam no PC de Ivan; execução real aparece no dashboard; testes locais passam; túnel autenticado bloqueia escrita; frontend acessa via servidor Vercel; contas individuais validadas (ou claramente apresentadas como simulação); logs e evidências preservados; vídeo de demonstração e fallback local preparados. Encerrar túnel quando não estiver em uso.

### Referências e materiais de apoio

- Código da versão `VIGIA_MVP_completo.zip`: `app/api/routes/`, `app/schemas/`, `app/services/state.py`, `engine/pipeline.py`, `integration/publisher.py`, scripts de inicialização e `README-API.md`/`VALIDACAO.md`.
- OpenAPI gerado diretamente do aplicativo 0.4.0: `VIGIA_OpenAPI_0.4.0.json`.
- PyTorch: https://pytorch.org/get-started/locally/
- ngrok: https://ngrok.com/docs/gateway/traffic-policy/getting-started/agent-endpoints ; https://ngrok.com/docs/gateway/traffic-policy/examples/add-authentication ; https://ngrok.com/docs/gateway/traffic-policy/examples/block-unwanted-requests ; https://ngrok.com/docs/pricing-limits
- Vercel: https://vercel.com/docs/environment-variables/managing-environment-variables

**Validação deste guia:** os 33 testes do ZIP foram executados novamente em Linux e passaram; o OpenAPI foi exportado da instância real da aplicação. Comandos Windows, GPU, túnel autenticado e frontend proposto ainda dependem de execução e validação no ambiente de Ivan. O guia não altera os arquivos do projeto.
