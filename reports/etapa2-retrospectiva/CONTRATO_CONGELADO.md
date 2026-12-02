# Contrato congelado da API V.I.G.I.A. 0.4.0

Data: 29/11/2026. Referência: communication @ b89d3a6b83a3b992ea499a6f34692dc943515baa. Base local /api/v1. Nenhuma mudança no backend, motor, calibrações ou frontend.

## Fonte de verdade e baseline

Executados 48 casos HTTP em create_app(StateService(...)) separado, via TestClient real, além de consultas GET à API localhost existente. Os POSTs ocorreram SOMENTE no store de teste isolado; nenhuma run do processo Uvicorn foi criada/alterada. Casos e respostas em backend-cases.json. O fixture de vídeo copia um clipe preservado para isolated-clips, sem alterar o original.

OpenAPI atual gerado por app.main.create_app, docs/VIGIA_OpenAPI_0.4.0.json, reports/etapa1-local/openapi.json e /openapi.json da API ativa são semanticamente idênticos. SHA-256 canônico (json.dumps(sort_keys=True)): **3b4a54b7acc46fc8f714e62a8317b67517c3604071662b0cfe96550dc00b5fb6**. Baseline desta auditoria: openapi-current.json. Comparação em source-comparison.json; SHA dos arquivos originais em preservation-before.json.

Precedência aplicada: execução atual/testes > schemas/rotas atuais > OpenAPI > README/guia > exemplos. Há lacunas documentais, registradas como **CONFLITO_DE_FONTE documental**, sem editar as fontes: OpenAPI não declara todas as respostas 409/503 e comportamento Range do FileResponse; guia de telemetria lista apenas assessment homography_2d/unavailable e não inclui a extensão depth/geo3d atual; VALIDACAO descreve ensaio Linux histórico, não a validação atual Windows. Usa-se o comportamento executado e o schema atual, sem apagar essas divergências. Não há divergência entre os quatro arquivos OpenAPI comparados.

## Operações nativas (13 operações / 10 caminhos)

| Método/caminho relativo | Entrada | Retorno nativo | Erros / consumidor |
|---|---|---|---|
| GET /health | Nenhuma | 200 {status:"ok",service:"vigia-api"} | Apenas saúde da API; QA/servidor, não prova motor ativo |
| GET /runs | Nenhuma | 200 RunInfo[] em ordem de criação | Sem envelope/paginação; descoberta do monitor |
| POST /runs | RunCreate {camera_id,source_mode} | 201 RunInfo | 422 validação; 503 limite de runs; motor/QA local |
| POST /runs/{run_id}/finish | UUID no path, sem body exigido | 200 RunInfo; idempotente | 404 run ausente;422 UUID; motor/QA |
| GET /status | run_id obrigatório UUID | 200 RunStatus | 404/422; monitor |
| POST /telemetry | {run_id,frame:FrameTelemetry} | 200 TelemetryRecord | 404/409/422; publicador |
| GET /telemetry/latest | run_id obrigatório UUID | 200 LatestTelemetry | 404 sem frame/run;422; monitor |
| GET /alerts | run_id,offset=0,limit=50 | 200 AlertRecord[] | 404/422; monitor |
| POST /alerts | {run_id,event:AlertEvent} | 201 novo;200 repetição idêntica | 404/409/422/503; publicador |
| GET /alerts/{event_id} | UUID event path + run_id query | 200 AlertRecord | 404 evento fora da run/inexistente;422; monitor/validação de clipe |
| GET /alerts/{event_id}/clip | UUIDs; Range opcional; If-Range condicional | 200 MP4 completo;206 parcial | 404 indisponível,400 range inválido,416 fora do tamanho,422 UUID; consumidor autorizado |
| GET /metrics | run_id obrigatório UUID | 200 MetricsRecord | 404 sem resumo/run;422; monitor |
| POST /metrics | {run_id,metrics:Metrics} | 200 MetricsRecord | 404/409/422; publicador |

**Não existe GET /telemetry**: 405 observado. Não há SSE, push, câmera/JPEG ao vivo ou escrita pública autenticada nativa. FastAPI local não tem login, Basic, autorização por usuário ou HTTPS. A Etapa 3 oferece somente um subconjunto GET e um contrato próprio projetado; isso não muda os retornos nativos acima.

## Tipos, campos e valores

Os tipos completos foram gerados em generated/backend.d.ts com openapi-typescript 7.13.0, sem substituir frontend/lib/contracts.ts. O arquivo conserva required, enums, tuple/array, referências e null; restrições/validadores Pydantic de negócio continuam normativas mesmo quando não representáveis por TypeScript.

- RunCreate: camera_id string 1..80, padrão alfanumérico/_/-; source_mode simulation|video|camera. RunInfo acrescenta run_id UUID, created_at datetime e finished_at datetime|null com default null (opcional no OpenAPI; presente nas respostas atuais).
- RunStatus: run:RunInfo, state waiting|receiving|stale|finished; latest_frame_id inteiro>=0|null; last_telemetry_at datetime|null; telemetry_age_s number|null; stale_after_s number; alerts_count inteiro>=0; metrics_available boolean. Esses campos são required no schema. finished_at=null não comprova frescor.
- TelemetryIn: {run_id,frame}. TelemetryRecord acrescenta received_at datetime. LatestTelemetry={telemetry:TelemetryRecord,stale:boolean,run_finished:boolean}.
- FrameTelemetry: frame_id e timestamp_ms inteiros>=0; vision; risk; depth?:Depth|null. Ausência de depth é aceita no POST antigo e serializada como null na resposta atual. Timestamp é tempo de mídia, não horário absoluto.
- vision.load={bbox:[x1,y1,x2,y2] inteiros, status:tracking|lost, velocity_px_s:[vx,vy] números}; hook={point:[x,y] inteiro|null,status:tracking|lost}; people=[{id:inteiro>=-1,bbox,foot_point:[x,y]}]. tracking do gancho exige ponto; bbox deve ter coordenadas ordenadas.
- risk={scale,zones,risk,signals,unassessed_person_ids}. O caminho **risk.risk** é intencional, não achatado. zones contém exatamente red e yellow; cada polygon é lista de polígonos, cada polígono com ao menos três pontos inteiros. Em indeterminate as listas de polígonos ficam vazias.
- risk.risk={status:monitoring|intrusion_detected|indeterminate,level:green|yellow|red|none,person_ids:inteiros>=0[],assessment}. intrusion_detected exige red e IDs ativos; demais estados não têm IDs ativos. indeterminate exige none/unavailable/IDs vazios. Carga lost equivale a indeterminate, e vice-versa.
- assessment: homography_2d|unavailable|geo3d_altura_medida|geo3d_pendulum|geo3d_pendulum+scale. Scale={person_height_px:number>0,source:homography_local_scale|homography_human_scale|homography_default}. Signals: strong_sway|people_grouped|load_descending_fast. unassessed_person_ids pode conter -1.
- Depth: prumo_m?,escala_m?,final_m? números|null default null; peso_escala,erro_h_m,largura_px números; prumo_ok boolean; metodo assessment. Valores negativos de estimativa são permitidos, não devem ser truncados para zero.
- AlertEvent: frame_id,timestamp_ms inteiros>=0; person_ids lista não vazia de inteiros>=0, únicos e ordenados na validação; level:"red"; assessment; approximate boolean; scale; swing_radius_m>=0; load_moving boolean; unassessed_people inteiro>=0; signals; clip?:string|null default null. clip é basename, não URL. AlertIn={run_id,event}; AlertRecord acrescenta event_id UUID e received_at datetime.
- Metrics: video/modelo strings normalizadas para basename, frames/alertas_criticos inteiros>=0; fps_medio number>=0|null; pct_indeterminado/pct_aproximado 0..100; angulo_max_observado_deg>=0|null; cobertura_balanco_pct 0..100|null; escala_px_por_m>0; escala_fonte enum de Scale; imgsz inteiro>0; largura_carga_m>0; video_processado?:string|null; profundidade?:DepthSummary|null.
- DepthSummary: metodo string, pct_fusao_escala/pct_prumo_congelado/pct_escala_descartada/erro_altura_admitido_m números; erro_altura_medio_m?:number|null. Métricas nativas são requeridas mesmo quando o valor é null, salvo os opcionais indicados. MetricsRecord={run_id,metrics,received_at}.
- Models proíbem campos extras e números NaN/Infinity. Model validators impõem relações que OpenAPI/types estáticos não descrevem integralmente. Datas de registros vêm de utc_now UTC do serviço; IDs de pessoas são tracks locais à run, não identidade autenticada.

## Estados, tempo e idempotência

Status tem precedência finished > waiting (sem frame) > stale (idade>=5s por padrão) > receiving. A idade usa relógio monotônico do servidor, não timestamp_ms da mídia. latest em run finished retorna stale=true,run_finished=true. Retransmitir o mesmo frame não renova frescor. Telemetria menor, mesmo frame com outro payload ou timestamp regressivo gera409. finish repetido mantém o mesmo encerramento.

Publicação de alerta é deduplicada por **run_id + frame_id** quando o evento é idêntico, devolvendo o mesmo event_id e received_at. Payload diferente no mesmo frame gera409. Retry idêntico de alerta é aceito inclusive após finish, pois verificação precede require_open; novo alerta após finish não. Telemetria e métricas após finish geram409, mesmo que idênticas. event_id é gerado pelo servidor e serve ao consumidor para deduplicar notificações, não é campo de POST AlertIn.

received_at é horário de recepção UTC; timestamp_ms é relógio da mídia. Não calcular latência fim a fim subtraindo ambos. Métricas podem existir antes de finish se publicadas; metrics_available não implica câmera/motor ativo.

## Paginação e limites

GET alerts é array, ordenado por INSERÇÃO, não necessariamente frame/timestamp. Teste inseriu frame200 antes de frame2 e confirmou essa ordem. offset>=0,limit1..100, default50. Página esgotada é200 []. Não há cursor, nextOffset, hasMore, items ou data nativos. Próximo offset do adaptador deve somar tamanho BRUTO, nunca o filtrado. Runs não têm paginação. Settings padrão: 32 runs em RAM,1000 eventos/run,stale5s; testes de capacidade usaram Settings reduzido no store isolado. A API não pagina por pessoa.

## Erros e binários

- 404 de negócio: {detail:string}, run/event ausente, telemetria inicial, métricas ainda ausentes. Clipe também pode retornar404 transitório enquanto grava/copia, se clip=null ou arquivo ausente/vazio. Não implica vídeo disponível após retry garantido.
- 409: {detail:string}, sessão encerrada, telemetria regressiva ou conflito de frame/alerta.
- 422: {detail:[...]} com erros de validação FastAPI/Pydantic; não encaminhar dados de input potencialmente sensíveis ao navegador sem projeção.
- 503: {detail:string}, capacidade excedida, sem evento/run armazenado. Não confundir com indisponibilidade de gateway externo.
- 405: método não registrado; 400 em Range inválido pode ser texto. API local não fornece401/403 por identidade; essas respostas pertencem a camadas externas.
- FileResponse entrega video/mp4 e Content-Length. Range simples gera206 com Content-Range bytes A-B/N e body parcial; tamanho inválido gera416 com corpo vazio, Content-Range legado */N nesta versão Starlette. OpenAPI não descreve todos esses detalhes; provas em backend-cases.json e stage3-contract-checks.json.
- If-Range divergente manda ignorar Range e retornar200 completo na API real. Esse comportamento não está sendo preservado pela Etapa 3: conflito C1, documentado separadamente. Nenhum header de autenticação foi usado em relatório.

## Garantias ausentes

Sem persistência/replay após reinício, rotação de clipes, garantia de entrega pessoal, identidade de funcionário, latência externa certificada, tempo real sustentado ou confirmação de segurança por green/ausência de alerta. Não inferir dimensões da imagem a partir do elemento HTML; o contrato não traz resolução do vídeo, JPEG ou confiança individual do detector. Profundidade é da carga, não das pessoas. Proteção externa e login real seguem pendentes conforme relatório da Etapa 3.
