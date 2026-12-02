# Fechamento da pendência Redis — Etapa 4

**Status: PASS — REDIS_REAL_VALIDADO.** Escopo exclusivo: armazenamento Redis da Etapa 4. A Etapa 4 completa mantém as pendências de associação física supervisionada e navegador sob HTTPS; a Etapa 5 não foi iniciada.

Data: 30/11/2026, America/Sao_Paulo. Referência: branch communication, commit b89d3a6b83a3b992ea499a6f34692dc943515baa, com alterações locais anteriores preservadas. Orientações consultadas: agenteHackIA.md e o prompt de fechamento Redis fornecido pelo usuário.

## Resultado

| Critério | Resultado |
|---|---|
| Provedor | Upstash-compatible; região não obtida, endpoint não divulgado |
| REST real/autenticação/formato | PASS |
| EVAL/Lua de produção | PASS: scripts reais de limitLogin e checkBinding, sem reescrita |
| TTL | PASS: janela de até 900 segundos, expiração básica e revogação com TTL de uma hora |
| Rate limit | PASS: individual 5/15 min, global 120/15 min e 12 chamadas concorrentes com 5 permissões/7 bloqueios |
| Logout/revogação | PASS: 401 invalid_session para a mesma referência sintética após revogação; TTL restante de 3598 segundos |
| Vínculo sticky/regressão | PASS: invalidação e regressão de frame persistem e continuam negadas em outro cliente |
| Estado compartilhado | PASS: clientes Node separados observam os mesmos contadores/revogações; novos processos mantêm a leitura |
| Fail-closed | PASS: ausência de credencial, timeout, resposta excessiva, redirects e erros REST/HTTP controlados |
| Aplicação | PASS: 53 testes frontend; typecheck e build aprovados; regressão backend em log próprio |
| Segredos | PASS: arquivos privados ignorados/não rastreados; varreduras por marcadores sem valores, incluindo .next e logs |
| Limpeza | PASS: namespace temporário exclusivo, 132 chaves registradas verificadas ausentes ao terminar |

Comandos remotos usados: SET, GET, EXPIRE, TTL, DEL e EVAL. Scripts reais também usam INCR e seus próprios GET/SET/EXPIRE, sempre com chaves recebidas no namespace temporário. Não foram usados comandos de limpeza global, enumeração de banco ou administração. Não foi alterado o painel do provedor.

## Alterações

- Novo teste opt-in: frontend/tests/redis-real-integration.ts, separado de testes simulados e da aplicação de produção.
- Documentação atualizada: frontend/README.md e frontend/ETAPA4.md, somente para registrar o fechamento Redis e manter explícitas as pendências restantes.
- Novos relatórios, logs sanitizados, auditoria de preservação e manifesto nesta pasta. Relatórios anteriores não foram sobrescritos.
- A configuração privada foi lida localmente. A preparação permite gerar VIGIA_SESSION_SECRET criptograficamente aleatório somente se ausente, acrescentando a variável sem sobrescrever as demais. O segredo está disponível e validado com mínimo de 32 bytes; nenhum valor foi incluído na entrega.
- Nenhuma mudança em auth-store.ts, login, handlers, políticas de autorização/fail-closed, backend ou motor. Nenhum fallback em memória. Sem git add, commit, push, deploy ou provisionamento de usuários/grants/backend/túnel/Vercel.

## Verificação

O teste real mantém os scripts e funções de produção e prefixa exclusivamente os nomes das chaves na fronteira de transporte do harness. A URL e a autenticação reais são lidas do arquivo privado, sem aparecer nos relatórios ou argumentos de processos. O namespace exclusivo por execução evita afetar contadores, tokens ou vínculos de operação. A limpeza faz GET/DEL somente nas chaves do registro próprio e confirma ausência por GET.

Os subprocessos A/B e clientes reiniciados se conectam ao mesmo armazenamento remoto. Um processo cria a revogação; outro a verifica com checkRevoked; um terceiro reiniciado a verifica novamente. Para contadores, A cria 1, B lê/incrementa para 2 e um novo cliente observa 2 e TTL. Não há login de operação contra run fictícia nem criação de sessão real: a referência de token usada no armazenamento é sintética e o teste chama apenas a checagem de revogação. Os 53 testes npm incluem fixtures locais preexistentes de login, exigidos como regressão, distintos do Redis remoto real.

Timeout de headers e corpo (três segundos), limite de 4096 bytes e bloqueio de redirects foram exercitados com o cliente real em servidor local descartável. Não houve requisição ao destino do redirect. Credencial ausente foi testada em processo isolado, removendo somente a variável de seu próprio ambiente; zero chamadas de rede. Os erros viraram **503 auth_store_unavailable**, sem mensagens externas ou segredos. A credencial real em arquivo não foi adulterada para esses casos adversos.

Evidências:

- redis-results.json e redis-integration.log: dez grupos de verificações reais/controle de transporte, todos PASS, e limpeza.
- TESTES_REDIS.md: roteiro, separação real/simulado, testes por comando e resultados.
- tests.log: 53/53 testes locais.
- typecheck.log e build.log: compilação/tipos aprovados.
- backend-tests.log: regressão do backend existente, sem mudança de código.
- preflight.log, secret-scan.json e secret-scan-final.json: busca por marcadores privados, sem registrar seus valores.
- audit.json, before.json e integrity-check.json: branch/commit, ignore e preservação.
- manifest-sha256.json: artefatos não secretos desta entrega, sem arquivos privados.

## Pendências e limitações

Esta validação comprova o serviço Redis REST real e estado remoto compartilhado entre processos e reinícios de clientes. Não simula falha completa, reinício ou recuperação do provedor, perda de dados, restauração de backup, política noeviction ou disponibilidade de longo prazo. Essas propriedades não foram inferidas de TTL nem de duas leituras. As janelas longas foram verificadas por TTL, sem esperar 15 minutos/uma hora completos.

A aplicação ainda exige associação estática supervisionada em run ativa e validação de navegador em HTTPS externo. A limitação do contrato de geração/reciclagem de track permanece; nenhuma identificação física adicional foi implementada. O status PARTIAL dos relatórios anteriores é histórico e não foi reescrito: esta entrega fecha somente a pendência Redis, sem declarar toda a Etapa 4 concluída.

## Handoff

**REDIS_REAL_VALIDADO**, sem ajuste de produção ou ação necessária no painel para os comandos exercitados. Código de produção e dados de operação preservados. O teste opt-in pode ser repetido localmente com credenciais privadas já configuradas, sempre criando e limpando seu próprio namespace. Próximas pendências são as já documentadas da Etapa 4; Etapa 5 não iniciada.
