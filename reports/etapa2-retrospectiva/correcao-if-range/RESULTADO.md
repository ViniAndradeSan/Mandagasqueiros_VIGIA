# Correção autorizada C1 — If-Range

Status: **PASS**. Decisão: **ETAPA_3_VALIDADA**, para compatibilidade do contrato e integração local, mantendo as pendências de login real e proteção externa já declaradas. Referência Git communication @ b89d3a6b83a3b992ea499a6f34692dc943515baa, com alterações locais anteriores preservadas. Data: 29/11/2026.

## Escopo e implementação

O usuário autorizou a opção A com limite de arquivos. Produção alterada somente em frontend/lib/handlers.ts,upstream.ts,clip.ts. Testes alterados em frontend/tests/security.test.ts e http-integration.ts. Documentação relacionada atualizada, incluindo o relatório retrospectivo; nenhum backend,motor,calibração,schema ou módulo de autenticação foi alterado.

Validação restrita de If-Range: um ETag forte ASCII entre aspas com até 128 caracteres opacos, ou data canônica IMF-fixdate GMT com calendário/dia da semana coerentes. Tags fracas W/, listas, controles, valores sem aspas, vazios, excessivos e datas inválidas ou formatos não suportados retornam 400 invalid_if_range. Sem Range, a condição válida é ignorada. Validação acontece depois da autorização local e antes de qualquer chamada upstream; o cliente interno revalida e rejeita condição em recurso não clip.

Somente o novo header If-Range validado é adicionado à allowlist fixa do GET de clipe; não há cópia de headers do navegador. Resposta206 requer intervalo coerente e validador de resposta correspondente. Se a origem retorna200 completo para Range condicional, preserva o200, sem Content-Range e com streaming/tamanho validados. Range incondicional ignorado pela origem continua502, conforme política anterior. ETag forte e Last-Modified válidos são devolvidos por allowlist para permitir futuras requisições condicionais. Nada de cookies/Location/headers arbitrários.

Autenticação e autorização run/câmera/evento,GET,destino fixo,redirect:error,no-store,timeout JSON4s/clipe15s,limite JSON2MiB/clipe256MiB,backpressure,cancelamento e checagem de comprimento foram preservados. Corpo completo condicional não pode ultrapassar os limites ou contornar validação video/mp4. A correspondência é decidida pela origem; o proxy verifica a coerência da resposta, não consulta destinos externos.

Referência de semântica: [RFC9110 seção13.1.5](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.5). A gramática aceita é deliberadamente mais restrita que todo o HTTP legado, documentada no README.

## Regressão comprovada e verificações

Antes da mudança: 30 testes, 26 passaram e 4 falharam precisamente nos casos correspondência ETag/data, divergência e valor inválido (regression-before.log). Após implementação e regressões adicionais: **34/34 testes frontend**, incluindo todos os 24 anteriores. Sem alterações nos testes antigos para encobrir falhas.

| Verificação | Resultado | Evidência |
|---|---|---|
| If-Range ausente | Range206 preservado,semheadercondicional | tests-final.log e integração simples |
| ETag correspondente | 206, 100 bytes iguais à origem | http/http-integration.json |
| Data correspondente | 206, 100 bytes iguais à origem | http/http-integration.json |
| ETag divergente | 200, 3.613.282 bytes iguais à origem | http/http-integration.json |
| Data divergente | 200, 3.613.282 bytes iguais à origem | http/http-integration.json |
| Valor inválido/fraco/lista/data inválida | 400 antes do upstream | Testes unitários com zero chamadas e HTTP real |
| Sem Range | If-Range válido ignorado,200 completo | Teste unitário |
| 404 de clipe | Mantido retryable/Retry-After2/no-store | Teste unitário condicional e original |
| 416 | Mantida normalização bytes */N | Unitários e HTTP real condicional |
| Validador206 incoerente/corpo excessivo/HTML | 502 controlado,sem bypass | Testes novos |
| Authz/cookie,allowlist,timeout,HTML,truncamento e paginação | Todos os testes antigos aprovados | tests-final.log |
| Backend completo | 33/33 aprovados, 1 aviso AnyIO preexistente | backend-tests.log |
| Build produção | PASS | build.log |
| Typecheck | PASS | typecheck.log |
| Integração Next compilado → FastAPI real | 33 verificações aprovadas | http-integration.log/json |
| Bundle estático | 26 arquivos, zero marcadores privados encontrados | http/http-integration.json |
| Git diff/escopo/hashes | Sem erros; somente arquivos autorizados | scope-check.json e manifest-sha256.json |

Harness HTTP usou porta3120 e pasta de relatório nova, sem sobrescrever logs da Etapa1/3. Iniciou/encerrou seu próprio Next compilado; fez somente GET na API existente. Credenciais Basic/HMAC foram efêmeras, em memória; nenhum segredo do usuário foi usado ou gravado. Run de vídeo sintético preservada e8e60c39-175a-4f2d-9c8f-b9cb69f93ebe; sem inferência nova nem câmera ao vivo.

## Limites e conclusão

C1 resolvido,sem necessidade de arquivo de produção fora dos três autorizados. T1/T2 e demais sugestões não quebradoras da auditoria permanecem propostas, sem aplicação oportunista. ETAPA_3_VALIDADA é a decisão de compatibilidade local após esta correção; não equivale a login real,deploy,túnel,identidade física ou qualidade do detector aprovados.

Etapa4 não iniciada. Nenhum push,merge,deploy,alteração de credenciais ou mudança do backend.
