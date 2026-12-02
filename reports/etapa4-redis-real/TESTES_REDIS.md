# Testes específicos — Redis REST real

Execução: 30/11/2026. Provedor identificado somente como **Upstash-compatible**. Região não obtida; endpoint e credenciais omitidos. Este teste usa o serviço remoto real, não o modelo Redis dos testes de fixtures.

## Reprodução segura

Na pasta frontend, com .env.local privado já configurado e ignorado pelo Git:

```powershell
node --conditions=react-server --import tsx tests/redis-real-integration.ts preflight
node --conditions=react-server --import tsx tests/redis-real-integration.ts
npm test
npm run typecheck
npm run build
node --conditions=react-server --import tsx tests/redis-real-integration.ts preflight
```

A primeira auditoria deve anteceder qualquer operação remota. O modo preflight não acessa o Redis; verifica ignore, configuração e marcadores privados nos artefatos. Se faltar uma variável Redis ou seu formato for inválido, o teste para com o nome, sem valor. VIGIA_SESSION_SECRET só é gerado localmente se estiver ausente; demais variáveis são preservadas. O carregador Next trata os valores privados, sem incluí-los nos logs.

O modo completo lê o arquivo local, executa as funções reais de frontend/lib/auth-store.ts e usa um wrapper de transporte exclusivamente de teste para prefixar todas as chaves. O wrapper mantém URL, autenticação, comandos e scripts de produção, alterando apenas os nomes das chaves. O prefixo contém UUID aleatório por execução e subnamespaces por cenário. Nada é configurado no código de produção. Os subprocessos relêem o arquivo privado; chaves circulam apenas na memória entre clientes, sem serem gravadas em relatórios.

O teste aceita somente SET, GET, EXPIRE, TTL, DEL e EVAL. Não usa enumeração global, limpeza de banco, comandos administrativos ou painel. Mantém um registro em memória das chaves próprias, inclusive possíveis escritas dos subprocessos antes de iniciá-los. Ao terminar, remove somente chaves encontradas nesse registro e verifica ausência por GET. Não depende de TTL para limpar vínculos sticky sem expiração. Não encerre à força a validação: a limpeza roda no finally; uma interrupção externa do próprio processo não pode garantir execução desse bloco.

## Resultados reais

| Cenário | Operação testada, sem argumentos privados | Resultado |
|---|---|---|
| Ignore/segurança | Arquivos privados ignorados e não rastreados; busca de marcadores | PASS |
| Autenticação e formato REST | SET retorna resultado OK; GET valor esperado/null e respostas escalares esperadas | PASS |
| CRUD temporário | SET, GET, EXPIRE, TTL e DEL no namespace próprio | PASS; TTL básico observado: 60 segundos |
| EVAL individual | Script real de limitLogin; primeiras 5 permitidas, 6ª bloqueada; contador 6 | PASS; janela positiva e até 900 segundos |
| EVAL global | 120 sujeitos distintos permitidos, 121º bloqueado; contador global 121 | PASS; TTL positivo e até 900 segundos |
| Atomicidade funcional | 12 chamadas concorrentes para um sujeito, mesmo script real | PASS; 5 permitidas, 7 negadas, contador final 12 |
| EVAL vínculo | Script real de checkBinding, frames 10→11, invalidação e tentativa posterior | PASS; revogação sticky, sem expiração automática |
| Regressão de frame | Frame 50→49 e tentativa posterior de retornar a 100 | PASS; vínculo continua negado |
| Vínculo em outro processo | Cliente Node separado consulta vínculo já revogado | PASS; 403 assignment_revalidation_required |
| Logout e TTL | revokeToken real grava revogação com EX de 3600; checkRevoked real | PASS; TTL restante observado: 3598 segundos |
| Logout entre processos | A grava, B lê, novo B reiniciado lê, pai também lê | PASS; 401 invalid_session para a mesma referência sintética de token |
| Contador entre processos | A cria contador 1, B observa e incrementa para 2, novo cliente observa 2 | PASS; TTL da janela permanece presente |
| Ausência de credencial | Subprocesso remove somente a própria variável de token em memória | PASS; zero chamadas de rede, 503 auth_store_unavailable |
| Timeout de headers/corpo | Servidor HTTP local descartável, usando o cliente real | PASS; ambos convertidos em 503 auth_store_unavailable |
| Redirect | Resposta local 302 com destino monitorado | PASS; destino nunca recebeu requisição |
| Limite de resposta | Resposta local de 4097 bytes | PASS; 503 auth_store_unavailable |
| Erro REST/HTTP | Objeto error e HTTP 401 sintéticos locais | PASS; 503 auth_store_unavailable, sem mensagem externa |
| Limpeza | Registro de 132 chaves próprias; GET após remoção | PASS; nenhuma chave registrada permaneceu |

Os cenários de transporte adverso usam servidores locais e token sintético em processo dedicado de validação; não adulteram a credencial real nem o arquivo. A checagem de credencial ausente usa subprocesso separado. As verificações de armazenamento, EVAL, TTL e compartilhamento usam o Redis remoto real. Nenhuma sessão de login real foi criada, nem run/grant fictício configurado contra esse Redis.

## Aplicação e evidências

- npm test: 53/53 testes locais aprovados. Inclui fixtures de login preexistentes e regressões Etapa 3; isso não é login de operação contra o serviço real.
- npm run typecheck e npm run build: logs próprios nesta pasta.
- redis-results.json: dez grupos de checagens, estado PASS e limpeza verificada.
- redis-integration.log: somente status, contagens e ausência de marcadores, sem respostas privadas.
- preflight.log e secret-scan-final.json: busca exata de marcadores privados sem registrar seus valores.
- integrity-check.json: preservação de produção, backend, motor e relatórios anteriores.
- manifest-sha256.json: hashes somente de código/documentação/evidências não secretos; exclui arquivos privados e o próprio manifesto.

O script não imprime stacks ou mensagens brutas de fetch/Redis; falhas são convertidas em códigos fixos e operação sanitizada. Um erro de capacidade do provedor interrompe a validação sem alterar produção. A janela de 900 segundos e a revogação de uma hora foram verificadas por TTL, sem esperar sua duração completa. Reiniciar clientes valida armazenamento remoto compartilhado; não testa indisponibilidade catastrófica, recuperação de backup, noeviction ou perda do provedor.
