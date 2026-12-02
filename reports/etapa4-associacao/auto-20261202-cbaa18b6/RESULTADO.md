# Teste sintético automático — 02/12/2026

Status: **TESTE_SINTETICO_AUTOMATIZADO_PASS**. O usuário dispensou confirmação por run neste teste sintético. Nenhuma confirmação humana foi inventada e nenhuma associação operacional de pessoa real foi criada.

- Run: `fc318475-af55-4917-baec-7cc3d3a8ef6c`; câmera: `etapa4-auto-4d5ddfc0a1`.
- Início: 02/12/2026 15:36:25, America/Sao_Paulo; fim natural: 15:39:31.
- Nova entrada gravada: 120 segundos, 1800 frames, 15 FPS, 1920×1080. Não é câmera ao vivo.
- Inferência real: YOLO `yolo26n.pt`, CUDA, RTX 5050. Motor, tracking, risco, backend e calibração originais preservados.
- Regra automática por cor: azul / worker-a → track 1; vermelho / worker-b → track 2. Captura no frame 38, após 17 amostras entre frames 8 e 38. Nenhum ID histórico ou do probe foi usado nos grants.

## Verificação executável

**37 verificações HTTP aprovadas**, todas com fonte `receiving`, atual, IDs presentes e sem invalidação no intervalo do teste. Next compilado e FastAPI reais; três contas efêmeras, com senhas e grants somente no ambiente do processo Next. Cookies permaneceram Secure, HttpOnly, SameSite=Strict, com validade de uma hora.

Comprovados: login, papel da sessão, lista de runs restrita, telemetria pessoal mínima, negação de métricas/clipes a trabalhadores, outra run e manipulação de track/câmera/papel. Durante o teste havia um alerta real do motor para o track 1: supervisor recebeu um, worker-a recebeu um e worker-b recebeu zero. Não foram injetados alertas de fixture. Isso comprova a filtragem desse evento, não a qualidade física da avaliação de risco.

Redis externo real recebeu GET, SET e os scripts Lua exatos da aplicação por ponte REST local restrita, com prefixo exclusivo. Foram conferidos bindings, contadores de login e TTLs; logout dos três usuários invalidou cópias dos cookies. A revogação persistiu após reiniciar o Next. Nove chaves foram removidas individualmente, com ausência verificada. Nenhum FLUSH ou KEYS. `.env.local` permaneceu byte a byte intacto e `.demo-credentials.json` não foi criado. Next e contas efêmeras foram encerrados.

O motor processou 1800 frames, código 0: três alertas entregues, zero frames substituídos e zero erros HTTP do publicador. O observador terminou em 195,03 segundos incluindo preparação/inicialização. Os tracks 1 e 2 permaneceram presentes nas amostras até o frame final. No frame 1799, `finished` tornou a fonte não atual e acionou invalidação sticky. O campo genérico `loss_or_change_after_assignment=true` também abrange essa indisponibilidade terminal. Não houve perda/troca de IDs nas amostras `receiving`. As sessões já estavam revogadas e o Next encerrado antes do término.

## Testes e preservação

- Frontend: 64/64; backend: 33/33, um aviso AnyIO preexistente.
- Build Next, typecheck e `git diff --check`: aprovados. Novos arquivos sem diagnósticos em `diff --no-index --check`.
- A primeira tentativa das suítes no sandbox falhou na inicialização de subprocessos; ambas passaram integralmente no ambiente local autorizado, sem alteração de testes.
- 87 arquivos existentes do snapshot idênticos; cópia da calibração idêntica ao original.
- 29 arquivos estáticos, HTML, respostas e logs verificados pelo harness: zero marcadores privados. Verificação suplementar: `secret-scan.json`.

Evidências: `automatic-result.json`, `http-result.json`, `cleanup.json`, `scope-check.json`, `continuity-analysis.json`, `auto-assignment.png`, `auto-timeline.jsonl`, `observer-final.json`, `engine-output/resumo.json`, logs e `manifest-sha256.json`. Manifestos incluem somente artefatos públicos, nunca arquivos privados nem seus hashes.

## Limites e continuidade

Resultado limitado ao teste automatizado de integração e isolamento. Associação humana supervisionada não é declarada concluída. Navegador HTTPS **PENDENTE**: cliente de teste transportou explicitamente cookies Secure em loopback, sem relaxar o cookie. Não houve commit, push, merge, deploy ou túnel; Etapa 5 não iniciada. Branch `communication`, HEAD `b89d3a6b83a3b992ea499a6f34692dc943515baa`; alterações locais anteriores preservadas.

Reprodução sem confirmação por run: `../TESTE_SINTETICO_AUTOMATICO.md`. Cada execução usa diretório, run, câmera, segredo, bindings e prefixo Redis novos. Não existe repetição automática após falha.
