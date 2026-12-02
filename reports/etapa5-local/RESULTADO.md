# Etapa 5 — Frontend

## Resultado

- **Status: PARTIAL.** Interface implementada e exercitada em navegador, inclusive com API, YOLO/CUDA e Redis reais sobre entrada sintética gravada. Validação HTTPS confiável e reprodução nativa do formato de clipe permanecem pendentes. Associação humana para pessoas reais não é alegada.
- Referência: branch communication, HEAD b89d3a6b83a3b992ea499a6f34692dc943515baa. Alterações locais anteriores preservadas. Sem commit, push, deploy, túnel ou Etapa 6.
- O prompt da Etapa 5 aceitou explicitamente o teste sintético automático da Etapa 4 como pré-requisito. A escolha do usuário sem confirmação por run foi aplicada somente às figuras sintéticas por cor. Não foram geradas confirmações humanas fictícias.

## Telas e fluxos entregues

Login, sessão e logout existentes reutilizados; seleção restrita a execuções autorizadas; avaliação pessoal ou agregada; comunicação e atualização; histórico incremental com apresentação paginada; detalhes; clipes autenticados com download e erro de mídia; métricas do supervisor com unidade/contexto. Layout responsivo em português, foco visível, navegação por teclado, link de salto e mensagens acessíveis sem depender apenas de cor.

Arquivos: frontend/app/page.tsx, layout.tsx, monitor.tsx, globals.css; frontend/lib/monitoring.ts; testes monitoring.test.ts e ui-demo.ts; extensão opcional --ui do harness synthetic-auto-integration.ts. Autenticação, autorização, Redis de produção, contratos, handlers, If-Range, backend, motor, tracking, risco e calibração não foram alterados. O snapshot de 87 arquivos existentes mudou somente page.tsx e layout.tsx; novos arquivos/testes/documentação são identificados separadamente.

## Mapeamento de estados e mensagens

| Situação | Tratamento |
|---|---|
| Carregamento de sessão | Verificando sessão; submissão desabilitada |
| Sem execução | Lista vazia/seleção autorizada, sem avaliação |
| Waiting ou telemetria 404 | Aguardando telemetria |
| Stale / consulta antiga | Dados desatualizados; sem risco atual confirmado |
| Finished | Execução encerrada; dados históricos |
| Indeterminate / not_evaluable | Não é possível avaliar |
| Fonte sem comunicação | Sem comunicação; histórico pode estar desatualizado |
| Resposta inválida/erro | Falha na consulta, repetição periódica |
| Recurso 404 | Execução não encontrada |
| 401 | Retorno ao login e descarte do estado anterior |
| 403 | Acesso negado; eventos pessoais removidos |
| Verde / sem alerta pessoal | Ausência de indicação pelo algoritmo; não garante segurança |
| Clipe 404 | Ainda não disponível ou não encontrado |
| Mídia incompatível | Mensagem explícita e download autorizado |

## Polling, cancelamento e deduplicação

Lista a cada 4 s após conclusão. Uma única cadeia por run, alertas aproximadamente 1 s após conclusão, status/telemetria a cada 3 s e métricas disponíveis a cada 5 s. Nenhum setInterval de requisições. Cancelamento por AbortController e geração descartam respostas antigas ao trocar run ou sair; cursor, IDs, baseline e dados são reiniciados.

O cursor segue a página bruta do servidor mesmo quando a projeção pessoal é vazia. Uma página nova por vez, limite 100; cache local de eventos, apresentação 10 por vez. IDs únicos deduplicam páginas e repetições internas. O primeiro carregamento e a recuperação incerta são históricos até alcançar a cauda; não geram som/vibração retroativos. Eventos novos geram aviso mesmo sem mudança de cor.

Som e vibração são opt-in separados, desabilitados inicialmente. Controles ativados explicitamente e aviso visual novo comprovados em fixture; não se alega medição acústica, vibração física ou recebimento pelo trabalhador. Aviso visual e limitações permanecem sempre visíveis.

## Testes e evidências

- Baseline: 64 testes anteriores aprovados. Final: **74/74** testes frontend; **33/33** backend, um aviso AnyIO preexistente.
- Build Next e typecheck aprovados. Regressão HTTP existente: **35 verificações**, sem marcadores privados em HTML/bundle. git diff --check aprovado; novos arquivos também verificados separadamente.
- Dez testes novos cobrem semântica não avaliável, pessoal/indeterminado, paginação com projeção vazia, duplicatas internas e repetidas, reconexão silenciosa, reinício por run, fonte histórica, ausência de sobreposição, abort e recuperação de erro, fuso de Brasília.
- Navegador real Chrome, formulários normais: supervisor e trabalhadores; seleção, detalhes, carregamento incremental de 120 eventos, clipe 404, encerramento com métricas, 403 pessoal, 401 retornando ao login, espera, stale, sem telemetria, indeterminação, fonte offline e resposta inválida. Esses estados difíceis usam backend/Redis **SIMULADOS**, identificados em fixture/browser-checks.json.
- Troca de execução com atraso de 800 ms e consulta pendente: voltou à execução original, frame 30, 120 eventos, baseline silencioso; não exibiu frame 99 da outra execução. Controles e histórico foram reiniciados.
- Teclado: Tab do usuário para senha e Enter no formulário comprovados. Viewports padrão 1440 px e celular 390×844: conteúdo sem overflow horizontal (scrollWidth 375 em viewport 390, descontada a barra). Oito amostras de contraste por estilos computados: mínimo **8,24:1**, acima de 4,5:1. Isso não é auditoria completa de leitor de tela ou certificação de acessibilidade.
- 24 capturas em screenshots/: desktop, celular, estados, worker, integração real e fallback do clipe. São capturas reais do navegador, sem credenciais. Ver real-supervisor-desktop.png, real-worker-a-mobile.png, real-worker-b-mobile.png e fixture-clip-download-fallback.png.

## Integração real e permissões

Run principal: **0aa75439-3bcd-4440-a177-0b578e58b2f0**, câmera etapa4-auto-a5726d49f9, em ../etapa4-associacao/etapa5-64d1000aab. Entrada sintética autorizada de 120 s reutilizada explicitamente, sem loop; uma nova run, câmera, credenciais, bindings e prefixo Redis. IDs observados nesta run: azul/worker-a = 1; vermelho/worker-b = 2. YOLO real na CUDA, API e Redis externos reais, Next compilado. Não é câmera ao vivo nem associação de pessoas reais.

**37 verificações HTTP reais aprovadas em receiving**, incluindo counters/TTL/bindings, logout/revogação e reinício do Next. Motor: 1800 frames, saída 0, encerramento natural; observador 188,88 s incluindo preparação. O flag sticky final também abrange finished, com ambos os IDs ainda presentes; não é continuidade física comprovada entre amostras.

| Papel | Observado na interface real |
|---|---|
| Supervisor | Login normal, run concedida, avaliação, três eventos, detalhes e arquivo de clipe obtido |
| Worker-a | Login, projeção pessoal, dois eventos; sem métricas ou clipes |
| Worker-b | Login, um evento próprio com track 2; sem métricas ou clipes |
| Logout | Primeiro supervisor e ambos trabalhadores retornaram ao formulário; logout final do segundo login supervisor não foi confirmado na UI antes do limite de 100 s |

O B tinha zero eventos no início dos testes HTTP e um evento depois, na consulta visual; não se confundem esses momentos. O conjunto pessoal A/B permaneceu distinto. A correção dos alertas físicos não foi aprovada.

A janela expirou antes do marcador ui-complete.json: browser_window_completed=false é preservado no resultado do harness. real-browser-checks.json registra exatamente o que foi observado e a falha de confirmação do último logout, sem alegar sessão encerrada na UI. O ambiente inteiro foi encerrado, as contas/grants existiam somente no processo, o segredo efêmero foi descartado e **13/13 chaves** registradas foram removidas com ausência verificada. .env.local permaneceu byte a byte intacto; nenhum .demo-credentials.json operacional foi criado.

Tentativas anteriores foram preservadas: etapa5-f3e45c0f3b passou 37 checks HTTP mas falhou ao usar Windows PowerShell 5 com módulos herdados de PowerShell 7; etapa5-250ecdaa1d passou checks HTTP mas o processo do navegador não tinha leitura do arquivo owner-only. Ambas terminaram naturalmente e limparam 9/9 chaves. A correção foi comprovada em probe sem segredo antes da run principal: PowerShell 7 e DACL do arquivo temporário somente proprietário + leitura do grupo local autorizado CodexSandboxUsers. Sem mudança em grupos/contas do sistema, autenticação ou permissões operacionais. Não há repetição automática no harness.

## HTTPS, clipes e associação humana

HTTPS **PENDENTE**. O certificado localhost existente apresentou UntrustedRoot. Nenhuma confiança foi instalada ou contornada; não se exportou chave privada. Login/logout normais em Chrome HTTP localhost aceitaram o cookie Secure, preservando HttpOnly e SameSite=Strict; isso não comprova HTTPS. O procedimento concreto para nova origem HTTPS confiável e repetição de login/logout está em frontend/ETAPA5.md.

Reprodução nativa do clipe **não validada**: o arquivo real tem FourCC FMP4, 90 frames/15 FPS e é legível pelo OpenCV; a tela do Chrome indicou falha de mídia, sem frame decodificado confirmado. O backend/motor não foi alterado para transcodificar. A versão final foi validada com o mesmo arquivo como fixture: mensagem de erro e link de download autorizado visíveis. Essa evidência comprova fallback, não reprodução bem-sucedida no navegador.

Associação humana supervisionada para pessoas reais continua pendente e não é substituída pela regra de cor do teste. Reciclagem de IDs não observada entre consultas continua limitação do contrato. Sem aprovação da qualidade de risco ou segurança operacional.

## Ambiente reproduzível, limpeza e handoff

frontend/ETAPA5.md documenta fixtures locais, controles, credenciais privadas, sinal de encerramento, demo real --ui e os passos de HTTPS. Os processos de fixtures, Next e motores de teste foram encerrados; arquivos temporários de credenciais e probes removidos. Evidências de limpeza estão nas pastas de cada run. O serviço API isolado preexistente foi preservado.

Inputs para PromptEtapa6: interface e modelos públicos, testes monitoring.test.ts, cenários ui-demo.ts, testes HTTP e reales, matriz de estados/permissões, contraste, capturas, limpeza e limitações acima. Antes de declarar validação integral, concluir HTTPS confiável e compatibilidade/reprodução do clipe; para pessoas reais, concluir protocolo humano e tratar limites de geração de tracking. **Etapa 6 não iniciada.**
