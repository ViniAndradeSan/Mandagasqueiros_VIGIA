# V.I.G.I.A. — integração server-side e login de demonstração (Etapas 3–4)

Estado atual: Etapa 3 validada localmente; Redis REST real da Etapa 4 validado em 30/11/2026, incluindo Lua, TTL e estado compartilhado entre processos. Associação física supervisionada e navegador em HTTPS externo continuam pendentes. Veja [ETAPA4.md](ETAPA4.md) e o fechamento em reports/etapa4-redis-real. As evidências anteriores continuam históricas e não comprovam deploy externo.

Next.js App Router mínimo, Node runtime, rotas GET específicas. Criado porque não havia frontend neste commit. Não é um dashboard operacional completo. O handoff da Etapa 2 não estava disponível: o contrato local foi confirmado no backend b89d3a6, OpenAPI e schemas atuais. Nenhuma proteção externa, túnel ou deploy foi implementado/validado nesta etapa.

## Executar e verificar

Requer Node compatível com o lockfile (validado em Node 24.15.0/npm 11.12.1 no Windows). Na pasta frontend:

```powershell
npm ci
npm test
npm run build
npm run typecheck
npm run start -- --port 3100
```

O comando start/dev restringe o bind a 127.0.0.1. As versões exatas estão em package.json/package-lock.json; não é necessário reinstalar Python/CUDA. O build não exige segredos. .env.local e demais .env* estão ignorados, exceto .env.example vazio.

O teste opcional de integração real exige a FastAPI local em 127.0.0.1:8000 com uma run de vídeo encerrada e clipes, build concluído e porta 3100 livre:

```powershell
node --conditions=react-server --import tsx tests/http-integration.ts
```

Ele inicia e encerra seu próprio Next.js, gera credenciais efêmeras em memória, faz somente leituras da FastAPI, compara o download binário com o original e grava evidências em reports/etapa3-local. Não imprime credenciais, cria contas ou altera runs. Os testes unitários identificam explicitamente os fixtures; a integração HTTP usa os dados reais de inferência em vídeo sintético da Etapa 1.

## Configuração privada

| Nome | Regra |
|---|---|
| VIGIA_BACKEND_URL | Base HTTPS fixa terminando /api/v1, sem usuário, senha, query ou fragmento |
| VIGIA_TUNNEL_USER | Usuário Basic exclusivo do servidor; não é authtoken do túnel |
| VIGIA_TUNNEL_PASSWORD | Senha Basic do backend protegido, exclusivamente no servidor |
| VIGIA_SESSION_SECRET | Chave independente, aleatória, mínimo 32 bytes; rotação invalida sessões |
| VIGIA_ASSIGNMENTS_JSON | Associações estáticas por sujeito autenticado, papel e run/câmera/track |
| VIGIA_ALLOW_LOCAL_HTTP | Opcional: 1 permite HTTP apenas em loopback para desenvolvimento/teste |

Nenhuma variável pública é usada. Não coloque valores no chat, logs ou cliente. Na Vercel, loopback não aponta ao PC do operador; é necessária a URL protegida validada na Etapa 2. Configuração incompleta causa 503 controlado após autenticação; sem cookie, 401 é retornado antes do upstream.

Formato de VIGIA_ASSIGNMENTS_JSON (metavariáveis abaixo precisam ser substituídas localmente):

```json
{
  "SUBJECT_DO_PROVEDOR": {
    "role": "supervisor",
    "grants": [{"run_id": "UUID_DA_RUN", "camera_id": "CAMERA_DA_RUN"}]
  },
  "OUTRO_SUBJECT_DO_PROVEDOR": {
    "role": "worker",
    "grants": [{"run_id": "UUID_DA_RUN", "camera_id": "CAMERA_DA_RUN", "track_id": 3}]
  }
}
```

O servidor rejeita papéis inválidos, grants duplicados para a mesma run e trabalhador sem track_id. Não aceita papel, câmera ou track_id vindos da query/header do navegador. Configuração é estática, não um objeto global mutável usado como banco. Em perda/troca de tracking ou nova run, um responsável deve rever a associação; um track não identifica uma pessoa fisicamente.

## Autenticação atual (Etapa 4)

lib/auth.ts verifica HMAC-SHA256, emissor, iat, exp (máximo 1h), subject e associações atuais. Cookie __Host-vigia-session, HttpOnly, Secure, SameSite=Strict, Path=/, sem Domain. As rotas POST /api/auth/login e /api/auth/logout e GET /api/auth/session implementam autenticação fictícia de demonstração. Não há senha padrão, cadastro público, Server Action ou bypass de teste na aplicação.

issueSessionCookie(subject) é server-only: o login chama essa função SOMENTE após verificar a senha com scrypt. Nunca chamá-la diretamente com um subject arbitrário enviado pelo cliente. O provisionador local cria três contas fictícias com senhas aleatórias e salt individual; não existe provedor corporativo integrado nem conta de pessoa real provisionada nesta entrega.

Permissões são verificadas dentro de cada handler (não dependem de middleware). O token assina subject, tempos, nonce e revisão opaca; papéis/grants são relidos da configuração privada. Mudanças da associação ou dos hashes invalidam sessões da demo. Redis REST persistente guarda limitações de tentativas, logout e revogação de vínculo. Sua indisponibilidade bloqueia login e leituras autenticadas da demo. O adaptador anterior permanece disponível para um provedor confiável quando a demo está desabilitada; não existe rota pública para emitir esses tokens legados.

## Contrato do frontend

Todas as rotas abaixo são same-origin, GET, com Cache-Control: private, no-store e Vary: Cookie; métodos de escrita, HEAD e OPTIONS retornam 405. Não há catch-all, host, path ou método controlável pelo navegador.

| Rota | Query | Resultado / escopo |
|---|---|---|
| /api/vigia/runs | Nenhuma | Somente runs/câmeras autorizadas existentes |
| /api/vigia/status | run_id UUID | Supervisor: status validado; trabalhador: sem contagem global/indicador de métricas |
| /api/vigia/telemetry | run_id UUID | Supervisor: telemetria validada; trabalhador: frame/tempo/estado e avaliação pessoal mínima |
| /api/vigia/alerts | run_id, offset>=0, limit 1..100 | {items,nextOffset,hasMore}; somente eventos permitidos |
| /api/vigia/metrics | run_id UUID | Supervisor; sem nomes de arquivos do operador. Worker: 403 |
| /api/vigia/clips/[eventId] | run_id UUID | Supervisor, run e evento verificados antes de consultar binário. Worker: 403 |

UUIDs são normalizados para minúsculas. Chaves desconhecidas/duplicadas e paginação inválida são rejeitadas antes do upstream. Offset limitado a 1 milhão. A câmera é conferida contra os metadados reais para evitar associação antiga. Responses são validadas por Zod e campos desconhecidos removidos. Alertas de outra run ou eventos incompatíveis geram 502, não são encaminhados silenciosamente.

Worker recebe apenas seu track_id em cada alerta e não recebe caminhos de clipe, sinais de agrupamento, escala ou IDs de terceiros. nextOffset = offset + tamanho da página BRUTA, inclusive página filtrada vazia; hasMore depende do tamanho bruto, não de items. Isso permite percorrer as páginas, mas revela avanço agregado do cursor, não uma contagem pessoal. Worker deve seguir hasMore e não alerts_count global.

Avaliação pessoal: critical somente com dados atuais e ID rastreado/avaliável; demais casos são not_evaluable ou no_personal_alert_confirmed. Nenhum deles confirma segurança. Finished, stale, carga perdida e ID ausente/não avaliado não produzem indicação pessoal positiva. Não foi construída nova identificação de trabalhador.

## Cliente HTTP e clipes

lib/upstream.ts tem allowlist de recursos/queries, Basic criado somente no servidor, timeout de 4s para JSON (incluindo corpo), redirect:error e cache:no-store. JSON máximo 2 MiB, Content-Type application/json obrigatório, schema obrigatório. Não encaminha headers, cookies, URL ou Authorization recebidos do cliente. Erros são códigos fixos sem mensagens upstream/segredos.

Clipes: timeout total 15s por requisição, máximo 256 MiB por resposta, streaming com backpressure e cancelamento. Valida video/mp4, Content-Length, Content-Range, tamanho/limites e correspondência com Range. Content-Disposition usa nome fixo. Não repassa cookies/Location/headers arbitrários do upstream. ETag forte e Last-Modified são devolvidos somente após validação restrita, permitindo requisições condicionais posteriores.

Suporta um intervalo bytes=start-end, start- e -suffix. Multipart e intervalos inválidos são 400. Upstream que ignora Range INCONDICIONAL, retorna 206 incoerente ou HTML gera 502. 416 com Content-Range validado é devolvido; o Starlette testado emite a forma legada */N, normalizada de modo restrito para bytes */N. Há teste de regressão e teste HTTP real. Se o corpo truncar depois dos headers, o stream falha; o status já enviado não pode ser substituído por JSON. 404 de clipe pode ser transitório: {error:clip_unavailable,retryable:true}, Retry-After:2, sempre no-store; não assumir disponibilidade só pelo registro de alerta.

If-Range é validado antes de qualquer consulta upstream do clipe, após sessão/escopo. Aceita somente um ETag forte ASCII entre aspas, com até128 caracteres opacos, ou data IMF-fixdate canônica GMT, com calendário e dia da semana coerentes. Tags fracas W/, listas, controles, valores vazios, datas inválidas/obsoletas e formatos não suportados retornam400 invalid_if_range. Essa é uma restrição deliberada do adaptador, não uma afirmação de que todos esses formatos são inválidos em todo HTTP.

A condição válida é encaminhada somente ao recurso fixo clip e somente junto de Range; sem Range, ela é ignorada. Com validador correspondente, preserva206 e valida o ETag/Last-Modified da resposta e o Content-Range. Com validador divergente, preserva o200 completo retornado pelo backend, ainda sujeito a todos os limites/validações de mídia. Nenhum header arbitrário é encaminhado. As regras seguem a semântica de If-Range da [RFC9110, seção13.1.5](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.5).

Para executar a integração sem sobrescrever as evidências anteriores ou reutilizar uma porta ocupada, o harness de teste aceita VIGIA_TEST_REPORT_DIR e VIGIA_TEST_PORT. São opções apenas de teste; não são variáveis de autorização nem configuração pública da aplicação. A prova da correção está em reports/etapa2-retrospectiva/correcao-if-range:34testes frontend,33testes backend,33verificações HTTP,build/typecheck aprovados. Não usar as chaves efêmeras do teste para autenticar usuários reais.

Clipes continuam a conter outras pessoas: a política desta etapa os restringe ao supervisor. Nenhuma alegação de reprodução em celular, estabilidade industrial ou latência externa.

## Referências e evidências

Baseado em Route Handlers e autenticação da documentação oficial:
- https://nextjs.org/docs/app/getting-started/route-handlers
- https://nextjs.org/docs/app/guides/authentication

Resultados, logs de build/testes, verificação HTTP, capturas e inspeção do bundle em reports/etapa3-local. Sem deploy, túnel, mudanças de permissões, push ou merge. A próxima etapa recebe rotas e projeções prontas para o consumidor, mas precisa integrar autenticação real e o handoff externo ausente da Etapa 2.
