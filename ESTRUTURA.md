# Estrutura organizada do projeto

## Uso rápido
- `iniciar-api.bat` — inicia a API local.
- `iniciar-demo-api.bat` — inicia o motor usando o vídeo sintético ou uma câmera ao vivo.
- `iniciar.bat` — inicia o aplicativo desktop original.
- `app_demo.py` — launcher desktop principal.
- `demo_integrada_v3.py` — entrada principal do motor integrado.

## Pastas principais
- `app/` — API FastAPI, schemas e estado.
- `engine/` — detecção, geometria, risco, calibração e evidências.
- `integration/` — publicação HTTP do motor para a API.
- `bridge/` — ponte auxiliar entre processos ou serviços.
- `web/` — interface web em Vite/TypeScript.
- `tests/` — testes automatizados.
- `scripts/` — validações, benchmarks e simuladores.
- `tools/` — exportação e preparação da interface web.
- `data/` — dados locais e evidências geradas.
- `saida/` — calibrações e resultados de execuções.
- `reports/` — relatórios e benchmarks consolidados.
- `docs/guias/` — guias de operação, API, validação e câmera Wi-Fi.
- `docs/planos/` — planos de entrada e produção.
- `docs/demos/` — montagem da câmera, PDF e atalho de referência.
- `docs/assets/` — imagens de referência.
- `archive/` — registros antigos ou materiais sem uso direto no fluxo atual.

## Arquivos na raiz
Os arquivos principais de inicialização ficaram na raiz de propósito: eles são os atalhos mais usados em demonstrações. O código principal já está separado em módulos nas pastas correspondentes.
