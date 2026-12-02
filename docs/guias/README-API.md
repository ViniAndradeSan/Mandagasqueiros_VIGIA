# V.I.G.I.A. — MVP de comunicação e monitoramento local

Python 3.11 recomendado para API. Motor e API em processos/ambientes independentes. O motor foi atualizado com a evolução mais recente do desenvolvimento original (`Projector`): homografia 3D com `Geo3D`, calibração de tamanho, fusão prumo/escala, pêndulo 3D e profundidade publicada na telemetria — tudo dentro de `engine/`, sem substituir a API. O motor aceita vídeo gravado, índice de câmera ou URL ao vivo; o launcher `app_demo.py` seleciona a fonte e continua compatível com o instalador. Esta versão é um protótipo auxiliar, não sistema de segurança certificado.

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

O script copia uma calibração **atual** (sintético com ArUco de 0,30 m e carga de 0,6 m) para `saida/demo-api` e roda com o modelo `yolo26n.pt` incluído, sem sobrescrever os resultados antigos. A antiga `saida/ine_calib.json` pertence ao motor arcaico (carga 1,5 m) e **não deve ser usada com 3D**; para `ine.mp4`, refaça a calibração com o motor novo. Use `Q` para finalizar; `--headless` é opcional e exige calibração salva. A API recebe o último frame, eventos críticos e resumo. O clipe é publicado após o escritor fechar. Para o launcher original, use:

```powershell
$env:VIGIA_API_URL = 'http://127.0.0.1:8000'
python app_demo.py
```

Selecione o vídeo local e o modelo correto no launcher (config original pode conter caminhos de outro PC). Para rodar o motor sem API, remova `VIGIA_API_URL` ou não passe `--api-url`.

### Profundidade 3D (motor)

Sem `--sem-3d`, o motor ancora a carga no chao calibrado e usa a pose da camera para projetar o ponto da carga no piso; a altura vem do prumo fundido com a escala suavizada da caixa so quando as duas estimativas concordam. Opcoes uteis: `--fov 70` (FOV horizontal aproximado quando nao ha lente calibrada), `--altura-carga 1.0` (altura da BASE da carga, medida), `--altura-ponte 4.0` (altura do carrinho/pivo do cabo) e `--erro-altura 0.1` (incerteza que alonga a zona vermelha no raio da camera). Se nao ha carga apoiada no quadro de calibracao, use `--altura-carga` ou `--reusar-calib` gerado com carga apoiada; `--ja-icada` sem altura medida desliga o 3D e cai para a homografia 2d. O `frames.jsonl` e a telemetria da API incluem o bloco `depth` (prumo, escala, valor final, peso, erro, metodo); `resumo.json` inclui `profundidade`. Diagnostico e ferramentas de avaliacao em `PROFUNDIDADE.md`, `avalia_geometria_gt.py` e `avalia_pendulo_gt.py`.

### Câmera ao vivo (USB ou rede)

O motor aceita arquivo, índice de câmera ou URL. `--fonte auto` decide pelo valor de `--video`; use `--fonte camera` para forçar. Ao vivo, a calibração acontece no primeiro quadro **sem rebobinar**, o tempo usa o relógio real e o fps é medido em execução.

```powershell
# Webcam/USB (índice 0), resolução e backend explícitos
python demo_integrada_v3.py --video 0 --fonte camera --calib-nome celular-hotel --resolucao 1280x720 --fps-alvo 30 --backend-camera dshow

# Celular por Wi-Fi/RTSP (somente rede confiável)
python demo_integrada_v3.py --video rtsp://192.168.0.20:8554/live --fonte camera --calib-nome celular-hotel

# Sem janela, reutilizando a calibração salva em saida/celular-hotel_calib.json
python demo_integrada_v3.py --video 0 --fonte camera --calib-nome celular-hotel --reusar-calib --headless
```

- `--calib-nome` gera um nome seguro (`saida/<nome>_calib.json`), evita `0_calib.json` e permite reutilizar a mesma calibração entre execuções.
- `--backend-camera {auto,dshow,msmf,v4l2}`: no Windows, `dshow` costuma ser mais estável; no Linux, `v4l2`.
- Se a imagem cair, o motor **não calcula risco, não zera alertas** e publica telemetria `indeterminate/unavailable` (carga perdida) após `--timeout-sem-imagem` (padrão 5 s), tentando reconectar em seguida. O dashboard mostra `stale` quando não há quadro novo em 5 s.
- A execução é registrada na API como `source_mode=camera`; arquivos continuam `source_mode=video`. `Q` encerra; ao vivo o loop não termina no fim do vídeo.
- No launcher (`python app_demo.py`), selecione “Câmera ou URL”, informe índice/URL e, opcionalmente, calibração, resolução, fps e backend. `iniciar-demo-api.bat 0` é um atalho para câmera índice 0.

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

Exemplos em `examples/`: enviar `{"run_id":"...","frame":...}`, `{"run_id":"...","event":...}` ou `{"run_id":"...","metrics":...}`. Crie execução com `POST /runs` e `{"camera_id":"camera-01","source_mode":"video"}` (ou `"camera"` ao vivo, `"simulation"` em testes).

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
- Estado `stale` após 5 s sem novo frame; é um parâmetro demonstrativo. O dashboard diferencia dados encerrados, desatualizados e indeterminados de uma avaliação atual. O motor aceita vídeo gravado ou câmera ao vivo (`source_mode=camera`); em perda de imagem a telemetria vira `indeterminate` (carga perdida), nunca “verde” falso.
- A API não altera o cálculo do risco, o tempo de exposição ou o cooldown do motor. Corrigida a representação visual de pessoas quando a carga é perdida (cinza, não verde). Corrigida formatação do horizonte ausente; modelo CLI padrão é o arquivo incluído. O contrato foi estendido (campo `depth` opcional e avaliações `geo3d_*`); exemplos antigos sem `depth` continuam válidos.
- O alerta individual não está implementado: ByteTrack IDs são de rastreamento, não de pessoas identificadas. A vibração é geral para a execução selecionada. Não substitui isolamento, sinalização, supervisão e demais controles de segurança.

## Módulos

`engine/`: pipeline, source (arquivo/câmera), telemetry (payload sem imagem), config, device, geometry, calibration, vision, risk, evidence, rendering, drawing_utils e `geo3d` (profundidade/pêndulo vindos do development original). `integration/publisher.py`: comunicação HTTP sem dependência do backend. `app/`: REST, schemas, estado, clipes e monitor web. `demo_integrada_v3.py`: entrada compatível. `app_demo.py`: launcher atualizado (arquivo ou câmera/URL). `calib_auto.py`, `calibrar_lente.py`, `gerar_marcadores.py`: preservados. Ferramentas/dados de avaliação 3D na raiz: `PROFUNDIDADE.md`, `lente_camera.json`, `avalia_geometria_gt.py`, `avalia_pendulo_gt.py`, `gerar_video_sintetico(1).py`, `sintetico(1).mp4`, `sintetico_gt(1).json`, `preview_pessoa_sob_carga.png`.
