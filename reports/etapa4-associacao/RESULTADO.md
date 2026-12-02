# Fechamento da associação supervisionada — Etapa 4

## Nova execução com causa registrada — 02/12/2026

Veredito atual: **FAIL — ASSOCIACAO_REQUER_NOVA_RUN**. Uma única nova execução foi autorizada no chat. Nenhum grant, conta, senha operacional ou login de operação foi criado. O ambiente privado está idêntico ao backup; nenhuma repetição automática foi iniciada. Etapa 5 NÃO INICIADA.

Pasta exclusiva: **console-20261202-14d4b820/**. Run **a8ecc609-b104-4374-a3eb-5bfaaf8748ea**, câmera **etapa4-assoc-e2ae6ce35f**, created_at **2026-12-02T18:02:09.664214Z**, finished_at **2026-12-02T18:04:22.209555Z**. Vídeo sintético gravado com YOLO real/CUDA, calibração preservada, sem câmera ao vivo. Engine exit 0, 960 frames até 959, três alertas e métricas disponíveis. A nova leitura de imagem usa corretamente fid; não ocorreu a falha de EOF da tentativa anterior.

Preflight: zero motores concorrentes, credenciais/grants ausentes, Redis real por leitura, API saudável em um processo, canal/host novos visíveis e com heartbeats recentes. O mesmo observador Python passou em 32 leituras consecutivas de saúde antes do motor. A autorização anterior não foi reaproveitada; o operador pediu expressamente outra run com INICIAR_RUN_AGORA.

### Linha do tempo da associação

| Ponto | Horário UTC / estado | Resultado |
|---|---|---|
| Run criada | 18:02:09.664214 / receiving posteriormente comprovado | IDs observados somente nesta execução |
| Captura e solicitação | **18:03:21.474**, frame **524**, receiving | Proposta: worker-a azul→5, worker-b vermelha→12; identidade física não garantida |
| Estabilidade anterior | Frames **490–524**, 15 amostras consecutivas | Critério mínimo atendido |
| Perda observada | Frame **569**, 18:03:27.190, ainda receiving | vision.people continha somente ID 12; ID 5 ausente |
| Proposta invalidada | **18:03:27.265** | Regra sticky bloqueou o canal **5,791 s** após emitir a solicitação |
| Mesmo ID volta | Frame **570**, 18:03:27.455 | IDs 5/12 presentes; flag sticky permanece true; sem reassociação automática |
| Resposta local | **Não recebida** | console-response.json não existe; nenhum consentimento operacional |
| Expiração do pedido | 18:03:41.474; registro local em 18:03:41.637 | Timeout registrado depois de a proposta já estar invalidada |
| Encerramento | **18:04:22.209555 / finished** | Nenhum apply executado |

O operador enviou a palavra CONFIRMO_ASSOCIACAO no **chat**, mas o prompt exige decisão exclusivamente no helper visível. Essa mensagem não foi convertida pelo agente em resposta do terminal e não gerou grants. Horário exato dessa mensagem não foi inferido. Não houve CANCELAR digitado/registrado. Tracks apresentados foram 5 e 12; **tracks confirmados pelo canal: nenhum**.

A evidência desta vez identifica a causa: ausência do ID 5 no frame 569. Não foi falha do heartbeat como origem do bloqueio desta run. O registro channel-aborted.json com helper_state_not_eligible/CONCLUIDO veio depois do resultado: é consequência do encerramento lógico do canal. Não foram relaxadas perda sticky, continuidade, validade da solicitação, autorização ou cookie Secure. Um retorno do mesmo número não prova continuidade de identidade e não reabilita a proposta.

### Validação e evidências

Após a janela crítica: **64/64 testes frontend**, typecheck, build e **33/33 backend** aprovados, com aviso AnyIO já conhecido. Esses testes são regressões e não comprovam login/autorização de operação nesta run. Nenhum código de motor/tracking/risco/backend/calibração foi alterado. A única adição de diagnóstico anterior ao motor foi o modo health do observador, sem escrita em grants.

Evidências: confirmation-request.json, associacao.png, capture-status.json, capture-telemetry.json, confirmation-window-timeline.json, observed-timeline.jsonl, apply-result.json, console-refusal.json, channel-aborted.json, run-end.json, status-final.json, outcome.json e engine-output/. Logs de testes/build/tipos/backend estão na mesma pasta. Valores Redis, segredos de sessão, senhas, hashes de senha e backups não integram a entrega pública. Os manifests excluem arquivos privados, locks e heartbeats dinâmicos.

Redis real: **PASS**. Provisionamento e associação supervisionada: **FAIL — bloqueados antes do apply**. Login/autorização de operação: **FAIL — não executados**. Navegador HTTPS: **PENDENTE**. Etapa 5: **NÃO INICIADA**. Para outra tentativa, será necessário novo preflight/canal/câmera/autorização. Este trecho demonstrou uma janela de apenas cerca de seis segundos antes da perda de ID; repetir a execução não garante tempo suficiente. Uma alternativa deve oferecer continuidade de tracking por tempo suficiente, sob autorização própria, sem alterar o motor nem ignorar a perda nesta tarefa.

## Execução autorizada pela janela local — 02/12/2026

Veredito desta execução: **FAIL — ASSOCIACAO_REQUER_NOVA_RUN**. Nenhuma conta, senha operacional ou grant foi criado. A janela não recebeu uma solicitação de associação; portanto, não houve confirmação nem cancelamento humano. O ambiente privado está idêntico ao backup. Etapa 5 NÃO INICIADA.

O operador enviou nova autorização INICIAR_RUN_AGORA. A revalidação anterior ao motor confirmou host e Node vivos, console visível/não minimizada/sem seleção, heartbeats recentes, nenhum motor concorrente, API saudável, Redis real por leitura e ausência de credenciais/grants operacionais. Foi iniciada **uma única run**, sem repetição automática:

- run_id: **8f971645-3885-422e-8c54-545745141baa**;
- camera_id: **etapa4-assoc-c9a0912f42**;
- created_at: **2026-12-02T17:44:11.222546Z**;
- finished_at: **2026-12-02T17:47:01.624061Z**;
- fonte: sintetico(1).mp4, vídeo sintético gravado, YOLO real em CUDA; não é câmera ao vivo;
- saída: console-20261202-df9bec20/engine-output; 960 registros de frame, índices 0–959;
- captura de associação: **não ocorreu**;
- confirmação, revalidação de associação e apply: **não ocorreram**;
- tracks confirmados: **nenhum**. IDs históricos não foram transportados para grants.

O observador rejeitou a operacionalidade do canal antes da captura, registrando channel-aborted.json em 2026-12-02T17:44:10.098Z. O registro original contém somente helper_not_operational, sem o predicado ou snapshot que falhou: a causa específica não pode ser afirmada. O host e Node estavam ativos em consulta posterior, mas isso não prova que todas as condições passaram naquele instante. O código antigo do coordenador nomeou esse caminho operator_channel_refused; **esse rótulo não significa recusa do operador**. console-response.json e console-refusal.json não existem nesta tentativa. A rotina de provisionamento não foi chamada.

Após o canal já ter sido rejeitado, o observador também falhou ao tentar ler o último frame. Foi identificado um erro no coletor: ele lia fid+1, embora engine/pipeline.py reinicie o VideoCapture em zero após a calibração. No fid 959, tentava ler fora dos 960 frames. **O erro era do observador, não do motor**, e foi corrigido somente depois desta run, sem alterar seus artefatos históricos. As capturas anteriores feitas por esses coletores usavam o frame seguinte ao da telemetria; nenhuma gerou grants válidos. Não foram reeditadas para aparentar correspondência exata.

Correções locais após o encerramento: o diagnóstico nova_run.py usa fid e verifica offline que o frame final 959 é legível; falha de leitura bloqueia o canal sem derrubar a coleta silenciosamente. Verificações de janela agora registram qual condição falhou e os metadados públicos correspondentes, mantendo os mesmos limites. Compartilhamento transitório de arquivos pode ser repetido de forma limitada; janela minimizada, seleção, heartbeat vencido ou divergência continuam sendo erros. O coordenador distingue falha de saúde do canal de recusa/timeout e registra o código de saída do observador em futuras execuções. **Não se declara resolvida a causa específica da rejeição inicial, pois o log desta run não a identifica.** Nenhum limite de consentimento ou autenticação foi relaxado.

Validação após o encerramento: **64/64 frontend**, typecheck e build aprovados; **33/33 backend**, com aviso AnyIO preexistente; verificação offline do classificador/frame final aprovada; git diff --check aprovado. Esses testes não constituem confirmação humana nem login na run. O manifesto prévio foi preservado como manifest-before-postrun-fixes.json antes de gerar hashes dos diagnósticos corrigidos. status-final.json e outcome.json registram o estado final consultado após a falha; não foram apresentados como checkpoint original do observador.

Evidências exclusivas em console-20261202-df9bec20/: start-authorization.json, channel-aborted.json, apply-result.json, observer.log, status-final.json, outcome.json, tests-after-run.log, typecheck-after-run.log, build-after-run.log, backend-after-run.log e engine-output/. Arquivos privados, backups e seus hashes não entram no manifesto. Relatórios e artefatos anteriores foram preservados, com esta atualização explícita do estado atual.

Redis real: **PASS**. Provisionamento: **FAIL — não executado**. Associação supervisionada: **FAIL**. Login/autorização local nesta run: **FAIL — não executado**. Navegador HTTPS: **PENDENTE**. Etapa 5: **NÃO INICIADA**. O canal atual está concluído, não reutilizável; uma tentativa futura exige preflight/canal/câmera novos e outra autorização INICIAR_RUN_AGORA. Nenhuma repetição automática foi iniciada.

### Revalidação da autorização e recuperação do host — 02/12/2026

O operador respondeu INICIAR_RUN_AGORA, mas o recheck anterior ao motor encontrou o host de visibilidade encerrado e seu heartbeat vencido. O Node estava órfão e continuava aguardando; não havia solicitação nem decisão de associação. **A autorização foi bloqueada antes de iniciar qualquer motor ou gravar grants.** Foi encontrado arquivo temporário de heartbeat pendente; falha de compartilhamento durante a troca do arquivo é a hipótese consistente com esse vestígio, sem stack histórico disponível para atribuir causa definitiva.

O canal e processos próprios dessa abertura foram identificados e encerrados, com registros arquivados em console-launch-2. A correção adiciona repetição curta e limitada para conflitos transitórios de compartilhamento de arquivos; EEXIST e falhas persistentes continuam sendo erros. O host agora encerra seu próprio filho Node se falhar, evitando helper órfão, e grava código de erro sanitizado. O observador usa a mesma tolerância limitada para snapshots. Não houve relaxamento da validade, heartbeat, consentimento, fonte atual, cookie Secure, Redis ou autorização.

Canal novo aberto e verificado: console visível, não minimizada, sem seleção, aguardando solicitação. Teste nativo de oito bloqueios breves de leitura passou, com o mesmo host sobrevivendo e heartbeat avançando. **64/64 testes frontend e typecheck aprovados**. Nenhuma solicitação, resposta de associação, motor ou conta operacional existe. O ambiente privado permaneceu preservado. A nova abertura aguarda outra autorização INICIAR_RUN_AGORA, conforme a regra de nova autorização após falha da janela. Etapa 5 não iniciada.

## Preflight com janela local — 02/12/2026

Estado atual: **PARTIAL — PRONTO_PARA_INICIAR_RUN**, aguardando exclusivamente a autorização de início `INICIAR_RUN_AGORA` no chat. **O motor não foi iniciado, não existe solicitação de associação e nenhum grant/conta/senha foi criado.** As tentativas descritas abaixo permanecem históricas e não são reutilizadas.

Preparação em console-20261202-df9bec20/: Redis real autenticado por leitura, API isolada localhost:8014 com um worker sem reload, ausência de motor concorrente, credenciais/grants operacionais ausentes, arquivos privados ignorados, backup privado restrito fora do repositório e ambiente preservado. Pasta/câmera novas e CUDA foram preparados, sem executar o motor. Próxima execução exige autorização nova e fresca, vinculada ao canal; não há repetição automática.

Helper local aberto automaticamente em cmd.exe visível. Estado `AGUARDANDO_SOLICITACAO_DA_RUN`, entrada TTY, heartbeat recente, handle de janela presente e visibilidade nativa comprovados. A primeira abertura entrou em seleção de texto e foi encerrada somente após conferir identidade dos processos próprios, sem pedido nem resposta de consentimento. Seus registros foram arquivados. O host atual configura apenas a própria console para desabilitar Quick Edit e registra visibilidade, seleção, minimização e saúde; não envia teclas nem modifica configuração global. Referência da API: [Microsoft SetConsoleMode](https://learn.microsoft.com/windows/console/setconsolemode). O inventário de automação não expôs a janela de console; a prova operacional usa os metadados nativos da própria janela, TTY e heartbeats em vez de alegar uma captura de UI inexistente.

O helper Node/TypeScript não importa autenticação nem provisionador, apenas registra uma decisão única digitada no terminal. Aceita somente CONFIRMO_ASSOCIACAO ou CANCELAR após o pedido atual; entrada anterior não é retida como autorização. O pedido tem identificador único, hash canônico, hash da imagem PNG, run/câmera/created_at/tracks e validade de 20 segundos. Respostas expiradas, preexistentes, reutilizadas, canceladas ou divergentes são recusadas. Janela fechada, minimizada, em seleção ou sem heartbeat impede apply. O host mostra automaticamente a imagem em visualizador local somente de leitura; a decisão continua exclusiva no terminal.

O coordenador mantém observação contínua e, somente após decisão válida da console, chama o harness em apply-console, que revalida fonte/associação, validade, imagem, saúde da janela e ausência de mudança no ambiente antes da escrita. A chamada legada por chat não é aceita em pasta com canal de console. Atualizações futuras do ambiente serão verificadas por conteúdo protegido, sem expor valores/hashes privados. Não foi executado apply neste preflight.

Validação: **63/63 testes frontend aprovados**, incluindo cinco testes de protocolo em diretórios temporários isolados, sem produzir consentimento operacional; typecheck aprovado; classificador e CUDA preparados conforme fluxo existente. Varredura anterior ao fechamento: 788 arquivos examinados, zero marcadores privados. Os testes completos/build/backend após a janela crítica ainda dependem de a run autorizada chegar ao provisionamento. Backend/motor/tracking/risco/calibração e políticas de autenticação de produção não foram alterados. Cookie Secure mantido; HTTPS em navegador continua pendente. Etapa 5 NÃO INICIADA.

Arquivos desta preparação: frontend/scripts/association-channel.ts, association-console.ts, association-console-host.py e association-coordinator.ts; frontend/tests/association-channel.test.ts e live-association.ts; observador de diagnóstico nova_run.py; launcher e evidências não secretas na pasta exclusiva. Os arquivos de produção da API/frontend permanecem preservados. Sem push, merge, deploy, túnel ou Vercel.

## Nova tentativa — 01/12/2026

Veredito atual: **ASSOCIACAO_REQUER_NOVA_RUN**. A tentativa anterior e o texto abaixo são históricos. Nesta nova tentativa o operador confirmou exatamente worker-a→5 / worker-b→12, run faf0be97-fdea-4287-aaa1-f43a027e358b, câmera etapa4-assoc-e0328c7f2b, created_at 2026-12-01T17:54:54.857597Z. Na revalidação imediata após a resposta, a run já estava finished (encerrada em 2026-12-01T17:56:55.695051Z), latest stale, run_finished=true e somente track 5 presente; o observador registrou perda/mudança desde a captura. A confirmação humana corresponde à captura, mas não autoriza provisionar depois do encerramento.

**Nenhum provisionamento, conta operacional, senha ou grant foi criado.** O ambiente privado permaneceu idêntico ao backup. Não houve rotação, alteração de produção/motor/backend, deploy, túnel, push, merge ou Etapa 5.

Preflight completo antes do motor: ignore privado, ausência de contas/grants existentes, Redis real autenticado por leitura, API local saudável em processo único sem reload, inexistência de motor concorrente, nova pasta/câmera, CUDA, observador e harness rápido preparados. Seis testes rápidos do provisionador, typecheck e teste do classificador visual com fixture histórico passaram. A run nova usou exclusivamente IDs observados nela: azul/5 e vermelha/12, estáveis nos frames 490–524 em 15 amostras consecutivas. O pedido exato de confirmação foi feito imediatamente após inspecionar a captura e reconsultar estado receiving, idade da telemetria 0,015 s e latest frame 603, sem executar testes longos ou documentação durante a janela.

Evidências exclusivas em **nova-20261201-e1142aad/**: preflight.json, prepared-run.json, run-metadata.json, associacao.png, capture-status.json, capture-telemetry.json, confirmation-request.json, human-confirmation.json, status-after-confirmation.json, validation-after-confirmation.json, observed-timeline.jsonl, run-end.json e engine-output/. O novo harness opt-in frontend/tests/live-association.ts foi preparado para revalidar, provisionar e executar os testes rápidos somente após confirmação válida; não foi executado em modo apply porque a fase D falhou. O observador nova_run.py monitora continuamente cores da simulação e IDs, rejeita negativos/duplicados/ambiguidade e mantém perda/mudança sticky após a captura. Classificação de cor não substitui confirmação humana nem identidade física.

Redis real: **PASS**. Provisionamento: **FAIL — não executado por bloqueio de revalidação**. Associação supervisionada atual: **FAIL**. Login/autorização local nesta tentativa: **FAIL — não executado** (as provas anteriores continuam históricas). Navegador HTTPS: **PENDENTE**. Etapa 5: **NÃO INICIADA**. As fases E/F/G não foram iniciadas; nenhuma suíte completa/build foi executada depois de iniciar o motor. Uma próxima tentativa exige nova run e nova confirmação; esta não pode ser transportada para outra execução.

Status: **PARTIAL — ASSOCIACAO_AGUARDA_CONFIRMACAO_HUMANA**. Nenhum grant real foi gravado. Etapa 5 não iniciada.

Data: 30/11/2026, America/Sao_Paulo. Branch communication, commit b89d3a6b83a3b992ea499a6f34692dc943515baa, com trabalho anterior preservado. Prompt aplicado: PromptFechamentoEtapa4Associacao.md e agenteHackIA.md.

## Auditoria e preparação

Arquivos privados ignorados e não rastreados. Redis continua configurado, sem divulgação de valores. Usuário confirmou neste chat que Eviction está desabilitado; não foi alterado nem inspecionado o painel. Backup local privado do ambiente criado fora do repositório, com herança de ACL desabilitada e acesso restrito ao usuário atual. Localização e conteúdo não integram este relatório nem manifesto. O ambiente atual continua idêntico ao backup antes do provisionamento real.

Somente o provisionamento local foi corrigido; autenticação de produção, motor, tracking, risco, calibração e backend não foram alterados. Relatórios anteriores preservados. Sem push, merge, deploy, túnel ou Vercel.

## Provisionador

Agora exige run/câmera/created_at, dois usernames e dois tracks observados explicitamente. Recusa ausência, negativos, fracionários, duplicados, valores fora de inteiro seguro e usernames inválidos/duplicados. Não há defaults de tracks. A assinatura antiga com somente três argumentos passa a falhar sem escrita, por segurança; os três argumentos iniciais mantêm ordem e significado.

Preserva o ambiente existente e altera exclusivamente VIGIA_ASSIGNMENTS_JSON, VIGIA_DEMO_USERS_JSON e, somente se ausente, VIGIA_SESSION_SECRET. Valores Redis/backend, comentários, CRLF e conteúdo multilinha são preservados. Credenciais existentes exigem --rotate-credentials explícito. --dry-run não escreve e mostra somente nomes de contas/variáveis. Hashes scrypt, salts, bindings novos e created_at seguem o modelo existente. Lock, conferência de alterações concorrentes, arquivos temporários ignorados e restauração em falha tratável protegem o provisionamento local; não se alega transação de dois arquivos resistente a falha completa do sistema.

Testes antes de qualquer uso real: **58/58 frontend**, typecheck e build aprovados. Backend: **33/33**, um aviso AnyIO preexistente. git diff --check aprovado. Nenhum provisionamento real foi executado, nem mesmo para aproveitar IDs históricos.

## Execução atual

- Entrada: sintetico(1).mp4, vídeo sintético GRAVADO, 960 frames/30 FPS/32 segundos; não é câmera ao vivo.
- Inferência: YOLO real, yolo26n.pt, CUDA na NVIDIA GeForce RTX 5050.
- Calibração: cópia inalterada da calibração compatível com essa execução anterior; reprodução técnica não comprova exatidão física da distorção/geometria sintética.
- API isolada: localhost:8014, um processo Uvicorn, um worker, sem reload; API anterior preservada.
- Saída exclusiva: run-247a78faaa, câmera etapa4-assoc-247a78faaa.
- run_id: e582adc7-4760-4c40-9272-b454619512bb.
- created_at: 2026-11-30T19:49:44.320490Z.
- Estado na captura: receiving, fonte atual, antes do encerramento natural.
- Janela observada com os dois IDs: frames 491–537; presença nos snapshots amostrados, sem provar identidade entre todas as consultas.
- Captura: frame lógico 537, frame de origem 538 (o motor lê o primeiro frame para calibração).

Os vídeos disponíveis têm 32 s e 30,1 s. O usuário escolheu explicitamente **repetições controladas, cada uma com nova run e nova confirmação**. Não houve loop, extensão artificial do vídeo, pausa do motor ou reaproveitamento de run encerrada. O processo segue seu encerramento natural; a próxima ação deve consultar status atual. A confirmação desta captura perde validade operacional se a run encerrar ou o track mudar antes do provisionamento.

Atualização de encerramento: esta run terminou naturalmente em **2026-11-30T19:51:23.596527Z**, estado finished, frame 959, engine exit 0. A confirmação solicitada no chat não havia sido recebida. **Nenhum grant foi gerado**; esta captura agora é evidência histórica, não autoriza associação atual. A próxima repetição precisará de nova run, nova captura e nova confirmação. A execução completa levou 129,62 segundos de parede incluindo inicialização; entregou três alertas, zero frames substituídos e zero erros HTTP, sem aprovação da qualidade dos alertas. O coletor observou também IDs -1 e 3 antes/fora da janela apresentada; -1 não é elegível para provisionamento. Perdas observadas estão em run-end.json/observed-timeline.jsonl, sem inferir automaticamente que IDs diferentes seriam a mesma pessoa.

## Confirmação e permissões

**Pendente.** Figura azul/Visual A: track observado 5. Figura vermelha/Visual B: track observado 12. Estes são candidatos apresentados ao usuário; não são grants nem associação concluída por decisão do agente. Ver ASSOCIACAO_SUPERVISIONADA.md e captura.

Contas criadas nesta execução: nenhuma. Usernames propostos: supervisor-demo, worker-a, worker-b. Senhas não foram geradas para operação nem expostas. Login/autorização contra essa run ainda não executados: dependem da confirmação e revalidação da run ativa. Não se usa finished para declarar avaliação pessoal atual.

## Evidências e pendências

- baseline-tests.log: 53 testes anteriores aprovados; tests.log: 58 após a correção.
- typecheck.log, build.log, backend-tests.log e security-scan.log.
- observe_run.py: coletor/launcher de diagnóstico, sem qualquer chamada de provisionamento, login ou gravação de grants.
- run-247a78faaa: captura, status/telemetria da captura, solicitação de confirmação e linha do tempo. engine.log/frames.jsonl/run-end.json documentam inferência e encerramento quando disponível.
- integrity-check.json e manifest-sha256.json: preservação e hashes de artefatos não secretos. Arquivos ainda em gravação são excluídos do manifesto inicial e indicados como dinâmicos.

Após o encerramento, logs do motor e linha do tempo passaram a estáveis e foram incluídos no manifesto final. api.log continua dinâmico enquanto a API isolada atende consultas, por isso permanece excluído. O backup privado e seu localizador ignorado nunca integram o manifesto.

Redis: **PASS**, conforme fechamento real anterior. Associação supervisionada: **AGUARDA CONFIRMAÇÃO**. Autenticação/autorização nesta run: **NÃO EXECUTADA**. Navegador HTTPS: **PENDENTE**; cookie Secure não foi enfraquecido. Reciclagem de ID entre consultas permanece limitação do contrato. Etapa 4 não é declarada PASS; Etapa 5 não iniciada.

## Atualização 02/12/2026 — teste sintético automático autorizado

O usuário escolheu **sem confirmação por run** para o teste sintético. Uma nova cena de 120 s foi executada com YOLO/CUDA, FastAPI, Next compilado e Redis externo reais. Resultado: **TESTE_SINTETICO_AUTOMATIZADO_PASS**, 37 verificações HTTP durante receiving, 64 testes frontend, 33 backend, build/typecheck e diff check aprovados. Worker-a (azul) recebeu somente seu alerta; worker-b (vermelho) não recebeu esse alerta. Revogação persistiu após reiniciar Next; nove chaves temporárias foram removidas. Contas/grants apenas no processo; ambiente privado intacto e nenhuma credencial operacional persistida.

A run fc318475-af55-4917-baec-7cc3d3a8ef6c terminou naturalmente nos 1800 frames. O bloqueio sticky ocorreu no estado finished, com ambos os tracks ainda presentes; não se trata de perda observada de ID durante os testes. Este resultado não representa confirmação humana de associação. HTTPS continua pendente; Etapa 5 não iniciada. Histórico anterior preservado.

Evidências: [relatório desta execução](auto-20261202-cbaa18b6/RESULTADO.md). Reprodução sem confirmação: [protocolo automático](TESTE_SINTETICO_AUTOMATICO.md).
