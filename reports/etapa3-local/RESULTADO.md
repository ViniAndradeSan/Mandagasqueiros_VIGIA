# Etapa 3 — Camada server-side

- Status: **PARTIAL**. Implementação e validação local aprovadas; handoff da Etapa 2, provedor real de login e configuração HTTPS externa não disponíveis. Não declarar integração pública ou autenticação de usuários reais concluída.
- Referência: communication, b89d3a6b83a3b992ea499a6f34692dc943515baa. Auditoria confirmou somente os diffs anteriores da Etapa 1 e evidências locais; não existia frontend/package.json. Criado frontend Next.js mínimo conforme autorização do PromptEtapa3.
- Data: 29/11/2026, America/Sao_Paulo. Node 24.15.0, npm 11.12.1, Next.js 16.4.6, React 19.3.1, TypeScript 7.0.2; versões exatas no package.json e lockfile. Nenhuma reinstalação Python/CUDA/OpenCV.

## Estrutura e rotas

frontend/app/api/vigia/{runs,status,telemetry,alerts,metrics}/route.ts e clips/[eventId]/route.ts. Runtime Node, dinâmicas, GET somente. HEAD, POST, PUT, PATCH, DELETE e OPTIONS retornam 405. Sem proxy catch-all, destinos ou métodos arbitrários. Página mínima apenas para testar sessão, sem novo dashboard operacional.

frontend/lib: auth.ts (sessão/grants), handlers.ts (autorização/projeções), contracts.ts (schemas explícitos), upstream.ts (cliente server-only), clip.ts (stream/Range), errors.ts (falhas controladas/cabeçalhos). Todos os módulos privados têm import server-only; não há credencial pública ou rota de emissão de sessão.

## Variáveis exigidas — somente nomes

- VIGIA_BACKEND_URL
- VIGIA_TUNNEL_USER
- VIGIA_TUNNEL_PASSWORD
- VIGIA_SESSION_SECRET
- VIGIA_ASSIGNMENTS_JSON
- VIGIA_ALLOW_LOCAL_HTTP (opcional, apenas loopback local)

As variáveis reais não foram fornecidas nem gravadas. .env.example tem valores vazios; .env.local ignorado. O teste HTTP criou valores efêmeros em memória para Basic/HMAC, sem credenciais do usuário. A FastAPI localhost não implementa Basic; portanto esse ensaio valida o envio server-to-server e o funcionamento do cliente, não a política de autenticação de um túnel externo.

## Sessão e autorização

Cookie __Host-vigia-session assinado, expiração até 1h, HttpOnly, Secure, SameSite=Strict, Path=/. Grants atuais definidos no servidor por subject, papel, run_id, camera_id e track_id. Sem banco global em memória, login falso, senha padrão ou segredo em query. Adaptador issueSessionCookie é server-only e deve ser conectado exclusivamente após autenticação real; não é endpoint/Server Action.

Ausência, falsificação, expiração, duplicidade de cookie ou configuração inválida negam acesso. Run fora dos grants, câmera divergente e acesso worker a métricas/clipes são negados. Autorização ocorre antes do upstream; depois os metadados reais validam a câmera/run e o evento.

Worker: eventos somente do track atribuído, IDs alheios removidos, sem caminho de clipe, sinais de agrupamento, escala, métricas globais ou contagem total de alertas. Telemetria projetada em frame/tempo/estado e avaliação pessoal mínima; finished/stale/perda/ID não avaliável não implicam segurança. Supervisor permanece limitado às runs/câmeras configuradas. Clipes restritos ao supervisor por conterem imagens de terceiros.

Paginação: nextOffset=offset+raw.length e hasMore por página bruta, inclusive quando items filtrado é vazio. O cursor bruto permite inferir avanço agregado, como exige o contrato; não é contagem pessoal nem confirmação de ausência de risco.

## Cliente e clipes

Allowlist GET/recursos/query; URL fixa HTTPS com /api/v1; loopback HTTP só por opt-in explícito para o ensaio local. Timeout JSON 4s incluindo corpo, cache no-store, redirect error, Content-Type JSON e schemas obrigatórios, limite 2 MiB. Erros fixos sem repassar HTML, detalhes internos ou segredos. Cache-Control private,no-store, Vary Cookie, nosniff.

Clipes com evento/run/escopo verificados antes do binário, streaming com backpressure/cancelamento, timeout total 15s, máximo 256 MiB por resposta. Valida video/mp4, comprimento e intervalos; supports 200,206,416, intervalos único delimitado/aberto/sufixo. Multipart inválido:400. Corpo truncado: erro do stream. 404 transitório: retryable=true, Retry-After:2, sem cache.

Divergência real encontrada: Starlette responde 416 com Content-Range */N (sem bytes). O proxy inicialmente rejeitou com 502; foi implementada normalização restrita para bytes */N, com teste de regressão. Nenhuma alteração no backend. Upstream que ignora Range ou retorna Content-Range inconsistente continua rejeitado.

## Testes e resultados

| Verificação | Resultado | Evidência |
|---|---|---|
| npm test | 24/24 aprovados | tests.log |
| npm run build | PASS, seis rotas dinâmicas | build.log |
| npm run typecheck | PASS | typecheck.log |
| Integração Next compilado → FastAPI real local | 24 verificações HTTP aprovadas | http-integration.json/log |
| GET autorizado/negado, trabalhador/supervisor, UUID/query manipulada, POST/HEAD e catch-all | PASS | testes + integração HTTP |
| HTML/schema inválido, corpo grande, configuração ausente, upstream 404/401, cookie falso/expirado | PASS, fixtures identificados | security.test.ts |
| Timeout real antes dos headers e corpo JSON travado | PASS, aproximadamente 4s por caso | tests.log |
| Redirecionamento real | PASS, destino de redirect não recebeu chamada | tests.log |
| Clipes reais 200,206 delimitado/sufixo/aberto,416 | PASS, bytes iguais à origem | http-integration.json |
| 404 transitório e stream truncado | PASS, fixture controlado | security.test.ts |
| npm audit | 0 vulnerabilidades informadas nesta execução | npm-audit.json |
| git diff --check | PASS | verificação final |

Integração real usou run e8e60c39-175a-4f2d-9c8f-b9cb69f93ebe, inferência YOLO real em vídeo sintético preservada da Etapa 1. Somente consultas; nenhuma run/métrica/evidência foi alterada. Tests usam subjects de fixture, não trabalhadores reais. Os primeiros builds identificaram tipos de route handlers e formato ESM do harness; foram corrigidos e os resultados acima correspondem à versão final.

## Ausência de segredos no cliente

O harness comparou HTML e 26 arquivos estáticos .next/static contra marcadores privados efêmeros (usuário, senha, chave HMAC, Basic codificado, base localhost e identificadores exclusivos do módulo server-only): zero ocorrências. Prova limitada ao build/casos testados; não é auditoria universal. Nenhum segredo real foi usado.

No navegador local: botão Verificar sessão chama apenas /api/vigia/runs, mostra Sessão necessária; navegação direta à rota mostra {error:session_required}. Assets observados são relativos /_next/static; console sem warn/error capturados. Screenshot browser-no-session.png, browser-assets.json e browser-api-response.txt. A API de navegador disponível não expõe captura completa de pacotes/headers; não se afirma inspeção completa de tráfego autenticado no browser. O tráfego autenticado e headers privados foram testados por HTTP no harness e no fetch mock, e o cliente contém apenas a requisição relativa same-origin.

## Pendências

1. Obter/revalidar o handoff da Etapa 2: base HTTPS e autenticação externa protegida, restrição de escrita e ambiente de destino. Não houve túnel, Vercel, deploy ou mudança de permissões.
2. Integrar provedor real de autenticação à emissão confiável do cookie, associações por run e fluxo de renovação/revogação. Hoje há fronteira provisória explícita e verificável; nenhum usuário pode se autenticar pela página mínima.
3. Confirmar streaming/reprodução e limites do ambiente publicado; não testados celular, rede externa, playback em todos os navegadores ou grandes arquivos. HTTP local e assinatura/bytes foram validados.
4. Manter os limites e falso positivo documentados na Etapa 1; esta camada não altera o cálculo de risco nem valida identificação individual.

## Inputs para PromptEtapa4

- Rotas/projeções documentadas em frontend/README.md, schemas e paginação {items,nextOffset,hasMore}.
- Adaptador server-only de sessão e configuração de grants por subject (provisórios, sem login público).
- Estados pessoais critical/not_evaluable/no_personal_alert_confirmed; ausência de alerta não confirma segurança.
- Erros controlados 400/401/403/404/405/502/503/504 e 416 para clipe.
- Limites explícitos de corpo/timeout/streaming e clipes apenas para supervisor.
- Evidências locais, package-lock e manifesto. Nenhuma publicação ou push realizado. Etapa 4 não foi iniciada.

## Atualização após auditoria retrospectiva e correção de If-Range

O contrato da Etapa2 foi congelado e a auditoria identificou C1: perda de If-Range no proxy. Após autorização explícita da opção A, o conflito foi corrigido apenas em handlers.ts,upstream.ts,clip.ts e testes/documentação relacionados. As evidências anteriores permanecem intactas; o manifesto original representa a versão histórica e não deve ser interpretado como hash da implementação corrigida.

Agora a camada valida a condição por gramática restrita e preserva206 para representação correspondente e200 completo para validador divergente. Não houve alteração no backend,motor,autenticação,grants,allowlist,destino,timeouts ou limites. 404/416 permanecem tratados. Validadores ETag/Last-Modified da resposta são expostos somente por allowlist e após validação.

Resultado atual: **ETAPA_3_VALIDADA em compatibilidade contratual e integração local**, com34testes frontend,33backend,33verificaçõesHTTP,build/typecheck aprovados. Os quatro cenários condicionais reais tiveram status e bytes iguais ao backend. Relatório e hashes atuais em reports/etapa2-retrospectiva/correcao-if-range/.

O PARTIAL histórico desta entrega integrada continua explicável por login real e proteção externa ainda pendentes; a correção não os implementa nem exige publicar serviços. Etapa4 não iniciada; sem push/deploy/túnel.
