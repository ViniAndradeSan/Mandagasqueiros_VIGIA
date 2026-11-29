# V.I.G.I.A. — MVP de comunicação e monitoramento local

Python 3.11 recomendado para API. Motor e API em processos/ambientes independentes. O motor original foi dividido em módulos; o launcher `app_demo.py` e seu instalador continuam compatíveis. Esta versão é um protótipo auxiliar, não sistema de segurança certificado.

## Executar no Windows

Na raiz do projeto, terminal 1:

```powershell
py -3.11 -m venv .venv-api
.\.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Ou `iniciar-api.bat`. Não usar `--reload` nem múltiplos workers durante a demo. Abra http://127.0.0.1:8000 (monitor) e http://127.0.0.1:8000/docs (Swagger).

Terminal 2 (Python do motor, com Ultralytics, OpenCV contrib, Shapely e NumPy instalados; use o instalador original para CUDA quando necessário):

```powershell
python -m pip install -r requirements-engine.txt
.\iniciar-demo-api.bat
```

O script copia a calibração original de `ine.mp4` para `saida/demo-api` e roda com o modelo `yolo26n.pt` incluído, sem sobrescrever os resultados antigos. Use `Q` para finalizar; `--headless` é opcional e exige calibração salva. A API recebe o último frame, eventos críticos e resumo. O clipe é publicado após o escritor fechar. Para o launcher original, use:

```powershell
$env:VIGIA_API_URL = 'http://127.0.0.1:8000'
python app_demo.py
```

Selecione o vídeo local e o modelo correto no launcher (config original pode conter caminhos de outro PC). Para rodar o motor sem API, remova `VIGIA_API_URL` ou não passe `--api-url`.

## Celular em rede local (somente rede confiável)

Inicie Uvicorn com `--host 0.0.0.0 --port 8000`. Descubra o IPv4 do computador (`ipconfig`) e abra `http://IP_DO_PC:8000` no navegador do celular conectado à mesma rede. Firewall deve permitir o acesso. O dashboard usa REST polling; o botão de vibração é opcional e depende do suporte do dispositivo/navegador, permissões e página ativa. Não há push em segundo plano, identificação de trabalhador, integração MQTT ou garantia de entrega pessoal. A API não tem autenticação/HTTPS; não exponha à internet nem à rede industrial de produção. Motor e API precisam compartilhar `VIGIA_EVIDENCE_ROOT` (padrão: `data/evidence` no repositório), portanto são destinados ao mesmo computador nesta versão.

## API

Prefixo `/api/v1`. 13 endpoints de API (mais dashboard `/` e documentação). Contratos em `app/schemas/` e OpenAPI em `/openapi.json`.

| Método | Rota |
|---|---|
| GET | /health |
| POST, GET | /runs |
| POST | /runs/{run_id}/finish |
| GET | /status?run_id=... |
| POST | /telemetry |
| GET | /telemetry/latest?run_id=... |
| POST, GET | /alerts (GET exige run_id; offset/limit opcionais) |
| GET | /alerts/{event_id}?run_id=... |
| GET | /alerts/{event_id}/clip?run_id=... |
| POST, GET | /metrics (GET exige run_id) |

Exemplos em `examples/`: enviar `{"run_id":"...","frame":...}`, `{"run_id":"...","event":...}` ou `{"run_id":"...","metrics":...}`. Crie execução com `POST /runs` e `{"camera_id":"camera-01","source_mode":"video"}`.

## Validação

```powershell
.\.venv-api\Scripts\python.exe -m pytest -q
.\.venv-api\Scripts\python.exe scripts\simulate_api.py
.\.venv-api\Scripts\python.exe scripts\benchmark_api.py --count 30
```

Teste controlado adicional, em terminal do motor com API ligada: `python scripts/smoke_engine_stub.py` (usa vídeo real e detecções simuladas; não valida o modelo). As medições do benchmark são round-trip HTTP, não latência da inferência nem vibração. Ver `VALIDACAO.md`.

## Limites

- Estado da API em RAM, 32 execuções e 1.000 eventos por execução; reiniciar perde registros. Clipes copiados ficam no disco, mas não são recuperáveis pela API após reinício sem os registros. Não há persistência nem rotação automática.
- Um processo Uvicorn e um motor por diretório de saída; para execuções simultâneas, configure pastas `--saida` distintas para evitar sobrescrita. Não se certificou multi-câmera.
- Publicador em thread: telemetria coalescida (último frame), fila de 128 eventos/clipes, tentativas limitadas e espera de fechamento limitada. Falhas e saturação são registradas no terminal; os arquivos locais são a referência para conferência, não há garantia de entrega, replay automático ou reconexão após falha de criação da sessão. Inicie a API antes do motor. O evento é copiado no momento do disparo, enquanto a evidência local pode agregar pessoas de eventos subsequentes no mesmo clipe.
- Estado `stale` após 5 s sem novo frame; é um parâmetro demonstrativo. O dashboard diferencia dados encerrados, desatualizados e indeterminados de uma avaliação atual. O vídeo pode ser gravado, não transmissão ao vivo.
- A API não altera o cálculo do risco, o tempo de exposição ou o cooldown do motor. Corrigida a representação visual de pessoas quando a carga é perdida (cinza, não verde). Corrigida formatação do horizonte ausente; modelo CLI padrão é o arquivo incluído.
- O alerta individual não está implementado: ByteTrack IDs são de rastreamento, não de pessoas identificadas. A vibração é geral para a execução selecionada. Não substitui isolamento, sinalização, supervisão e demais controles de segurança.

## Módulos

`engine/`: pipeline, config, device, geometry, calibration, vision, risk, evidence, rendering, drawing_utils. `integration/publisher.py`: comunicação HTTP sem dependência do backend. `app/`: REST, schemas, estado, clipes e monitor web. `demo_integrada_v3.py`: entrada compatível. `app_demo.py`: interface original preservada. `calib_auto.py`, `calibrar_lente.py`, `gerar_marcadores.py`: preservados.
