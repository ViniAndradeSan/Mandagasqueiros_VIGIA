# Comparação semântica de tipos — backend versus Etapa 3

Baseline: openapi-current.json, SHA canônico 3b4a54b7acc46fc8f714e62a8317b67517c3604071662b0cfe96550dc00b5fb6. Tipos gerados por openapi-typescript 7.13.0 em generated/backend.d.ts. Nenhum tipo de produção foi substituído.

generated/type-comparison.ts faz atribuições estruturais nas duas direções, apenas na pasta de evidências. Compilação diagnóstica com os @types/node já instalados: três erros TS2322 esperados (RunInfo/RunStatus finished_at, MetricsRecord escala_fonte); log final em generated/type-comparison-resolved.log. Não é falha nova do build da Etapa 3. O primeiro comando sem typeRoots produziu erros de resolução de tipos do Node, resolvidos somente no comando da auditoria, sem instalar/alterar dependências.

| Elemento | Contrato gerado / comportamento real | Etapa 3 | Classificação e impacto |
|---|---|---|---|
| RunInfo.finished_at | Opcional string|null na especificação; serviço sempre serializa default null | Obrigatório string|null, contracts.ts:5 | Potencialmente quebradora em payload legal que omita o campo; compatível com todas as respostas atuais testadas. Ajuste proposto, não aplicado |
| RunStatus.run.finished_at | Mesma propriedade aninhada | Também obrigatório | Mesma diferença, propaga o primeiro TS2322; sem erro nas respostas reais |
| Metrics.escala_fonte | Enum com três valores | string, contracts.ts:19 | Aceita toda saída atual, mas perde validação estática/runtime do enum; frontend→tipo nativo não atribuível. Ajuste defensivo não quebrador |
| RunInfo demais campos | UUID/string, source_mode enum, datas | UUID normalizado, enum preservado | Compatível; normalização minúscula deliberada |
| RunStatus demais campos | Todos os campos required, quatro estados e nulos explícitos | Correspondentes | Compatível no supervisor; trabalhador usa projeção distinta explícita |
| Telemetry/LatestTelemetry | telemetry.frame.risk.risk e stale/run_finished | Nesting e campos preservados | Compatível, sem achatamento silencioso |
| FrameTelemetry.depth | Opcional Depth|null | optional().nullable() | Compatível. Ausente e null foram exercitados |
| Depth.prumo_m/escala_m/final_m | Opcionais number|null | Opcionais number|null | Compatível; negativos preservados |
| Assessment/Signal/TrackingStatus/RiskLevel/RiskStatus | Enums atuais incluindo geo3d_* e unavailable | Correspondentes | Compatível; guia textual antigo é incompleto |
| AlertRecord/AlertEvent | Campos nativos e clip opcional|null | Schema estrutural correspondente | Compatível backend→schema; saída do handler é adaptada |
| Metrics.video_processado/profundidade e DepthSummary.erro_altura_medio_m | Opcionais/null | Opcionais/null | Compatível; fixtures antigos e respostas reais aprovados |
| PixelBox/PixelPoint, TrackId, positivos/percentuais | Tuplas inteiras; limites >=-1,>0,0..100; validadores de coerência | Números/inteiros mais amplos em pontos, IDs, scale, porcentagens e imgsz | Compatível para saída válida atual, mas validação menos estrita contra upstream malformado. MEDIO, melhoria defensiva, não uma falha observada do produtor |
| Validators Pydantic | lost⇔indeterminate; status/level/IDs coerentes; zonas red/yellow únicas; bbox ordenada; IDs únicos no alerta | Zod valida estrutura/enums, não reproduz todos os validators | Não equivale a validação completa do contrato semântico. Endurecimento proposto; não houve resposta atual incoerente observada |
| Campos extras | Pydantic forbid; generated expressa interfaces conhecidas | Zod remove extras | Extensão deliberada defensiva: impede repasse de dados inesperados; não reproduz rejeição Pydantic |
| Inteiros sem limite superior Pydantic | TS gerado number, sem expressar precisão arbitrária Python | Zod int usa inteiro seguro JS | Limite tecnológico potencial futuro. Não há frames/contagens próximos disso nos ensaios; não prometer precisão além de Number.MAX_SAFE_INTEGER |
| Strings datetime | JSON schema date-time; serviço usa UTC | Zod datetime UTC | Compatível com utc_now atual; offsets de outro produtor requerem revisar contrato, não inferir aceitação universal |

## Extensões deliberadas do adaptador (não nativas da FastAPI)

- GET alerts nativo é AlertRecord[]. Next devolve {items,nextOffset,hasMore}; cursor calculado pelo tamanho bruto. Todos os itens continuam associados à run autorizada.
- Supervisor: alerta inclui event.clip_available e omite event.clip. Worker: apenas run_id,event_id e event.frame_id/timestamp_ms/person_ids próprio/level/assessment/approximate; não tem received_at ou campos de terceiros. São DTOs projetados, não AlertRecord completo.
- Worker status omite alerts_count/metrics_available/latest_frame_id. Worker telemetry devolve DTO com personal_assessment, sem vision/risk/depth globais. Não é LatestTelemetry nativo.
- Metrics do supervisor omite video,modelo,video_processado. Não deve ser tipado como MetricsRecord integral pelo futuro consumidor.
- Next usa {error:code}, não {detail:...}; 409/422/503 upstream JSON são normalizados para502. 400/401/403/405/503 locais representam validação, autorização, método e configuração. 404 mantém status; clipe404 acrescenta retryable/Retry-After. Essas diferenças são explícitas no código/README, não um envelope inventado tratado como nativo.
- O conflito C1 é de semântica HTTP Range/If-Range, não de JSON/TypeScript, e precisa de autorização para correção.

## Ajustes propostos, sem aplicação

1. Usar tipos gerados como referência e exportar DTOs distintos das projeções, evitando casts de trabalhador/supervisor para tipos nativos.
2. Tornar o enum escala_fonte explícito e documentar required versus default-null de finished_at; aceitar ausência se for política aprovada, sem alterar backend.
3. Completar testes/validações semânticas para dados upstream incoerentes e limites numéricos. Isso é endurecimento; não se deve inventar garantias sobre entradas não produzidas pelo backend atual.
4. Corrigir o guia textual de assessment/depth e tabelas de erros/OpenAPI em tarefa autorizada separada. Nesta auditoria as fontes permaneceram intactas.
