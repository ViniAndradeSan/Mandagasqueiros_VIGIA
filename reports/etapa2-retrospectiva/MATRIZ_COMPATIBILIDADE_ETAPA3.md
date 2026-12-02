# Compatibilidade da Etapa 3 — auditoria retrospectiva

Atualização após autorização da opção A: **C1 RESOLVIDO; ETAPA_3_VALIDADA no escopo local testado.** As tabelas e linhas abaixo registram o diagnóstico histórico anterior; o fechamento e as provas atuais estão ao final e em correcao-if-range/RESULTADO.md. Os demais ajustes propostos não foram aplicados.

## Inventário por arquivo/componente

| Arquivo(s) | Auditoria | Estado / evidência |
|---|---|---|
| frontend/lib/auth.ts:5–56 | UUID, claims HMAC, sessão expirada/duplicada, grants server-side, scope run/câmera/track | Compatível com interface provisória explícita, fail-closed; login real ainda não integrado |
| frontend/lib/contracts.ts:5–20 | RunInfo, RunStatus, LatestTelemetry, AlertRecord, MetricsRecord | Compatível com payloads atuais; diferenças de tipos/validadores em DIFERENCAS_TIPOS.md |
| frontend/lib/upstream.ts:13–26 | URL fixa, allowlist, privacidade de Basic | Compatível; sem destino/método arbitrário; HTTP só loopback com opt-in |
| frontend/lib/upstream.ts:28–53 | Queries, Range, método GET, no-store, redirect:error, timeout | Range simples compatível; **C1: If-Range é descartado** |
| frontend/lib/upstream.ts:55–72 | Content-Type antes do parse,2MiB,schemas,erros | Compatível via adaptador explícito; 404 preservado e outros erros upstream normalizados502 |
| frontend/lib/handlers.ts:10–38 | Query estrita,UUID,offset,limit,run,câmera,projeções | Compatível; extensão deliberada mais restrita que FastAPI |
| frontend/lib/handlers.ts:39–90 | Sessão/autorização antes de upstream, dados só do escopo | Compatível; não há handler catch-all ou escrita upstream |
| frontend/lib/handlers.ts:54–62 | Fluxo do clipe e evento | Escopo compatível; não transporta If-Range: integra C1 |
| frontend/lib/handlers.ts:69–79 | Telemetria pessoal com gates de frescor/visibilidade | Compatível para produtores válidos; sem mensagem de segurança confirmada |
| frontend/lib/handlers.ts:87–89 | Paginação após filtro | Compatível: offset + raw.length, página vazia filtrada avança |
| frontend/lib/clip.ts:5–42 | MP4, stream, Content-Length/Range,404 transitório,416 | Simples200/206/416 compatíveis; C1 também exige rever rejeição de200 quando Range condicional não corresponde |
| frontend/lib/errors.ts:5–12 | Cache-Control private,no-store, Vary Cookie, nosniff,405 | Compatível; detalhes upstream não expostos |
| frontend/app/api/vigia/runs/route.ts | GET handler runs; Node,dynamic; demais métodos405 | Compatível |
| frontend/app/api/vigia/status/route.ts | GET status com run_id; demais405 | Compatível |
| frontend/app/api/vigia/telemetry/route.ts | GET encaminhado especificamente a telemetry/latest | Compatível; não inventa GET /telemetry no backend |
| frontend/app/api/vigia/alerts/route.ts | GET alerts projetado/paginado; demais405 | Compatível |
| frontend/app/api/vigia/metrics/route.ts | GET metrics supervisor; demais405 | Compatível |
| frontend/app/api/vigia/clips/[eventId]/route.ts:5 | Params assíncronos, handler clip | Rota correta; fluxo interno afetado por C1 |
| frontend/app/layout.tsx, page.tsx | Página mínima, sem dados/segredos renderizados | Compatível; não é dashboard operacional |
| frontend/app/session-check.tsx:5–9 | Fetch same-origin runs, 401/erro controlados | Compatível; não notifica por cor/telemetria |
| frontend/next.config.ts,package.json,package-lock.json,tsconfig.json,next-env.d.ts | Runtime/build/tipos/versões fixadas, sem env público | Sem divergência contratual; nenhum arquivo alterado nesta auditoria |
| frontend/.gitignore,.env.example,README.md | Ignora env real; placeholders vazios; provisórios explícitos | Compatível; documentação não afirma login externo pronto |
| frontend/tests/security.test.ts | 24 testes existentes repetidos | 24 PASS; não cobriam If-Range |
| frontend/tests/http-integration.ts | Lido e comparado ao resultado preservado | 24 verificações locais anteriores; não executado nesta auditoria para não sobrescrever evidência da Etapa3. Cobria Range simples, não condicional |

## Backend → Route Handler

| Backend (prefixo /api/v1) | Next (prefixo /api/vigia) | Contrato do consumidor |
|---|---|---|
| GET health | Não exposto | QA local, não obrigação de proxy público |
| GET runs | GET runs | Array filtrado por grants e câmera |
| GET status | GET status | Status nativo supervisor / DTO mínimo worker |
| GET telemetry/latest | GET telemetry | LatestTelemetry supervisor / DTO pessoal worker |
| GET alerts | GET alerts | {items,nextOffset,hasMore} criado pelo adaptador |
| GET alerts/{event_id} | Usado internamente pelo clipe | Verifica evento/run antes do binário; sem endpoint público de detalhe nesta etapa |
| GET alerts/{event_id}/clip | GET clips/{eventId} | Supervisor apenas; Range condicional em conflito |
| GET metrics | GET metrics | Supervisor, campos de arquivos removidos |
| POST runs,finish,telemetry,alerts,metrics | Nenhum | Motor/QA local; frontend não publica dados |

## Estado API → mensagem permitida

| Estado/condição | Mensagem/ação permitida | Não inferir |
|---|---|---|
| waiting;latest404 inicial | Aguardando telemetria; consultar status | Verde/segurança atual |
| receiving + frame fresco | Exibir avaliação atual com fonte simulation/video/camera | Câmera ao vivo somente pelo enum |
| stale ou latest.stale | Comunicação desatualizada; invalidar avaliação atual | Manter verde anterior como atual |
| finished ou run_finished | Execução encerrada, dados históricos | Exposição/segurança atual |
| indeterminate,none,unavailable,load lost | Não consigo avaliar | Sem risco |
| monitoring/green | Sem intrusão indicada pelo algoritmo | Área segura, identidade reconhecida |
| monitoring/yellow | Atenção indicada | Novo evento crítico |
| red antes do dwell | Zona crítica ocupada | Novo evento/notificação somente por cor |
| intrusion_detected com IDs ativos | Exposição ativa indicada | Novo event_id; notificação deve vir de alerts |
| Falha HTTP/timeout/HTML | Sem comunicação/dados indisponíveis | Estado verde ou confirmação negativa |
| Worker sem ID visível/avaliável | not_evaluable | Trabalhador identificado/seguro |

O DTO pessoal usa critical/no_personal_alert_confirmed/not_evaluable; isso não é enum nativo. O código atual não implementa notificação móvel nem feed de eventos no cliente, portanto deduplicação de notificação por event_id ainda é requisito para o consumidor futuro, não funcionalidade já validada.

## HTTP/erro → rota Next e consumidor

| Backend/entrada | Next atual | Consumidor permitido / observação |
|---|---|---|
| 200 JSON válido | 200, DTO autorizado | Renderizar apenas contrato do papel |
| 201 de POST | Não há POST upstream no BFF | Publicador local apenas |
| Telemetria/métricas404 inicial | 404 {error:not_found} | Tratar como espera se status comprovar run; 404 isolado não distingue perda da run |
| Run/event404 | 404 {error:not_found} | Redescobrir runs/verificar scope; sem confirmação de segurança |
| Clip404 | 404 {error:clip_unavailable,retryable:true},Retry-After2 | Permitir retry limitado; também pode ser ausência permanente |
| 409/422/503 upstream JSON | 502 {error:upstream_unavailable} | Normalização deliberada; não apresentar como status nativo preservado. Parar avaliação; não retry infinito |
| 401/403 upstream/gateway | 502 controlado | Não expor motivo/credenciais do túnel |
| Query/UUID/paginação inválida no cliente | 400 | Corrigir entrada; difere do422 nativo por política do adaptador |
| Sessão ausente/inválida | 401 | Autenticar; nenhuma consulta upstream |
| Run fora de grants,worker metrics/clip | 403 | Acesso negado antes do upstream |
| Configuração privada ausente | 503 após sessão válida | Operador configurar; não tentar interpretar risco |
| Timeout fetch/body | 504 | Sem comunicação; ambos testados |
| HTML,JSON inválido,schema incompatível,corpo excessivo | 502 | Indisponível; detalhes privados descartados |
| Range simples válido | 200/206 | Reproduzir binário no escopo autorizado |
| Range fora do arquivo | 416 normalizado bytes */N | Revalidar tamanho; sem JSON de risco |
| Range com If-Range divergente | **API200;Next206** | **C1 material: versão condicional perdida** |
| Método proibido | 405 AllowGET | Não efetuar POST/HEAD externo |

## Campo → tipo/adaptador/consumidor

| Campo nativo | Tipo/uso na Etapa3 | Consumidor |
|---|---|---|
| RunInfo UUID,camera_id,source_mode | runSchema + grant exato run/câmera | Runs autorizadas ambos papéis |
| finished_at,state,latest flags | runSchema/statusSchema/latestSchema | Frescor/encerramento, sem segurança inferida |
| telemetry.frame.risk.risk | latestSchema preserva aninhamento | Supervisor; worker via projeção explícita |
| frame.depth | optional/nullable com enum atual | Supervisor; removido do worker |
| vision.people/id/foot/bbox | latestSchema | Supervisor; worker não recebe lista/bbox |
| person_ids de alertas | alertSchema e filtro track_id | Worker recebe só o próprio ID; supervisor recebe run autorizada |
| event_id | UUID de registro | Link de clipe e futura dedup por evento |
| event.clip | string|null nativa | Não entregue como caminho; supervisor vê clip_available e usa event_id |
| received_at | string datetimeUTC | Supervisor; removido em alerta worker |
| timestamp_ms | inteiro de mídia | Ambos no evento projetado; sem cálculo de RTT |
| alerts_count/metrics_available | statusSchema | Supervisor apenas |
| Metrics/profundidade | metricsSchema;opcionaisnull | Supervisor, sem nomes de arquivos |
| received_at versus timestamp_ms | Sem transformação temporal | Nenhuma promessa de latência ponta a ponta |

## Autorização esperada e encontrada

| Papel/condição | Runs/status | Telemetria | Alertas | Métricas | Clipe |
|---|---|---|---|---|---|
| Sem sessão / cookie forjado/expirado | 401 | 401 | 401 | 401 | 401 |
| Subject sem grant da run | Omitida/403 | 403 | 403 | 403 | 403 |
| Câmera divergente no grant | Omitida/403 | 403 | 403 | 403 | 403 |
| Worker associado | Projeção mínima | Pessoal mínima | Só o próprio track,IDs alheios removidos | 403 | 403 |
| Supervisor autorizado | Escopo run/câmera | Telemetria validada | Eventos do escopo | Projeção sem nomes de arquivos | Após verificar evento/run |

Login não foi implementado e nunca foi tratado como pronto no relatório Etapa3. A fronteira provisória HMAC/grants é efetiva e falha fechada; não é stub que autoriza qualquer pessoa. O emissor não é rota pública/Server Action. A autorização final de usuários e gestão de identidade continuam pendentes sem serem exigidas retroativamente desta etapa.

## Achados priorizados

### C1 — MEDIO, material: If-Range descartado

- Arquivo/linhas: handlers.ts:54–62; upstream.ts:36–49; clip.ts:5–6 e28.
- Esperado: versão If-Range divergente faz backend retornar arquivo completo200, ignorando Range.
- Encontrado: handler lê só Range; upstream não recebe If-Range; devolve206 com100bytes em vez de200 com3.613.282bytes.
- Impacto: consumidor pode receber fragmento quando condicionou a leitura a outra versão; risco de composição/revalidação incorreta de mídia. Não foi observada corrupção real nem vazamento de autorização. A API não promete imutabilidade de arquivo por evento.
- Prova: stage3-contract-checks.json e stage3-contract.log; mesma run,event,Range e If-Range, requisições reais, credenciais somente efêmeras em memória.
- Proposta recomendada: transportar If-Range por allowlist restrita e preservar200 legítimo nesse caso; validar206 condicionado e metadados sem copiar headers arbitrários. Alternativa conservadora: rejeitar explicitamente If-Range em vez de ignorar. Nenhuma aplicada.
- Potenciais arquivos: frontend/lib/handlers.ts,upstream.ts,clip.ts,tests/security.test.ts,tests/http-integration.ts,README.md. Correção possível sem alterar backend: SIM.

### T1 — MEDIO, diferença de especificação opcional

contracts.ts:5 exige finished_at, enquanto OpenAPI aceita omissão. Uma resposta legal omitindo campo seria rejeitada502, mas todas as saídas do aplicativo atual serializam o default null e passaram. Classificado potencialmente quebrador futuro, não falha atual observada. Proposta: aceitar ausência/default null com teste, somente após autorização. Afeta contracts.ts/testes/DTOs documentados.

### T2 — BAIXO, validação menos estrita

contracts.ts:9–19 amplia escala_fonte para string nas métricas e não reproduz integralmente limites/relações Pydantic. Não rejeita saídas válidas atuais, mas enfraquece a detecção de resposta upstream malformada. Proposta: completar enums/refinements e testes isolados após autorização; não alterar backend/limiares. Detalhes em DIFERENCAS_TIPOS.md.

### D1 — BAIXO, fontes textuais incompletas

Guia assessment/depth e erros incompletos no OpenAPI; comportamento de validators,Range/idempotência requer código/testes. Contrato congelado registra precedência, sem corrigir documentos de produção.

### E1 — INFORMATIVO, adaptadores deliberados

Envelope de alertas,projeções,limites2MiB/256MiB,offsetmáximo1M,erros fixos e métodos405 são políticas explícitas da Etapa3. Não são formatos nativos. Ainda faltam tipos de saída DTO exportados; propor como ajuste não quebrador. Não há evidência de segredo no cliente neste build; arquivos/evidências da Etapa3 preservados, verificação original limitada às amostras registradas.

**Veredito: CONFLITO por C1. Nenhuma correção aplicada; aguardar autorização explícita antes de modificar a Etapa3.**

## Fechamento autorizado de C1

O veredito histórico acima foi superado pela correção da opção A autorizada pelo usuário. handlers.ts valida If-Range antes do upstream; upstream.ts permite seu envio somente ao recurso clip com Range; clip.ts preserva o fallback200 condicional e valida206/metadados. Apenas ETag/Last-Modified válidos são devolvidos, por allowlist; cookies e demais headers continuam bloqueados.

| Cenário | Backend real | Next corrigido | Estado |
|---|---|---|---|
| Sem If-Range, Range simples | 206 | 206 | PASS |
| ETag forte correspondente | 206,100bytes | 206,100bytes | PASS |
| Data HTTP correspondente | 206,100bytes | 206,100bytes | PASS |
| ETag divergente | 200,3.613.282bytes | 200,3.613.282bytes | PASS |
| Data divergente | 200,3.613.282bytes | 200,3.613.282bytes | PASS |
| If-Range inválido | Não consultado pelo handler | 400 | PASS |
| Range fora do arquivo,condição correspondente | 416 | 416 normalizado | PASS |
| Clipe ausente,condição válida | 404 em fixture | 404 Retry-After2 | PASS |

Suites:34testes frontend,33backend e33verificaçõesHTTP aprovados. Build/typecheck aprovados. C1 fechado sem modificar backend nem segurança. Decisão atual **COMPATIVEL_COM_AJUSTES_NAO_QUEBRADORES / ETAPA_3_VALIDADA**, com os limites de autenticação real e acesso externo já declarados. Não iniciou Etapa4.
