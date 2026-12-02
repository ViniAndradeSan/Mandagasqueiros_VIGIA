# Etapa 1 — Resultado

- Status: PARTIAL. Integração local comprovada; qualidade geométrica e dos alertas ainda não aprovada.
- Data: 29/11/2026, America/Sao_Paulo.
- Referência: communication, b89d3a6b83a3b992ea499a6f34692dc943515baa. Clone inicialmente limpo; nenhum push realizado.
- Ambiente: Windows, Python 3.12.10 em .venv-api e .venv-engine. Python 3.11 recomendado pelo projeto não estava instalado.
- GPU: NVIDIA GeForce RTX 5050, driver 621.24; Torch 2.11.0+cu128, CUDA 12.8, cuda.is_available=True, tensor criado em cuda:0.
- OpenCV 5.1.0, CSRT disponível; Ultralytics 8.4.221. Dependências resolvidas nos arquivos requirements-*-resolved.txt.

## Execução

- Inferência YOLO real sobre vídeo SINTÉTICO gravado, sem câmera ao vivo.
- run_id: 7b10cb8a-255a-48fd-9c8d-629e9caddac7; source_mode=video; camera_id=etapa1-yolo-synthetic.
- Entrada: sintetico(1).mp4, yolo26n.pt, calibração saida/sintetico(1)_calib.json copiada para diretório exclusivo real-synthetic.
- Correspondência documental: resolução 1920x1080, carga 0,6 m, retângulo 4x6 m. A calibração incluída contém lente com distorção, embora a cena seja sintética; acurácia física não comprovada. Nenhuma calibração foi alterada.
- 960 frames; 11,0 FPS médios reportados pelo motor; 3 alertas em 14,1 s, 17,3 s e 29,233 s; 3 entregues, 0 frames substituídos, 0 erros HTTP do publicador.
- API confirmou finished, latest_frame_id=959, alerts_count=3, metrics_available=true.
- Três downloads de clipes validados: 3.615.631, 2.492.278 e 3.134.908 bytes; SHA-256 em api-evidence.json. Clipes preservados em real-synthetic/clipes e data/evidence/{run_id}.

## API e testes

- Uvicorn em 127.0.0.1:8000, um processo, sem reload. Dashboard, /docs, /openapi.json e /api/v1/health retornaram HTTP 200. Verificação HTTP; interface gráfica não inspecionada visualmente.
- .venv-api/Scripts/python.exe -m pytest -q: 33 passed, 1 aviso de depreciação do AnyIO.
- scripts/simulate_api.py: telemetria, alerta idempotente (201, depois 200), métricas e encerramento aprovados. run_id=7e6d8ccf-23ff-4a8f-b0b3-479e3e0eb967. SIMULAÇÃO.
- Sessão de prova sem novos frames passou a stale; evidência em api-evidence.json, run_id=41c1c7da-6962-446a-9295-dc5b68909b94. Mantida aberta para preservar a evidência de stale.
- scripts/benchmark_api.py --count 30: mediana 1,533 ms, P95 1,727 ms. Somente round-trip HTTP localhost com alertas SIMULADOS.
- scripts/smoke_engine_stub.py: baseline e versão corrigida passaram; 38 frames, 1 alerta, métricas e clipe, zero erros. Detecção SIMULADA em vídeo gravado, modo 2D, não valida YOLO/3D.
- avalia_pendulo_gt.py "sintetico_gt(1).json" --sementes 3: benchmark offline sintético reproduziu 168/168 acertos, 44 falsos com ponte de 5,5 m. Não mede o detector YOLO. Aviso Mean of empty slice no estimador antigo.
- git diff --check: sem erros.

## Alterações locais

- .gitignore: excluir .venv-engine.
- requirements-engine.txt: declarar lap>=0.5.12, instalado automaticamente pelo ByteTrack no primeiro ensaio; evita depender dessa instalação durante a demo.
- scripts/smoke_engine_stub.py: --sem-3d explícito, mantendo o comportamento 2D do baseline e restringindo o uso da calibração antiga ao teste controlado.
- reports/etapa1-local: logs, OpenAPI, snapshots, versões resolvidas, dumps, resumo e clipes; capture_api.py permite recapturar o estado antes de reiniciar a API.
- Motor, cálculo de risco e calibrações preservados.

## Comandos de reprodução

Na raiz do clone, inicie a API com:

```powershell
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Crie uma pasta NOVA, copie a calibração correspondente e execute:

```powershell
.\.venv-engine\Scripts\python.exe demo_integrada_v3.py --video "sintetico(1).mp4" --modelo yolo26n.pt --device cuda --reusar-calib --headless --largura-carga 0.6 --saida NOVA_PASTA --dump --api-url http://127.0.0.1:8000 --camera-id etapa1-yolo-synthetic
```

O nome do arquivo copiado deve ser sintetico(1)_calib.json. Não reutilize a pasta desta evidência.

## Limitações e inputs para PromptEtapa2

- Integração funcional local comprovada, mas 11 FPS é inferior aos 30 FPS do vídeo. Uma execução não estabelece desempenho sustentado.
- O gabarito declara janela de evento 13,967–19,567 s. O alerta de 29,233 s está fora dela: candidato a falso positivo, a revisar com imagem/GT e critérios distintos antes de classificar definitivamente. O documento PROFUNDIDADE.md esperava 2 alertas; esta execução produziu 3. Não alterar limiares para esconder a divergência.
- Calibração sintética não comprova acurácia em câmera real. Para ine.mp4 com 3D, refazer calibração conforme README.
- O ambiente contém opencv-python e opencv-contrib-python por dependência do Ultralytics; import e CSRT funcionaram, mas existe sobreposição de pacotes. As versões são registradas para reprodução.
- Ultralytics emite aviso de depreciação de half a cada quadro. Compatibilidade futura exige revisão separada; configuração não alterada nesta etapa.
- Sem validação de precisão/recall do detector, câmera ao vivo, mobile, identidade, autorização, túnel ou internet.
- API usa RAM: api-evidence.json preserva consultas, mas não restaura seu estado após reinício. API permanece somente em localhost para inspeção.
- Próxima etapa: revisar o terceiro alerta e a calibração contra o GT; usar o contrato OpenAPI capturado na integração externa, mantendo as restrições de segurança previstas no agente.

## Fechamento da Etapa 1

Veredito final: **PASS para integração técnica local**, em 29/11/2026, conforme PromptFechamentoEtapa1 autorizado pelo usuário. O PARTIAL acima é o registro histórico da primeira execução. Este fechamento não aprova qualidade geométrica, precisão global ou desempenho em tempo real.

- Auditoria confirmou branch/commit e somente as alterações locais previamente registradas. Motor, limiares, cooldown, GT, calibração e regras de risco preservados. API existente reutilizada em localhost; nenhuma run foi apagada. A tentativa inicial de iniciar outra API encontrou a porta ocupada e encerrou sem afetar o processo existente; não foi uma falha da integração.
- Terceiro alerta classificado **FALSE_POSITIVE**: no quadro 877 a carga está apoiada e parada (GT base 0 m), mas o motor conserva estado suspensa, prumo congelado em 0,594 m e zona ativa. A histerese exige proximidade da posição inicial para desligar: deslocamento estimado 36,78 px >28,50 px. Permanência de A/ID5 em vermelho reconstruída de 847 a 877 (1 s). Imagem original, overlay, GT e telemetria concordam com essa classificação. Não baseada apenas no horário.
- Primeiro alerta: A/ID5, compatível com exposição anotada. Segundo: B/ID12 coexistindo com A/ID5, sem duplicação de identidade/evento; classificado como incompatibilidade de critério de anotação (zona dinâmica com pegada versus proximidade GT<0,9 m). Não declarado TP pelo GT.
- Duas repetições completas: 167507b4-d1e2-434d-95ad-b0c22882088d e e8e60c39-175a-4f2d-9c8f-b9cb69f93ebe. Ambas em CUDA, 960 frames, mesmos quadros 423/519/877 e IDs5/12/5, três clipes HTTP video/mp4 por run, zero erros HTTP, zero frames substituídos, finished e métricas disponíveis.
- FPS: original 11,0; repetição 1 9,6; repetição 2 10,2. Todas abaixo dos 30 FPS do vídeo, sem alegação de tempo real.
- Dashboard e Swagger inspecionados visualmente: seleção real encerrada, alerta de ausência de avaliação atual, métricas e três links corretos; health executado pelo Swagger com HTTP200. Console sem warn/error no período observado. Capturas preservadas.
- Testes finais: 33 passed, aviso de depreciação AnyIO conhecido; git diff --check aprovado.
- Saídas novas em fechamento/: ANALISE_ALERTAS.md, REPETIBILIDADE.md, CHECKLIST_ETAPA1.md, INSPECAO_VISUAL.md, imagens, logs, dumps completos, snapshots API, hashes por clipe e manifest-sha256.json. Scripts auxiliares são apenas coleta/diagnóstico; nenhuma mudança de código de produção neste fechamento.
- Acurácia da calibração e do detector, câmera real/ao vivo, mobile, identidade, internet e segurança externa continuam fora do escopo validado. Sobreposição OpenCV e avisos de depreciação permanecem riscos conhecidos; nada foi reinstalado.
- Ações humanas indispensáveis: nenhuma. Sem push, merge, deploy ou túnel.
- Handoff: **ETAPA_2_LIBERADA**, sem iniciar ou carregar a Etapa 2. Melhorias de qualidade devem tratar apoio após translação e compatibilidade dos critérios GT/zonas em QA próprio, preservando esta evidência.
