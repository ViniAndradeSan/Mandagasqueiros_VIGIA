# Etapa 4 — operação da autenticação de demonstração

Atualização de 30/11/2026: Redis REST real Upstash-compatible validado com os scripts Lua originais, TTL, rate limiting, revogação de logout/vínculo e clientes Node separados e reiniciados. Veja `reports/etapa4-redis-real/RESULTADO.md`. Os testes com fixtures abaixo continuam distintos dessa prova real. Não foi simulada falha completa/reinício do provedor nem inspecionada sua configuração de noeviction. As pendências de associação física supervisionada e navegador HTTPS permanecem.

## Modelo e configuração

Contas fictícias: `supervisor-demo` e dois usernames de trabalhadores informados explicitamente. Não existem tracks padrão; 3 e 7 permanecem apenas nos fixtures dos testes de autorização. Cada senha é gerada aleatoriamente no provisionamento; não existe senha pública padrão. Hash `scrypt-v1`, N=32768, r=8, p=1, chave de 32 bytes e salt aleatório de 16 bytes, com scrypt assíncrono e comparação de tempo constante do Node. Senhas e hashes reais não são versionados. Referência: [Node crypto.scrypt](https://nodejs.org/api/crypto.html#cryptoscryptpassword-salt-keylen-options-callback).

Em `frontend`, execute para uma run de demonstração controlada cujo cadastro e tracks foram conferidos pelo responsável:

```powershell
npm run demo:accounts -- UUID_DA_RUN CAMERA_DA_RUN CREATED_AT_ISO_UTC_DA_RUN WORKER_A TRACK_OBSERVADO_A WORKER_B TRACK_OBSERVADO_B --dry-run
# Remova --dry-run somente após confirmação humana da imagem/run atual e revalidação da run ativa.
```

O comando preserva `.env.local` existente e atualiza somente VIGIA_ASSIGNMENTS_JSON e VIGIA_DEMO_USERS_JSON; VIGIA_SESSION_SECRET só é gerado se ausente. Outras variáveis, Redis, backend, comentários e valores multilinha são preservados. Usernames devem ser distintos entre si e de supervisor-demo; tracks são inteiros não negativos distintos, obrigatoriamente explícitos. Chamadas antigas com apenas run/câmera/created_at são recusadas sem escrita, evitando defaults silenciosos. O modo --dry-run valida e mostra somente nomes de contas/variáveis, sem gravar nada.

`.demo-credentials.json` recebe senhas aleatórias sem impressão. Se já existir, a execução recusa sobrescrita; a opção explícita --rotate-credentials renova as três credenciais e bindings e invalida sessões pela revisão dos hashes. Mantenha backup privado fora do repositório antes de uma operação real e não edite os arquivos em paralelo. O provisionador usa lock local, arquivos temporários ignorados e substituição de arquivos completos, conferindo mudanças concorrentes antes da escrita. Falhas tratáveis restauram credenciais se o commit do ambiente falhar; uma falha completa do processo/sistema entre os dois arquivos exige conferir/restaurar o backup. Não é uma transação de banco.

Senhas ficam somente no arquivo privado para entrega local aos participantes fictícios; restrinja acesso e remova-o depois da entrega. Em Windows, confirme as ACLs do diretório: mode POSIX não substitui permissões do Windows. Testes usam diretórios temporários e Next dotenv real para verificar salts, `$`, tracks arbitrários, preservação e dry-run. O provisionador real só deve ser executado após CONFIRMO_ASSOCIACAO para a imagem/run/câmera específicas e nova verificação de estado receiving, created_at e IDs. Confirmação de run encerrada não autoriza nova run.

Complete no ambiente privado, nunca no navegador ou chat:

| Variável | Finalidade |
|---|---|
| VIGIA_DEMO_USERS_JSON | Mapa username → objeto password_hash; habilita a demo quando presente; vazio causa 503 |
| VIGIA_ASSIGNMENTS_JSON | Contas/papéis/grants estáticos; trabalhador exige binding_id UUID e run_created_at |
| VIGIA_SESSION_SECRET | Chave aleatória independente, mínimo 32 bytes |
| VIGIA_APP_ORIGIN | Origem exata HTTPS, sem path; validada contra Origin nos POSTs |
| VIGIA_AUTH_REDIS_URL | Endpoint raiz HTTPS REST Redis compatível com Upstash, privado e fixo |
| VIGIA_AUTH_REDIS_TOKEN | Token do Redis, somente servidor |
| VIGIA_BACKEND_URL / VIGIA_TUNNEL_USER / VIGIA_TUNNEL_PASSWORD | Acesso fixo ao backend protegido da Etapa 3 |
| VIGIA_ALLOW_LOCAL_HTTP | 1 permite somente loopback para execução local/testes; cookie continua Secure |

Para desabilitar a demo e usar o adaptador de provedor confiável anterior, REMOVA `VIGIA_DEMO_USERS_JSON`; não deixe uma configuração vazia esperando habilitação permissiva. Sem login configurado, não há emissão pública de sessão. A aplicação não cria banco, conta externa, túnel ou deploy automaticamente.

## Login, sessão e logout

Página inicial com campos username/senha e botões entrar, verificar e sair. O formulário usa POST inclusive sem JavaScript, evitando senha na URL; a API exige JSON e a interface usa fetch same-origin. Não usa LocalStorage. POST /api/auth/login aceita somente username e password, corpo máximo 1024 bytes e leitura máxima de 5 segundos. Origem é fixa por configuração; Host, X-Forwarded-* e redirecionamentos do cliente não definem confiança. Origin ausente/divergente e Sec-Fetch-Site cross-site são negados. Query e campos adicionais são negados. Usuário inexistente e senha errada têm o mesmo status/corpo e realizam scrypt com fator fixo.

Limitação atômica no Redis por username (5 tentativas/15 minutos) e global (120/15 minutos). Todas as tentativas válidas de login contam, inclusive as bem-sucedidas; usernames são exatos, minúsculos e limitados a 64 caracteres. Sem confiar em IP fornecido pelo cliente. Isso implica possibilidade de indisponibilidade compartilhada por esgotamento da cota; é uma política de demo, não mitigação completa de DoS. Ao exceder: 429 e Retry-After: 900. Reinício de instância não zera a janela no armazenamento real. Scripts Lua curtos usam EVAL; referências: [REST Redis](https://upstash.com/docs/redis/features/restapi).

Cookie `__Host-vigia-session`: HMAC-SHA256, nonce aleatório, emissor fixo, subject, revisão opaca de configuração e duração máxima de uma hora. HttpOnly, Secure (inclusive teste local), SameSite=Strict, Path=/, sem Domain. Não há refresh nem renovação automática. Expirou: 401 e novo login. Mudanças de conta/grants/hashes invalidam cookies anteriores. POST /api/auth/logout persiste a revogação do token por uma hora antes de apagar o cookie: cópias também deixam de funcionar. Se Redis falhar, retorna 503 e a interface não anuncia logout concluído. Rotas /api/vigia e /api/auth/session consultam revogação em cada leitura da demo. Todas as respostas de autenticação são private/no-store. Não se usa memória global da Vercel como banco.

Redis: timeout de 3 segundos incluindo corpo, limite de resposta 4096 bytes, sem redirects; comandos fixos e chaves derivadas por HMAC, sem username/token em claro nas chaves. Use banco dedicado, persistência e política **noeviction**; perda/limpeza de dados de revogação exige invalidar sessões, trocar a chave e renovar todos os binding_id antes da reabertura. A rotação da chave muda os namespaces: precisa dessa mesma renovação supervisionada. Não excluir uma revogação para reabilitar automaticamente uma pessoa. Limpeza de vínculos retirados é tarefa administrativa após encerramento e invalidação de sessões.

## Associação e revalidação

Escolha: associação estática administrada no servidor. O supervisor com acesso à interface NÃO ganha endpoint para alterar grants. Um responsável de operação verifica conta fictícia, run, câmera e track, configura um binding_id novo e o created_at real da run e aplica a configuração privada de forma coordenada. O cliente nunca escolhe run/track/câmera/papel no login. Dois trabalhadores não podem receber o mesmo track na mesma run/câmera.

Em cada acesso de trabalhador a status, telemetria e alertas da demo, o servidor confere run/câmera, created_at, estado receiving, telemetria atual e presença do track. Run encerrada, created_at alterado, regressão de frame ou track ausente observado revogam o vínculo no Redis. A revogação persiste mesmo se o ID voltar e mesmo após novo login. Estado waiting/stale ou dados indisponíveis bloqueiam a leitura pessoal sem afirmar segurança. A listagem de runs contém apenas metadados autorizados; verificar sessão confirma o papel, não a identidade física ou validade atual do tracking. Supervisores mantêm acesso histórico ao escopo concedido.

Nova run exige outro grant/novo binding_id, câmera e created_at conferidos e novo login. Track perdido/ID alterado exige revisão presencial e binding_id novo; não reassociar por proximidade nem aceitar IDs do cliente. Na retomada, todos os servidores devem usar a mesma configuração. Requisições concorrentes podem observar frames fora de ordem e revogar conservadoramente o vínculo: o responsável deve revisar, não desabilitar a verificação.

**Limite do contrato atual:** o backend fornece snapshots de IDs, sem identidade física ou geração de track. Uma perda e reutilização do mesmo ID ocorrida inteiramente entre consultas pode ser invisível. O frontend não consegue provar continuidade nesse intervalo. Esta entrega só valida associação estática para demo controlada, com supervisor acompanhando a execução; não comprova isolamento de pessoas físicas com reciclagem não observada. Para operação mais ampla, é preciso um contrato de geração/invalidade de vínculo ou um protocolo de pareamento com sinal confiável de perda. Nenhum backend/motor foi alterado para inventar essa garantia.

## Matriz de acesso

| Papel/estado | Dados e ações permitidos |
|---|---|
| Sem sessão / expirada / adulterada / revogada | Login; dados da API negados com 401 |
| Worker track 3 ou 7 | Runs autorizadas, status mínimo, avaliação pessoal atual, alertas filtrados por person_ids e projeção mínima |
| Worker com vínculo revogado | Metadados da run e papel; dados pessoais negados com 403 até revisão |
| Worker com fonte não avaliável | Dados pessoais negados com 503; sem confirmação de segurança |
| Supervisor | Runs/status/telemetria/alertas/métricas/clipes somente nas runs/câmeras concedidas |
| Qualquer conta | Sem POST de telemetria, criação de run ou administração de associações pelo navegador |

Alertas worker preservam somente seu ID, frame/tempo, nível, avaliação e approximate; sem IDs, geometria, escala, sinais ou caminhos de terceiros. Cursores offset/hasMore continuam avançando pela página bruta conforme Etapa 3; revelam progresso agregado, sem contador global de alertas. Não se alega eliminação de todo canal lateral de volume. Clipes são exclusivos do supervisor porque podem mostrar terceiros. A política If-Range, 206/200/404/416, tamanho, timeout e allowlist foi preservada e revalidada.

## Verificação e pendências

```powershell
npm test
npm run build
npm run typecheck
node --import tsx tests/auth-http-integration.ts
# Integração Etapa 3 com FastAPI local real, após build:
$env:VIGIA_TEST_REPORT_DIR='../reports/etapa4-local/http-backend'
$env:VIGIA_TEST_PORT='3120'
node --conditions=react-server --import tsx tests/http-integration.ts
```

O teste HTTP de auth inicia e encerra seu próprio Next na porta 3140 e fixtures locais do backend e Redis, com dados de simulação e senhas aleatórias. NÃO é prova de Redis real, Lua executado no Redis, câmera ou deploy externo. O outro teste consulta a FastAPI real da Etapa 1 somente com GET e usa o adaptador confiável anterior, não o login da demo. Veja resultados, limitações, matriz de aceite e handoff em `reports/etapa4-local/RESULTADO.md`.

Pendências após o fechamento Redis: conferir administrativamente noeviction e políticas de durabilidade do provedor, provisionar a run e associação de demo sob supervisão, validar navegador sob HTTPS real e manter explícita a limitação da geração de track. Estado remoto compartilhado entre processos e reinício de clientes já foi comprovado; isso não equivale a testar reinício ou perda completa do provedor. Não foi iniciado o trabalho da Etapa 5.
