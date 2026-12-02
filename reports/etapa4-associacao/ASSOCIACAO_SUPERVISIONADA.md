# Associação apresentada para decisão humana

## Tentativa mais recente de 02/12/2026 — perda real de ID antes da confirmação

**FAIL — ASSOCIACAO_REQUER_NOVA_RUN.** Run a8ecc609-b104-4374-a3eb-5bfaaf8748ea, câmera etapa4-assoc-e2ae6ce35f, created_at 2026-12-02T18:02:09.664214Z. A captura válida do frame 524 propôs figura azul/worker-a→5 e vermelha/worker-b→12, após estabilidade nos frames 490–524 (15 amostras).

A solicitação do helper foi emitida em 18:03:21.474Z. No frame 569, vision.people passou a conter somente ID 12. A proposta foi bloqueada em 18:03:27.265Z, **5,791 segundos após a solicitação**. O mesmo ID 5 reapareceu no frame 570; a perda sticky permaneceu, conforme a política. Nenhuma associação foi concluída e nenhum grant, conta ou senha foi criado.

Foi recebida a palavra CONFIRMO_ASSOCIACAO no chat. **Não houve resposta no canal local** e ela não foi fabricada a partir da mensagem. A proposta já não podia ser provisionada após a perda, mesmo se recebesse confirmação posterior. A run terminou naturalmente em 2026-12-02T18:04:22.209555Z. Registros completos e imagem preservados em console-20261202-14d4b820/.

Esta execução não confirmou identidade física, nem autorizou outra run. Redis real permanece PASS; login/autorização de operação não executados; HTTPS pendente; Etapa 5 não iniciada. O próximo cenário deve oferecer intervalo de tracking contínuo suficiente para confirmação e testes, com nova autorização.

## Tentativa de 02/12/2026 — canal bloqueado antes da captura

**FAIL — ASSOCIACAO_REQUER_NOVA_RUN.** Uma única run autorizada foi executada: 8f971645-3885-422e-8c54-545745141baa, câmera etapa4-assoc-c9a0912f42, created_at 2026-12-02T17:44:11.222546Z; encerrada em 2026-12-02T17:47:01.624061Z.

Não houve captura proposta, solicitação de associação, decisão humana, tracks confirmados ou provisionamento. O observador rejeitou uma verificação de operacionalidade da janela; o log original não identifica qual predicado falhou. O rótulo antigo operator_channel_refused era genérico e não comprova cancelamento humano. O ambiente privado permaneceu preservado, sem contas ou grants novos.

Foi corrigida após o encerramento uma falha separada do coletor de imagem: o motor reinicia o vídeo em zero, então a imagem deve usar fid, não fid+1. As imagens anteriores não foram reescritas e nenhuma delas autorizou grants atuais. A causa precisa da rejeição inicial do canal continua sem evidência suficiente; foram adicionados diagnósticos específicos, mantendo todos os bloqueios. Não houve repetição automática. Novo canal, câmera e autorização serão necessários para outra tentativa. Redis real permanece PASS; navegador HTTPS pendente; Etapa 5 não iniciada.

## Tentativa de 01/12/2026 — confirmação recebida, revalidação negada

**ASSOCIACAO_REQUER_NOVA_RUN**. O operador confirmou no chat os valores exatos abaixo para a nova captura:

| Conta | Figura sintética | Track confirmado |
|---|---|---|
| worker-a | Azul | 5 |
| worker-b | Vermelha | 12 |

Run faf0be97-fdea-4287-aaa1-f43a027e358b; câmera etapa4-assoc-e0328c7f2b; created_at 2026-12-01T17:54:54.857597Z. Captura no frame 524; estabilidade observada entre 490–524, 15 amostras. Evidência: nova-20261201-e1142aad/associacao.png.

A reconsulta imediatamente após receber a confirmação retornou finished, telemetria stale, run_finished=true, frame 959 e somente track 5. O observador também registrou perda/mudança desde a captura. A execução encerrou em 2026-12-01T17:56:55.695051Z. Nenhum grant ou conta foi criado e nenhuma senha foi gerada para operação. Os registros de confirmação e rejeição estão na subpasta desta tentativa, sem credenciais. O nome pessoal do operador não foi coletado.

Esta confirmação tem validade histórica, não autoriza outra run. Para continuar será necessário novo run_id, nova câmera, nova captura e nova confirmação durante receiving. Navegador HTTPS permanece pendente; cookie Secure não foi alterado. O conteúdo abaixo descreve a tentativa de 30/11 e foi preservado como histórico.

Estado: **ASSOCIACAO_AGUARDA_CONFIRMACAO_HUMANA**. Sem grants reais. Captura de vídeo sintético gravado com inferência YOLO CUDA real; não é câmera ao vivo nem identificação física permanente.

**A run abaixo encerrou naturalmente sem confirmação em 30/11/2026, às 16:51:23, horário de São Paulo. O formulário histórico de confirmação abaixo não autoriza provisionamento atual. A próxima repetição exige outra captura/run e nova confirmação.**

Run e582adc7-4760-4c40-9272-b454619512bb, câmera etapa4-assoc-247a78faaa, created_at 2026-11-30T19:49:44.320490Z. Estado receiving na captura do frame 537. Consulte o status atual antes de qualquer ação: uma run encerrada não é avaliação pessoal atual.

| Referência visual na captura | Descrição não biométrica | Track observado | Conta proposta, ainda não concedida |
|---|---|---|---|
| Visual A, caixa amarela | Figura sintética de roupa azul, à esquerda das duas figuras | 5 | worker-a |
| Visual B, caixa ciano | Figura sintética de roupa vermelha, à direita | 12 | worker-b |

![Captura observada, não confirmada](run-247a78faaa/associacao.png)

As caixas usam a telemetria dessa run e a mesma correção de lente aplicada pelo motor, sem alterar detecções. A ordenação esquerda/direita só identifica as figuras da imagem; não associa automaticamente pessoas em outros frames/runs por proximidade. Os dois IDs permaneceram presentes nos snapshots amostrados da janela 491–537. A linha do tempo registra perdas/trocas observadas antes/depois; estabilidade dessa janela não garante continuidade física ou ausência de reciclagem invisível entre consultas.

Confirmação humana solicitada no chat, ainda não recebida:

```text
CONFIRMO_ASSOCIACAO
- worker-a -> track 5
- worker-b -> track 12
- run_id: e582adc7-4760-4c40-9272-b454619512bb
- camera_id: etapa4-assoc-247a78faaa
```

Quem confirmou associação/data: **ninguém, pendente**. Eviction desabilitado foi confirmado separadamente pelo operador no chat em 30/11/2026; essa resposta não confirma associação.

Após resposta explícita, verificar run receiving, mesma câmera/created_at e IDs presentes antes de executar o provisionador. Se encerrada, iniciar repetição controlada com nova run e exigir nova confirmação. Não transportar esta confirmação para outra run, mesmo que os IDs numéricos se repitam. Usernames e senhas operacionais só serão gerados após essa barreira; HTTPS continua pendente para validação de navegador.
