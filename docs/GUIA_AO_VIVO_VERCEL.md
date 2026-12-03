# V.I.G.I.A. — como colocar a câmera ao vivo

Este projeto oferece **dois métodos** para acompanhamento ao vivo:

1. **Local**: motor, API e site na mesma rede/notebook.
2. **Vercel**: motor permanece no notebook; a internet recebe somente telemetria e imagens periódicas.

A URL privada da câmera não é publicada na Vercel.

## Arquitetura geral

```text
Câmera HTTP/MJPEG ou RTSP
        -> motor Python/OpenCV
        -> API FastAPI local
        -> site local ou ponte para a Vercel
```

- **HTTP/MJPEG**: pode ser exibido diretamente no navegador local.
- **RTSP**: normalmente não abre diretamente no navegador. Use snapshots ou configure um proxy MJPEG local.
- **Vercel**: recebe snapshots JPEG a cada cerca de 6 frames processados, telemetria compacta e alertas.

## Pré-requisitos

- Windows.
- Python 3.11 ou versão usada pelo ambiente do projeto.
- Node.js e npm.
- Dependências de API e engine instaladas.
- Câmera acessível pela rede ou webcam local.
- Calibração existente em `saida/`.

No notebook, abra o PowerShell na raiz do projeto:

```powershell
cd C:\Users\vinic\Downloads\Mandagasqueiros_VIGIA
```

## Método 1 — Ao vivo local

Use este método para demonstrar no mesmo computador, na rede local ou em laboratório.

### 1. Preparar a câmera

Exemplos de fontes:

```text
Webcam Windows: 0
MJPEG do celular: http://192.168.1.12:8080/video
RTSP: rtsp://192.168.1.12:8554/live
```

Substitua o endereço pelo IP real da câmera.

### 2. Iniciar tudo com o launcher

```bat
.\iniciar-ao-vivo.bat http://192.168.1.12:8080/video celular-hotel
```

Parâmetros:

- Primeiro parâmetro: fonte da câmera ou índice `0`.
- Segundo parâmetro: nome da calibração em `saida/`.
- Terceiro parâmetro opcional: URL da Vercel.

Exemplo com webcam:

```bat
iniciar-ao-vivo.bat 0 celular-hotel
```

Exemplo iniciando também a ponte:

```bat
iniciar-ao-vivo.bat http://192.168.1.12:8080/video celular-hotel https://SEU-SITE.vercel.app
```

O launcher:

1. inicia ou reutiliza a API em `127.0.0.1:8000`;
2. compila e inicia o preview em `127.0.0.1:4173`;
3. inicia o motor com a fonte informada;
4. inicia a ponte Vercel quando o terceiro parâmetro e o token estiverem configurados.

### 3. Abrir o sistema local

- API: `http://127.0.0.1:8000`
- Site: `http://127.0.0.1:4173`
- Live: cartão **Mesa ao vivo**

Se a API ou o preview já estiverem ativos, o launcher reutiliza os processos.

### 4. Iniciar manualmente, caso necessário

API:

```powershell
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Motor:

```powershell
$env:VIGIA_API_URL="http://127.0.0.1:8000"
$env:VIGIA_CAMERA_ID="mesa-ao-vivo"

python demo_integrada_v3.py `
  --video "http://192.168.1.12:8080/video" `
  --fonte camera `
  --calib-nome celular-hotel `
  --modelo yolo26n.pt `
  --largura-carga 0.6 `
  --resolucao 1280x720 `
  --fps-alvo 30 `
  --backend-camera auto `
  --saida saida/demo-api `
  --dump `
  --api-url http://127.0.0.1:8000 `
  --camera-id mesa-ao-vivo
```

Preview:

```powershell
cd web
npm run build
npm run preview -- --host 127.0.0.1 --port 4173
```

### 5. Conferir os snapshots locais

Os snapshots são enviados pelo motor para:

```text
POST /api/v1/snapshot?run_id=RUN_ID
```

Eles podem ser conferidos em:

```text
GET /api/v1/snapshot?run_id=RUN_ID
```

O cartão local atualiza a imagem e mantém as caixas, zonas e telemetria desenhadas sobre ela.

## Método 2 — Ao vivo via Vercel

Status atual validado: **este fluxo está funcionando** com o site `https://vigia-jade-nine.vercel.app`.

Use este método para permitir que celulares ou computadores externos vejam o estado ao vivo sem instalar o motor no servidor.

O VIGIA roda no notebook da câmera e envia apenas:

- telemetria compacta;
- caixas e zonas;
- pessoas detectadas;
- alertas;
- snapshots JPEG periódicos;
- clipes curtos de alertas.

A URL privada da câmera não é enviada à internet.

### 1. Criar/configurar o projeto Vercel

Na raiz do projeto:

```text
Framework Preset: Vite
Root Directory: web
Build Command: npm run build
Output Directory: dist
```

### 2. Configurar variáveis de ambiente na Vercel

Na aba **Environment Variables**, configure:

| Variável | Obrigatória | Função |
|---|---:|---|
| `KV_REST_API_URL` | Criada pela integração Upstash | URL REST do Redis |
| `KV_REST_API_TOKEN` | Criada pela integração Upstash | Token REST do Redis |
| `INGEST_TOKEN` | Criada manualmente | Autoriza a ponte a enviar dados |
| `BLOB_READ_WRITE_TOKEN` | Criada pela integração Blob | Hospeda imagens e vídeos públicos |

O código também aceita os nomes antigos `UPSTASH_REDIS_REST_URL` e `UPSTASH_REDIS_REST_TOKEN`, mas não é necessário criá-los quando `KV_REST_API_URL` e `KV_REST_API_TOKEN` já existem.

Depois do deploy, anote a URL do site, por exemplo:

```text
https://SEU-SITE.vercel.app
```

### 3. Configurar o token no Windows

Abra um PowerShell e execute:

```powershell
[Environment]::SetEnvironmentVariable("VIGIA_INGEST_TOKEN", "seu-token-longo", "User")
```

Feche todos os terminais anteriores e abra um novo terminal para carregar o valor.

Opcionalmente, para testar no mesmo terminal:

```powershell
$env:VIGIA_INGEST_TOKEN="seu-token-longo"
```

### 4. Iniciar o motor local

Execute o método local normalmente:

```bat
.\iniciar-ao-vivo.bat http://192.168.1.12:8080/video celular-hotel
```

Ou execute o motor manualmente e mantenha-o aberto.

### 5. Iniciar a ponte para a Vercel

    Antes de iniciar, carregue o token na sessão atual do terminal:

    ```powershell
    cd C:\Users\vinic\Downloads\Mandagasqueiros_VIGIA
    $env:VIGIA_INGEST_TOKEN = [Environment]::GetEnvironmentVariable("VIGIA_INGEST_TOKEN", "User")
    ```

    Para a implantação já validada:

    ```bat
    .\iniciar-ponte-vercel.bat https://vigia-jade-nine.vercel.app
    ```

    Em uma implantação própria, substitua pela URL sem `/#/` ou barra final:

    ```bat
    .\iniciar-ponte-vercel.bat https://SEU-SITE.vercel.app
    ```

O launcher da ponte deve enviar:

```text
POST /api/ingest
POST /api/snapshot?id=live-RUN_ID
POST /api/clip?id=EVENT_ID
```

O fluxo público esperado é:

```text
motor local -> API local -> ponte Python -> Redis/Blob -> site Vercel
```

### 6. Validar os endpoints

Confira no navegador:

```text
https://SEU-SITE.vercel.app/api/live
```

Uma resposta ativa deverá conter um objeto `frame` e, quando houver imagem, `snapshot_url`.

Abra o cartão **Mesa ao vivo** no site público.

### 7. Ajustar o relógio e o timeout

Por padrão:

- snapshots são enviados a cada 6 frames;
- telemetria é enviada a cada 0,5 segundos;
- Redis mantém o frame por 15 segundos;
- a interface pública entra em `SEM IMAGEM` após 5,2 segundos sem quadro novo.

## Endpoints usados

### Local

| Método | Endpoint | Função |
|---|---|---|
| POST | `/api/v1/runs` | Criar execução |
| POST | `/api/v1/telemetry/frame` | Enviar telemetria |
| POST | `/api/v1/snapshot?run_id=...` | Enviar snapshot JPEG |
| GET | `/api/v1/snapshot?run_id=...` | Ler snapshot JPEG |
| GET | `/api/v1/telemetry/latest?run_id=...` | Ler última telemetria |

### Vercel

| Método | Endpoint | Função |
|---|---|---|
| POST | `/api/ingest` | Receber telemetria e alertas |
| POST | `/api/snapshot?id=...` | Receber e publicar snapshot |
| POST | `/api/clip?id=...` | Receber clipe público |
| GET | `/api/live` | Entregar estado ao vivo ao navegador |

## Teste rápido dos dois métodos

1. Abra `http://127.0.0.1:4173`.
2. Confirme que o cartão **Mesa ao vivo** mostra a imagem da câmera.
3. Confirme que pessoas, carga, zonas e alertas aparecem sobre a imagem.
4. Abra `http://127.0.0.1:8000/docs` e confirme os endpoints.
5. Configure as variáveis da Vercel.
6. Inicie `iniciar-ponte-vercel.bat https://SEU-SITE.vercel.app`.
7. Abra `/api/live` no deploy.
8. Abra o cartão público **Mesa ao vivo**.

## Solução de problemas

### O local não mostra imagem

- Confirme que o motor está processando frames.
- Confirme que existe um run ativo em `/api/v1/runs`.
- Abra diretamente `/api/v1/snapshot?run_id=RUN_ID`.
- Para RTSP, confira se o codec e a rede permitem acesso com FFmpeg.
- Use uma URL MJPEG no celular para validar o caminho mais simples.

### O preview não abre

```powershell
cd web
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --bypass-lock
```

### A Vercel não mostra snapshot

- Confira `BLOB_READ_WRITE_TOKEN`.
- Confira `INGEST_TOKEN` nos dois lados.
- Confira `VIGIA_SNAPSHOT_URL` ou execute o launcher atualizado da ponte.
- Abra `/api/live` e procure `snapshot_url` dentro do objeto `frame`.

### A Vercel mostra telemetria, mas não imagem

- Confirme que a ponte local está enviando snapshots.
- Confira o terminal da ponte por erros `snapshot`.
- Confirme que o `/api/snapshot` está autorizado pelo mesmo token.

### O endereço do celular não abre

- Notebook e celular devem estar na mesma rede.
- Confirme o IP pelo aplicativo da câmera.
- Teste a URL no navegador antes de iniciar o motor.
- Não exponha a câmera diretamente à internet sem autenticação e VPN.

## Limites

- O RTSP normalmente precisa de proxy/transcodificação para navegador.
- A Vercel não processa o vídeo bruto; o processamento ocorre no notebook.
- Os snapshots são atualizados periodicamente e não são vídeo contínuo.
- A imagem pública depende da configuração correta do Vercel Blob.
- Sem quadro novo, o sistema entra em estado cinza `SEM IMAGEM`.
- Não use qualquer estado visual como substituto de responsável técnico, procedimento ou certificado de segurança.
