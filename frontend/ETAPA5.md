# Etapa 5 — monitoramento

A página `/` reutiliza `/api/auth/login`, `/api/auth/session`, `/api/auth/logout` e exclusivamente as seis rotas GET autorizadas de `/api/vigia`. Nenhuma configuração privada, associação ou senha é enviada em bundle. Não há LocalStorage, endpoint de escrita operacional ou administração de grants no cliente.

O supervisor vê execuções concedidas, avaliação agregada, eventos, detalhes, métricas publicadas e clipes. Trabalhadores recebem a projeção pessoal do servidor, sem métricas, clipes ou dados de outros tracks. O login não aceita papel, câmera ou track. HTTP 401 retorna ao login e limpa o estado da tela; 403 apresenta acesso negado e retira eventos pessoais. Logout só é anunciado como concluído após resposta válida do servidor; falha de comunicação conserva mensagem explícita de falha.

## Consultas e notificações

- Lista de execuções: reagendamento 4 s após conclusão.
- Uma cadeia sequencial por execução: alertas aproximadamente 1 s após conclusão; status/telemetria a cada 3 s; métricas, quando publicadas, em intervalo mínimo de 5 s. O tempo de rede é adicional.
- O cursor acompanha `nextOffset` da página bruta, inclusive quando a projeção pessoal está vazia. Cada página tem limite 100. O cliente acumula apenas páginas novas; a apresentação mostra 10 eventos por vez e permite expandir mais 10, sem reler todas as páginas.
- Trocar run ou sair cancela a cadeia e os clipes por AbortController. Uma geração invalida respostas antigas. Cursor, IDs vistos, histórico, baseline, métricas e clipe são reiniciados. A expiração da última consulta retira avaliação atual mesmo antes de uma resposta de erro.
- Deduplicação por event_id, inclusive duplicatas na mesma página. Primeiro carregamento, fonte não atual e recuperação após erro estabelecem baseline silencioso até alcançar a última página. Somente eventos novos recebidos após baseline atual geram aviso; não se notifica apenas uma mudança de cor.
- Avisos visuais sempre ativos. Som e vibração exigem ativação individual explícita. Nenhuma preferência é persistida. Compatibilidade e entrega física não são garantidas.

## Semântica da tela

Comunicação, estado da execução e avaliação têm campos separados. Waiting/404 de telemetria significam espera; stale ou consulta antiga significam dados desatualizados; finished é histórico; indeterminate e projeção pessoal not_evaluable são não avaliáveis. Fonte indisponível, offline, erro de contrato, 401, 403 e 404 de recurso têm mensagens próprias. Verde informa ausência de intrusão/alerta indicado pelo algoritmo e nunca segurança garantida.

A fonte é explicitamente Simulação, Vídeo gravado ou câmera prevista no contrato sem integração validada. Tempos relativos à fonte são segundos. Datas absolutas são exibidas em America/Sao_Paulo e identificadas como Brasília. Métricas têm unidades/contexto e só aparecem após publicação; ausência não equivale a zero.

Clipes são obtidos por fetch autenticado, com autorização existente, e apresentados como Blob temporário. O URL é revogado ao fechar/trocar run/sair. Um 404 é indicado como pendente ou não encontrado. Erro de mídia exibe mensagem e mantém download autorizado para player compatível. Não há transcodificação, alteração do codec do motor ou exposição de caminho local.

## Reproduzir os testes visuais

Após `npm run build`, em `frontend`:

```powershell
node --conditions=react-server --import tsx tests/ui-demo.ts
```

O ambiente de fixtures em `http://localhost:3150` usa Next compilado real e backend/Redis explicitamente SIMULADOS. Cria senhas aleatórias somente em `.env.ui-test-credentials.json`, privado e ignorado. Não imprima esse arquivo nem o inclua em capturas. As contas são sup, worker3 e worker7; não são contas operacionais. O arquivo é removido ao encerrar.

Controle determinístico: `reports/etapa5-local/fixture/control.json`, por exemplo `{"state":"stale","events":12}`. Estados: receiving, waiting, stale, finished, indeterminate, green, no-telemetry, offline, missing, error, denied e expired. events aceita até 150; delay_ms permite exercitar troca de run com consulta pendente. Não é configuração da aplicação de produção. Escreva `reports/etapa5-local/fixture/stop` para encerrar e limpar; remova somente esse sinalizador antes de uma nova execução. Para o teste de codec, `clip_fixture:true` serve o artefato público fixo `fixture/codec-fixture.mp4` pelo backend simulado, sem aceitar caminho arbitrário.

## Integração real sintética

Siga `../reports/etapa4-associacao/TESTE_SINTETICO_AUTOMATICO.md`, criando diretório novo e a entrada finita de 120 s. Com API isolada 8014, Redis real privado, build válido e nenhum motor concorrente, execute o harness com argumento adicional `--ui`:

```powershell
node --conditions=react-server --import tsx tests/synthetic-auto-integration.ts DIRETORIO_ABSOLUTO_NOVO --ui
```

O diretório precisa estar sob reports/etapa4-associacao, com media/sintetico.mp4 preparado. Não reutilize diretório já iniciado, run, IDs, credenciais ou bindings. É permitido reutilizar a entrada sintética finita autorizada, com proveniência explícita; o motor a percorre uma única vez. Não há confirmação por run nesse cenário de teste por cor. Isso não autoriza associação automática de pessoas reais.

Após as verificações HTTP e reinício do Next, `ui-ready.json` indica uma janela de 100 s em http://localhost:3146. As senhas ficam apenas em `.env.ui-auto-credentials.json`: proprietário com controle e grupo local CodexSandboxUsers somente com leitura, para o teste visual solicitado; o arquivo é ignorado e removido ao finalizar. Esse modo Windows pressupõe PowerShell 7 e esse grupo já existente, sem criar grupo ou alterar permissões do sistema. Aplique/verifique o acesso antes da run se usar outro ambiente. Não exponha essas senhas em relatório, URL ou captura.

Realize login/logout pelos formulários e grave evidências sem segredos. O marcador `ui-complete.json` só deve ser gravado após comprovar a conclusão visual, durante a janela. Na execução entregue, o marcador ficou ausente porque a última tentativa de logout ultrapassou o limite; `real-browser-checks.json` registra os fluxos efetivamente observados. O encerramento do Next, destruição da configuração efêmera e limpeza Redis invalidam o ambiente de teste. O motor termina naturalmente. Nenhum segredo operacional é alterado e não se cria `.demo-credentials.json`.

## HTTPS ainda pendente

Há um certificado localhost com chave privada no repositório pessoal de certificados do Windows, mas a validação da cadeia retornou UntrustedRoot. Nenhum certificado foi exportado, instalado ou tornado confiável. Não houve bypass de intersticial. Chrome aceitou o cookie Secure em HTTP localhost nos testes normais; isso não comprova HTTPS.

Para concluir: o responsável deve disponibilizar um certificado e chave de localhost cuja cadeia seja confiável no navegador. Configure uma origem HTTPS exata no ambiente efêmero (`VIGIA_APP_ORIGIN=https://localhost:PORTA`) e sirva Next por um terminador TLS local em loopback ou pelo modo HTTPS do Next com os arquivos fornecidos. Preserve os atributos do cookie. Refaça login/logout de supervisor e trabalhadores pela interface, verifique ausência de alerta de certificado e negação após logout. Não use flags de desativação de validação TLS ou cookie inseguro. A configuração privada precisa ser gerada novamente para uma run ativa; arquivos e senhas de execuções anteriores não existem mais.

O CLI instalado confirma estes argumentos para servir a interface com arquivos de certificado fornecidos pelo responsável:

```powershell
# Em um NOVO ambiente efêmero com contas/bindings/Redis configurados e porta livre:
$env:VIGIA_APP_ORIGIN='https://localhost:3150'
node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port 3150 --experimental-https --experimental-https-key 'C:\CERTIFICADOS_PRIVADOS\localhost-key.pem' --experimental-https-cert 'C:\CERTIFICADOS_PRIVADOS\localhost.pem'
```

Os caminhos acima são placeholders, não arquivos existentes. Não execute sem fornecer ambos os arquivos confiáveis; isso evita recorrer à geração automática de certificado. Esse comando substitui o processo Next HTTP da demo, não deve ser executado em paralelo com ele. O harness --ui atual configura origem HTTP e encerra o processo ao final da janela: para a validação HTTPS futura, prepare novamente sua configuração privada efêmera com origem HTTPS, e substitua a inicialização Next correspondente ou adapte o harness ao terminador TLS. Não reaproveite senhas ou grants anteriores. A cadeia confiável e essa execução HTTPS continuam pendentes e não são resultado desta entrega.

Resultado e handoff: `../reports/etapa5-local/RESULTADO.md`. Etapa 6 não iniciada.
