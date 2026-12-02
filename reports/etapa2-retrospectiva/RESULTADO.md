# Veredito atual após correção autorizada de If-Range

- Status atual: **COMPATIVEL_COM_AJUSTES_NAO_QUEBRADORES**. Conflito material C1 **RESOLVIDO**, com aprovação explícita da opção A pelo usuário.
- Decisão atual: **ETAPA_3_VALIDADA** no escopo de compatibilidade do contrato e integração local. Login real/proteção externa continuam pendências previamente declaradas; não são considerados implementados por esta correção.
- Backend, motor, calibrações e autenticação/autorização preservados. Alteração de produção limitada a frontend/lib/handlers.ts,upstream.ts,clip.ts; demais mudanças somente em testes/documentação relacionados.
- Novas evidências: correcao-if-range/RESULTADO.md e correcao-if-range/http/http-integration.json. O diagnóstico abaixo permanece como histórico anterior à autorização/correção.

# Veredito original da Etapa 2 retrospectiva (histórico)

- Status: **CONFLITO**.
- Etapa 3 preservada: **SIM**.
- Produção modificada: **NÃO**.
- Etapa 4 e posteriores: não executadas.
- Motivo: o caminho de clipe da Etapa3 descarta If-Range e altera o resultado de um Range condicional válido. Prova diferencial em API real, sem alterar arquivos de produção.

## Fonte de verdade

- Branch/commit: communication @ b89d3a6b83a3b992ea499a6f34692dc943515baa.
- OpenAPI usado: openapi-current.json gerado pelo app atual. Hash canônico 3b4a54b7acc46fc8f714e62a8317b67517c3604071662b0cfe96550dc00b5fb6.
- docs/VIGIA_OpenAPI_0.4.0.json, captura da Etapa1 e OpenAPI vivo são semanticamente iguais ao atual.
- Incompletudes documentais: erros409/503/Range e validators não totalmente descritos pelo OpenAPI; guia textual não acompanha todos os assessments geo3d/depth. Registradas no contrato como conflito documental/lacunas, resolvidas pela precedência execução > código/schema > OpenAPI > texto. Nada foi sobrescrito.

## Contrato congelado

CONTRATO_CONGELADO.md descreve13operações,10caminhos; POST/GET separados, retorno array nativo de runs/alerts, risk.risk preservado, depth opcional/null, métricas nullable, enums atuais, estados waiting/receiving/stale/finished, semântica pessoal e limites.

Paginação é por inserção, offset>=0,limit1..100,default50; não é ordenação por frame. O Next cria seu próprio envelope e avança pelo tamanho bruto, corretamente. Deduplicação de publicação é por run_id+frame_id com payload igual; event_id é gerado pelo servidor e usado no consumo de eventos. Não há GET /telemetry (405), somente POST /telemetry e GET /telemetry/latest.

Erros404/409/422/503 foram observados em store isolado, incluindo latest404 inicial, clip404, conflito de frame, pós-finish e capacidade. Range200/206/416 foi observado. Os códigos Next e suas projeções são diferenciados dos nativos em MATRIZ_COMPATIBILIDADE_ETAPA3.md.

## Compatibilidade da Etapa 3

| Componente | Estado | Evidência / impacto |
|---|---|---|
| Runs/status/telemetria/alertas/métricas | Compatível com respostas atuais | Payloads preservados e isolados aceitos; envelope/projeções explícitos |
| Paginação | Compatível | offset+raw.length, incluindo filtro vazio; testes existentes aprovados |
| Sessão/autorização provisória | Compatível com escopo declarado | HMAC/grants fail-closed; login real não foi declarado pronto |
| Allowlist,query,métodos,Content-Type,timeout,cache | Compatível no escopo testado | 24 testes existentes; testes complementares de erro |
| Clipes simples200/206/404/416 | Compatível | Provas anteriores e48casos backend isolados |
| Clipes condicionais If-Range | **CONFLITO material C1** | Backend200 completo versus adaptador206 parcial |
| Tipos gerados versus schemas frontend | Diferenças explícitas | finished_at opcional e escala_fonte ampla;3diagnósticos TS2322 esperados |
| Segredos/cliente | Sem nova exposição identificada | Módulos server-only,env privados,evidências Etapa3 intactas; não houve credencial real nos testes |

## CONFLITO DETECTADO — C1

- Severidade: **MEDIO**, material segundo a regra de recuperação para Range incorreto.
- Arquivo/linha: frontend/lib/handlers.ts:54–62;frontend/lib/upstream.ts:36–49;frontend/lib/clip.ts:5–6,28.
- Contrato real: Range bytes=0-99 com If-Range de versão divergente retorna200 e3.613.282bytes, sem Content-Range.
- Implementação Etapa3: descarta If-Range, encaminha só Range, recebe/devolve206 e100bytes, Content-Range bytes0-99/3613282.
- Impacto: o consumidor não recebe o fallback completo esperado quando condiciona a requisição à versão; pode compor/revalidar mídia incorretamente. Não foi observada corrupção, vazamento de dados ou desvio de autorização.
- Evidência: stage3-contract-checks.json, entrada conditional_range_real_backend_vs_adapter; stage3-contract.log. Mesmo run/event e cabeçalhos de requisição; backend local real e handler de produção importado sem alteração.
- Correção recomendada: suportar If-Range por allowlist e validação restritas, preservar200 legítimo para versão divergente e206 para versão válida, sem aceitar destino/método/headers arbitrários. Atualizar testes de regressão simples+condicionais.
- Arquivos potencialmente afetados: handlers.ts,upstream.ts,clip.ts,tests/security.test.ts,tests/http-integration.ts e README.md do frontend.
- Posso corrigir sem alterar backend? **SIM**.
- **Aguardando autorização antes de modificar produção.**

Opções: (A,recomendada) implementar suporte condicional correto, mantendo autorização e streaming; (B) rejeitar explicitamente If-Range com erro controlado e documentar limitação; (C) manter implementação, sem validar compatibilidade plena de clipes. Não aplicar B como fallback silencioso. Nenhuma opção aplicada nesta auditoria.

## Ajustes não quebradores propostos

- Exportar DTOs próprios das projeções para não confundir formatos Next com tipos FastAPI.
- Explicitar enum escala_fonte nas métricas e completar documentação de constraints/validadores. Aceitar finished_at ausente exige teste e aprovação, embora o produtor atual sempre emita null/default.
- Documentar precisamente o mapeamento deliberado409/422/503 upstream→502 Next e a diferença entre espera inicial e perda da run.
- Atualizar textos antigos sobre assessments/depth em uma tarefa autorizada separada.

Nenhum ajuste aplicado automaticamente.

## Testes executados

1. freeze_contract.py: **48 casos HTTP aprovados** em FastAPI/store isolados; grava somente relatórios/fixtures novos. Consulta viva apenas GET OpenAPI.
2. npm test no frontend existente: **24/24 aprovados**, resultado novo em stage3-tests.log; produção/testes existentes intactos. Não basta para cobrir If-Range.
3. audit_stage3.mts: **24 registros de auditoria**, payloads preservados/opcionais/null,404/409/422/503,HTML,timeout,config ausente,método/caminho e comparação real If-Range. **1 conflito material reproduzido**, conscientemente não corrigido.
4. openapi-typescript7.13.0: tipos gerados somente em generated/backend.d.ts.
5. Comparação estrutural TypeScript: **3diagnósticos esperados** após resolver @types/node; não é falha do build da aplicação. Sem substituição de tipos.
6. Verificação final de hashes das fontes/evidências originais e git diff --check; resultado em preservation-check.json. Manifesto novo em manifest-sha256.json.

O script HTTP antigo da Etapa3 foi inspecionado, mas não reexecutado porque gravaria por cima dos relatórios anteriores. Seus resultados24HTTP anteriores foram preservados. Build não foi repetido: nenhuma alteração em produção foi autorizada e o teste diferencial já fornece evidência de incompatibilidade apesar do build anterior aprovado.

## Entregáveis e decisão

- CONTRATO_CONGELADO.md
- MATRIZ_COMPATIBILIDADE_ETAPA3.md (inclui as cinco matrizes e achados por arquivo/linha)
- DIFERENCAS_TIPOS.md
- generated/backend.d.ts e comparação isolada
- backend-cases.json,source-comparison.json,stage3-contract-checks.json,logs e manifesto

**CORRECAO_DA_ETAPA_3_REQUER_AUTORIZACAO**. Etapa2 retrospectiva concluída como diagnóstico, sem liberar continuidade automática. A implementação existente fica preservada até decisão explícita sobre C1. Login real e proteção externa continuam pendências previamente declaradas, sem tratar sua ausência como regressão nova.

## Fechamento da correção C1 — autorizado e verificado

Em29/11/2026 o usuário autorizou expressamente a opção A, limitada aos três módulos existentes e testes/documentação relacionados. Não foi necessário ampliar o escopo. Nenhuma mudança no backend ou no contrato congelado.

- If-Range validado como ETag forte ASCII limitado ou data IMF-fixdate canônica; formatos não suportados geram400 antes de consultar upstream. Revalidação também no cliente interno; recurso diferente de clip não pode transportar esse header.
- Encaminhamento restrito somente de Range/If-Range, com destino fixo e GET. Nenhum repasse genérico de headers. Autorização de run/câmera/evento continua anterior ao binário.
- Resposta206 preservada com correspondência do validador e intervalo. Resposta200 completa preservada para fallback condicional. 404/Retry-After e416 normalizado continuam funcionando. Timeout15s,256MiB,JSON4s/2MiB,cache,redirect e streaming não foram relaxados.
- Prova real: ETag correspondente206/100bytes; data correspondente206/100bytes; ETag divergente200/3.613.282bytes; data divergente200/3.613.282bytes. Bytes comparados com a API real, sem alterar a run.
- Antes:4regressões falhavam. Depois:34/34testes frontend,33/33backend,33verificações HTTP,build,typecheck e diffcheck aprovados. 26arquivos estáticos escaneados novamente,zero marcadores privados encontrados. Credenciais de teste somente efêmeras em memória.
- Demais propostas T1/T2/D1/E1 continuam opcionais/não aplicadas, conforme o diagnóstico: não corrigir outros tipos,validadores ou fontes sem tarefa própria. Elas não são o conflito material C1 corrigido.
- Evidências históricas não foram sobrescritas; os logs atuais estão em correcao-if-range/. Etapa4 não iniciada. Nenhum push,deploy,túnel ou alteração de credenciais.

**Decisão final: ETAPA_3_VALIDADA para o escopo local testado.**
