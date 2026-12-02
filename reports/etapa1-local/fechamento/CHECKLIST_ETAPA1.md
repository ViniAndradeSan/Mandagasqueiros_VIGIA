# Critérios originais e fechamento da Etapa 1

Referência inicial confirmada: communication @ b89d3a6b83a3b992ea499a6f34692dc943515baa. Auditoria confirmou apenas os três diffs previamente documentados (.gitignore, lap, smoke 2D) e reports/etapa1-local não rastreado. Nenhuma alteração inesperada no motor. Mais de 565 GB livres antes das repetições. Processo existente Uvicorn somente em 127.0.0.1:8000; nenhuma execução do motor ativa antes da primeira repetição.

| Critério original | Estado após auditoria | Evidência / limite |
|---|---|---|
| Ambientes separados API/motor | PASS | .venv-api e .venv-engine; versões resolvidas preservadas |
| Driver, Torch, CUDA, GPU e tensor | PASS | environment.log original e repetitions.log com tensor cuda:0 |
| OpenCV contrib/tracker | PASS | OpenCV 5.1.0, CSRT disponível; smoke anterior aprovado |
| FastAPI local, processo único, sem reload | PASS | Processo existente 21500 na porta 8000; comando Uvicorn confirmado; tentativa redundante encerrou por porta ocupada sem afetar a API |
| Dashboard, Swagger, health e OpenAPI | PASS | Screenshots, health executado pela UI com 200, original openapi.json |
| Suíte, simulador, benchmark e smoke | PASS | Logs originais e pytest-final.log: 33 passed; simulador/stub explicitamente simulados |
| Vídeo/pesos/calibração e pasta exclusiva | PASS / LIMITAÇÃO ACEITA | Modelo real, sintético 1920x1080, calibração correspondente idêntica por SHA-256; compatibilidade operacional observada, acurácia física não aprovada |
| CUDA, FPS e publicador no motor real | PASS | engine-real.log e logs das novas execuções; abaixo de 30 FPS é limitação aceita |
| Run, telemetria, status, alertas/clipes e métricas | PASS | api-evidence original; verification.json por repetição |
| Encerramento íntegro e preservação | PASS | Run original finished, frame 959, métricas e três clipes; novas runs verificadas individualmente |
| Classificar terceiro alerta | PASS | FALSE_POSITIVE; ANALISE_ALERTAS.md, GT, dumps, replay temporal e imagens |
| Repetibilidade mínima de duas execuções | PENDENTE na auditoria | Resultado final em REPETIBILIDADE.md e verification.json de cada run |
| Qualidade geométrica / precisão global | LIMITAÇÃO ACEITA | Fora do aceite de integração; falso positivo conhecido e critério GT diferente da zona dinâmica |
| Python 3.11 | LIMITAÇÃO ACEITA | 3.12.10 com compatibilidade observada; nenhuma reinstalação |
| Sobreposição OpenCV e avisos half/AnyIO | LIMITAÇÃO ACEITA | Ambiente funcional; versões registradas; sem mudança oportunista |

A coluna de auditoria preserva o estado antes das duas repetições. O veredito final e a atualização desse item estão ao fim deste arquivo.

## Veredito final

- Repetibilidade mínima: PASS. Duas execuções completas, 960 frames cada, mesmos três disparos, três clipes recuperáveis por run, finished e métricas disponíveis. Detalhes em REPETIBILIDADE.md, repetitions.json e comparison.json.
- Suíte final: PASS, 33 testes. Git diff --check sem erro.
- Terceiro alerta: FALSE_POSITIVE reproduzível, classificado por GT, imagens, profundidade, tracking e replay de permanência. Limitação registrada, sem alteração do motor.
- Inspeção visual: PASS, dashboard e Swagger funcionais, sem mensagens warn/error observadas; ver INSPECAO_VISUAL.md e capturas.
- Escopo técnico da Etapa 1: PASS, conforme regra de fechamento que permite falso positivo documentado e desempenho inferior ao tempo real. Não aprova qualidade geométrica/precisão.
- Nenhum bloqueio indispensável; nenhuma ação humana necessária para fechar esta etapa.
- ETAPA_2_LIBERADA apenas como handoff de prontidão. Etapa 2 não foi carregada nem iniciada.
