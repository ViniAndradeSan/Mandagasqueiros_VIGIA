# Etapa 4 — Autenticação e autorização

- Status: **PARTIAL** — implementação local e testes aprovados; ainda não há prova com Redis persistente real, associação física supervisionada e navegador em HTTPS externo.
- Referência: branch `communication`, commit `b89d3a6b83a3b992ea499a6f34692dc943515baa`, com alterações locais das etapas anteriores preservadas. Data: 29/11/2026.
- Entrada: Etapa 3 validada para contrato/integração local, inclusive correção If-Range. Prompt executado: `PromptEtapa4.md`. Regras operacionais consultadas: `agenteHackIA.md`.
- Não foi feito push, merge, deploy, alteração de credenciais reais, backend ou motor. Etapa 5 não iniciada.

## Modelo de conta, sessão e associação

Três contas fictícias provisionáveis: supervisor-demo, worker-3, worker-7. Não há senhas padrão versionadas. O comando local `npm run demo:accounts -- RUN_UUID CAMERA CREATED_AT_ISO_UTC` gera senhas aleatórias, hashes scrypt com salt de 16 bytes e grants estáticos. Escreve somente arquivos privados ignorados e recusa sobrescrita. Nos testes, credenciais efêmeras são criadas em memória ou diretório temporário removido ao terminar; nenhum segredo de operação foi utilizado.

Cookie HMAC-SHA256 `__Host-vigia-session` com subject, iat, exp, nonce e revisão opaca de conta/configuração. HttpOnly, Secure, SameSite=Strict, Path=/, sem Domain, máximo uma hora. Papel e grants são relidos no servidor, sem aceitar esses campos do navegador. Redis REST externo persistente guarda contador de tentativas, revogações de logout e de associação; não há fallback para memória global da Vercel. Quando indisponível ou não configurado, a demo falha fechada com 503.

## Fluxo de login/logout/expiração

POST /api/auth/login: JSON restrito username/password, até 1024 bytes e cinco segundos de leitura, origem fixa por configuração e bloqueio de requisições cross-site. Scrypt assíncrono com N=32768/r=8/p=1, comparação constante e custo igual para usuário desconhecido. Erros sem enumeração de contas. Limitação atômica por username (5/15 min) e global (120/15 min), contando também sucessos. Excesso: 429/Retry-After:900.

POST /api/auth/logout: mesma proteção de origem; revoga token por uma hora no armazenamento antes de expirar cookie. GET /api/auth/session: somente estado autenticado/papel. Rotas de dados verificam revogação em cada chamada de demonstração. Expiração, adulteração, duplicação de cookie e revisão de configuração invalidam a sessão; novo login tem nonce distinto. Sem refresh automático. UI usa formulário POST, senha sem URL e sem LocalStorage.

## Matriz papel → dados/ações permitidos

| Papel/estado | Resultado |
|---|---|
| Sem sessão, expirada, adulterada ou revogada | 401 nos dados |
| Worker track 3 | Alertas contendo person_ids=3, projeção somente própria; telemetria pessoal e status mínimo com vínculo atual |
| Worker track 7 | Mesmo escopo mínimo, exclusivamente person_ids=7 |
| Worker com perda/reinício observado | Vínculo revogado, 403 até revisão do responsável; novo login não limpa a revogação |
| Worker waiting/stale/indisponível | 503, sem dados pessoais atuais e sem inferência de segurança |
| Supervisor | Dados/grupo/métricas/clipes somente nas runs/câmeras dos grants |
| Qualquer conta | Sem escrita de telemetria, criação de run, cadastro público ou edição de grants pelo navegador |

Metadados de runs autorizadas e confirmação do papel continuam disponíveis mesmo com vínculo de trabalhador revogado: não confirmam a identidade física. Cursores de alertas mantêm a semântica de paginação bruta da Etapa 3; não são contagem pessoal e podem revelar progresso agregado.

## Política de pareamento e revalidação

Escolha: **associação estática documentada**. Conta → run/câmera/track/binding_id/created_at é configurada exclusivamente no ambiente privado, após conferência pelo responsável. Dois trabalhadores não podem receber o mesmo track no mesmo escopo. A cada acesso pessoal, o servidor consulta run/status/telemetria e verifica run/câmera, created_at, estado atual, presença do ID e progressão de frame. Ausência de track, regressão de frame, criação divergente ou run encerrada revogam o vínculo de forma persistente. Troca de grant/hash invalida sessões existentes.

Nova run ou track exige revisão supervisionada, binding_id novo e novo login. Redis deve usar persistência e noeviction; perda de seus dados ou rotação da chave exige invalidar sessões e renovar todos os vínculos antes de reabrir. Frames concorrentes fora de ordem podem gerar revogação conservadora.

**Limitação material:** o contrato atual não fornece identidade física nem geração de track. Perda/reciclagem de ID inteiramente entre consultas não é observável pelo frontend. Logo, não foi comprovada prevenção de associação cruzada física nesse cenário. A demonstração deve usar associação estática controlada com supervisão; operação mais ampla depende de sinal confiável de geração/perda ou protocolo de pareamento. Não foi alterado o backend para inventar essa garantia.

## Casos de isolamento executados e resultados

| Verificação | Resultado / evidência |
|---|---|
| Baseline anterior | 34/34 frontend aprovados, baseline-tests.log |
| Suíte frontend completa | 53/53 aprovados, tests.log; 34 regressões anteriores + 19 testes de auth/provisionamento |
| Worker 3 / worker 7 / supervisor | PASS: filtro, projeção, grupo permitido e clipes/métricas negados ao worker |
| Sessão ausente/expirada/adulterada/duplicada | PASS: 401 antes do backend |
| Manipulação run/track/câmera/papel/query | PASS: 400/403, sem ampliação de privilégio |
| Logout e reutilização de token | PASS: cópia negada, novo login distinto funciona |
| Perda/retorno de ID, regressão e reinício | PASS: revogação mantida no modelo Redis de teste |
| Waiting/stale/finished e armazenamento indisponível | PASS: bloqueio sem liberação de dados pessoais |
| Hashes, salts e provisionamento | PASS: senhas aleatórias, salt diferente, verificação, preservação de `$` pelo dotenv real e recusa de sobrescrita |
| Next compilado + fixtures explícitos de API/Redis | 35 verificações HTTP aprovadas, http-auth/http-integration.json |
| Next compilado → FastAPI local real | 33 verificações aprovadas, http-backend/http-integration.json; If-Range 206/200 e 404/416 preservados |
| Backend existente | 33/33 aprovados; 1 aviso AnyIO preexistente, backend-tests.log |
| Bundle/HTML | 29 arquivos estáticos, zero marcadores privados encontrados em ambos os harnesses |
| Build, typecheck e diff | Ver logs e integrity-check.json; nenhum erro final |

Os testes de auth usam **SIMULAÇÃO explícita de backend e Redis REST**, embora o processo Next seja real, compilado em produção, com HTTP real. O modelo Redis em testes representa a semântica esperada, mas não executa Lua nem prova persistência/múltiplas instâncias de Redis. O teste com FastAPI usa os dados reais do vídeo sintético da Etapa 1, em run encerrada, somente GET, através do adaptador confiável anterior. Não simula telemetria atual de pessoas reais e não valida o login da demo contra uma run ativa real.

Comandos executados: `npm test`, `npm run build`, `npm run typecheck`, `node --import tsx tests/auth-http-integration.ts`, harness HTTP anterior com porta 3120/pasta nova, `.venv-api/Scripts/python.exe -m pytest -q`, `git diff --check`. A primeira tentativa de baseline dentro do sandbox não criou subprocesso; o baseline fora dessa restrição passou. Duas tentativas intermediárias de build detectaram erros de anotação em testes, corrigidos; build final é o registrado. Não houve mudança de contrato para acomodar teste.

A checagem complementar de todos os arquivos frontend ainda não versionados encontrou whitespace preexistente em frontend/tsconfig.json:41. O hash é idêntico ao baseline e o arquivo foi preservado; não é regressão desta etapa. Os arquivos novos/modificados da Etapa 4 não apresentam erros de whitespace. O git diff --check do repositório passou. integrity-check.json separa esse achado histórico das mudanças atuais e comprova backend/motor/evidências anteriores intactos.

## Política de clipes

Supervisor exclusivamente, mantendo conferência de run/câmera/evento. Clipes podem mostrar terceiros; nenhuma permissão de worker foi criada. Destino fixo, Basic server-side, allowlist de headers, redirects bloqueados, timeout, tamanho e validações de mídia permanecem. Correção If-Range da Etapa 3 revalidada contra FastAPI real: correspondente 206, divergente 200 integral, inválido 400, 404/416 preservados.

## Pendências

1. Provisionar Redis REST real em ambiente privado, validar os scripts Lua, noeviction, TTL e persistência de logout/limites/vínculos entre instâncias e reinícios. Não há Redis local utilizável nem credenciais de serviço configuradas fornecidas nesta tarefa; nenhum serviço externo foi criado.
2. Provisionar contas e grants de uma run de demo ativa conferida, sob supervisão; os testes usam contas efêmeras e fixtures rotulados. Não basta reaproveitar a run encerrada da Etapa 1 para testar avaliação pessoal atual.
3. Validar login/cookie/logout e formulário em navegador com HTTPS no ambiente de demonstração; HTTP de loopback com envio manual de Cookie pelo harness não prova o comportamento de cookie em navegador externo.
4. Resolver ou manter formalmente restrita à demo controlada a limitação de geração/reciclagem não observada de track. Não declarar identificação física robusta ou segurança confirmada.

## Inputs para PromptEtapa5

- Interfaces reais: POST /api/auth/login, POST /api/auth/logout, GET /api/auth/session e seis GETs /api/vigia já existentes.
- Modelo privado, provisionador, matriz e roteiro operacional em frontend/ETAPA4.md; nenhuma senha deve entrar em dashboard, código, relatório ou variável pública.
- Alertas de worker com person_ids próprios e projeção mínima; dados pessoais podem retornar 401/403/503, que exigem estados explícitos e nunca indicação de segurança.
- Supervisor tem histórico e clipes com política If-Range preservada; não reutilizar permissão de supervisor para views de worker.
- Referência permanece o commit acima com alterações locais ainda não commitadas; manifest-sha256.json identifica os arquivos desta entrega. Etapa 4 **PARTIAL**, sem liberação externa/industrial. Etapa 5 não executada.
