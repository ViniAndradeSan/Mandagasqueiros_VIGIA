# V.I.G.I.A. — Plano de ação e operação: entrada de vídeo gravado **e** câmera ao vivo

Data: 01/12/2026
Atualizado em: 03/12/2026
Escopo: permitir que o motor (`engine/`) leia tanto arquivos de vídeo quanto uma câmera ao vivo (celular por USB/webcam virtual ou por Wi-Fi/URL), **sem alterar o comportamento atual com vídeo gravado**.

> **Status:** fases 0–4 concluídas. O acesso ao IP Webcam via Tailscale foi validado (a URL `http://100.x.y.z:8080/` abriu no PC externo); a execução completa do motor com esse stream ainda deve ser confirmada na primeira execução. A instalação em um PC novo (clone do repositório) está detalhada na **seção 11**; o resumo do Tailscale está na **seção 12**.

---

## 1. Objetivo e princípios

- O modo vídeo continua idêntico ao atual. Ele é a base de validação (`sintetico_gt`, `avalia_pendulo_gt.py`, `avalia_geometria_gt.py`, testes).
- O modo ao vivo entra como uma segunda fonte com a **mesma interface**, sem espalhar `if ao_vivo:` pelo `pipeline.py`.
- Cálculos de risco, zonas e pêndulo **não mudam**. Só muda de onde vêm os quadros e como o tempo é medido.
- Perda de imagem nunca pode ser tratada como "sem risco".

## 2. Por que não basta trocar o argumento `--video`

Pontos do código atual que assumem arquivo. As referências usam a **linha de código como âncora** (não o número da linha), porque o número muda conforme a versão do repositório (ex.: o `Publisher` está na L259 no `repomix-output.xml` e na L297 no repositório com o patch aplicado):

| # | Local | Problema ao vivo | Consequência |
|---|---|---|---|
| 1 | `pipeline.py`: `cap.set(cv2.CAP_PROP_POS_FRAMES, 0)` | Stream não rebobina | Rastreadores iniciados no quadro de calibração ficam defasados |
| 2 | `pipeline.py`: `t = frame_id / fps_video` | `CAP_PROP_FPS` costuma vir 0 ou errado; o motor processa a ~3–6 fps | Velocidade, pêndulo, exposição e cooldown distorcidos |
| 3 | `cv2.VideoCapture` síncrono | Buffer acumula quadros antigos | Latência: o alerta sai sobre uma cena de segundos atrás |
| 4 | `pipeline.py`: `calib_path = out / f"{Path(args.video).stem}_calib.json"` | `0` ou URL geram nome inválido/estranho | Calibração não salva ou sobrescrita |
| 5 | `GestorEvidencias(fps_video, ...)` | fps declarado diferente do real | Clipes acelerados ou lentos |
| 6 | `pipeline.py`: `if not ok: break` (após `cap.read()` no loop) | Queda de stream encerra o loop | Execução termina sem aviso |

## 3. Desenho da solução

### 3.1 Novo módulo `engine/source.py`

Interface comum:

```text
Fonte
  abrir()            -> primeiro quadro (np.ndarray) ou erro claro
  ler()              -> (ok, frame, t_seg)   # t em segundos desde o início
  fps                -> float (declarado ou medido)
  ao_vivo            -> bool
  rebobinar()        -> reposiciona no início (no-op ao vivo)
  fechar()
```

Implementações:

- **`FonteArquivo`**: encapsula o comportamento atual (`t = frame_id / fps`, rebobinar no quadro 0, fim quando o arquivo acaba).
- **`FonteAoVivo`**:
  - thread de captura que guarda **somente o quadro mais recente** (descarta os antigos);
  - `t` por relógio real (`time.monotonic()`);
  - fps medido por média móvel;
  - reconexão com backoff quando `read()` falha, expondo estado `sem_imagem`;
  - timeout de abertura.

### 3.2 Seleção da fonte

- `--video` aceita: caminho de arquivo, índice (`0`, `1`) ou URL (`rtsp://`, `http://`).
- **Conversão do índice:** hoje `--video` é `str`. Se `"0"` for passado direto ao `cv2.VideoCapture`, no Windows ele pode ser tratado como nome de arquivo. Quando o valor for só dígitos (e não existir um arquivo com esse nome), converter para `int` antes de abrir. Em Windows, considerar também `cv2.CAP_DSHOW` ou `cv2.CAP_MSMF` para câmeras locais.
- `--fonte {auto,arquivo,camera}`: `auto` decide pelo valor de `--video`; os outros forçam.
- Novos parâmetros opcionais: `--calib-nome` (nome do arquivo de calibração), `--resolucao LxA` e `--fps-alvo` (pedido à câmera), `--timeout-sem-imagem` (segundos).

## 4. Fases

### Fase 0 — Preparação (0,5 dia) — CONCLUÍDA
- [x] Criar branch `feat/entrada-ao-vivo`.
- [x] Rodar a suíte atual e guardar uma **linha de base** com `ine.mp4` e `sintetico(1).mp4` (`resumo.json`, `frames.jsonl`) para comparar depois. Artefatos em `baseline_fase0/`; `frames.jsonl` byte a byte idêntico à referência.
- [x] Confirmar que `pytest` passa (instalar `requirements-api-dev.txt`). Resultado: 33 passed.
- [x] `relatorio.md` aparece como **deletado** na working tree (`git status`: ` D relatorio.md`). Restaurar com `git restore relatorio.md` (ele é o modelo do relatório de validação da Fase 5) ou definir outro modelo.

### Fase 1 — Camada de fonte (1 dia) — CONCLUÍDA
- [x] Criar `engine/source.py` com `FonteArquivo` e `FonteAoVivo`.
- [x] Função `abrir_fonte(valor, modo)` com a lógica de `auto` e a **conversão de `"0"`/`"1"` para `int`**.
- [x] Teste unitário da conversão: `"0"` → `0`, `"ine.mp4"` → caminho, `"rtsp://..."` → URL, `"0"` com arquivo homônimo existente → arquivo.
- [x] Testes unitários com fonte falsa: fila de 1 quadro, descarte de antigos, `t` monotônico, reconexão simulada.

### Fase 2 — Integração no `pipeline.py` (1–2 dias) — CONCLUÍDA
- [x] Substituir `cap.read()`, `cap.get(FPS)`, `cap.set(POS_FRAMES, 0)` e `cap.release()` pela fonte.
- [x] Ajustar o tipo/validação de `--video` (hoje `str`) para a conversão de índice numérico.
- [x] Calibração ao vivo: calibrar no quadro atual e **não rebobinar**; iniciar rastreadores nesse mesmo quadro.
- [x] `t` vindo da fonte (arquivo: `frame_id/fps`; ao vivo: relógio real).
- [x] `--calib-nome` e nome seguro de arquivo quando `--video` não é caminho.
- [x] `GestorEvidencias` com fps medido no modo ao vivo.
- [x] Fim do loop: arquivo acaba; ao vivo só com `Q` ou Ctrl+C.
- [x] Estado `sem_imagem`: não calcular risco, não zerar alertas, registrar no log e na telemetria. Evidência em `validacao_fase2/`.

### Fase 3 — API e dashboard (0,5 dia) — CONCLUÍDA
- [x] O schema já tem `SourceMode.CAMERA` (`app/schemas/runs.py`), então **não é preciso alterar o contrato**.
- [x] `engine/pipeline.py` cria `Publisher(args.api_url, args.camera_id)` sem `source_mode` (default `"video"`, então nada muda para quem não usa câmera). Passar `source_mode="camera" if fonte.ao_vivo else "video"`.
- [x] O `source_mode` deve ser **derivado da fonte real (`fonte.ao_vivo`)**, e não de `--fonte`: no modo `auto` a decisão vem do valor de `--video`, e usar só a flag registraria a execução com o modo errado.
- [x] Verificar no dashboard o comportamento do estado `stale` (5 s) com câmera, que é o cenário real dele.
- [x] Rodar `tests/` e `scripts/simulate_api.py` para confirmar que nada quebrou. Evidência em `validacao_fase3/`.

### Fase 4 — Launcher e documentação (0,5 dia) — CONCLUÍDA
- [x] `app_demo.py`: seletor "Arquivo / Câmera ou URL" e campo para índice/URL; também calibração, resolução, fps alvo e backend. `iniciar-demo-api.bat <índice|URL> [calib]` atalha o modo câmera.
- [x] Atualizar `README-API.md`, `iniciar-demo-api.bat` (exemplo com câmera) e `VALIDACAO.md`. Evidência em `validacao_fase4/`.

### Fase 5 — Validação (1–2 dias)
Ver seção 5.

## 5. Plano de validação

| Teste | Como | Critério de aceite |
|---|---|---|
| Regressão em vídeo | Repetir `ine.mp4` e `sintetico(1).mp4` com a linha de base | Resultados **idênticos** (altura, alertas, zonas) |
| Fonte ao vivo simulada | Transmitir um vídeo conhecido como se fosse câmera (RTSP local ou webcam virtual) | Mesmo número de alertas ±1; sem desvio de tempo visível |
| Latência | Comparar relógio na cena com o quadro processado | Atraso estável e baixo; sem crescimento ao longo do tempo |
| Perda de stream | Desconectar o cabo/rede por 10 s | Estado `sem_imagem`, nenhum "verde" falso, reconexão automática |
| Clipes | Disparar alerta ao vivo | Clipe com duração coerente (fps medido) |
| Câmera real (celular) | Tripé fixo, USB, foco/zoom/exposição travados, estabilização desligada | Calibração mantida; altura da carga dentro do aceite |
| Desempenho | Medir `fps_medio` em GPU e CPU | Registrar valores; definir `--pular` e `imgsz` recomendados |

## 6. Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Câmera se mexe após calibrar | Zonas erradas | Tripé firme; avisar o operador; recalibrar sempre que mover |
| Celular troca de lente ou aplica zoom/recorte | FOV muda, altura erra (como no caso 86,1° vs 75°) | Travar lente; usar `calibrar_lente.py` com aquele celular e aquela resolução |
| Processamento mais lento que a câmera | Latência crescente | Fila de 1 quadro com descarte; `--pular` maior |
| Queda de Wi-Fi | Sem imagem | Preferir USB; rede própria (hotspot/roteador); estado `sem_imagem` |
| fps declarado incorreto | Tempo e clipes errados | Usar relógio real e fps medido |
| `imgsz` menor piora a detecção | Pessoas distantes não detectadas | O padrão do motor é 928 (480 só existe como opção no launcher); testar antes de reduzir |
| Problemas já conhecidos do motor (alerta duplicado, zona fantasma, `ine.mp4` real não confiável) | Mascaram falhas da entrada ao vivo | Tratar separadamente; não misturar com este plano |

## 7. Fora de escopo

- Corrigir o alerta duplicado, a zona fantasma e a instabilidade do gancho no vídeo real.
- Autenticação, HTTPS e CORS da API.
- Alerta individual por trabalhador.
- Multi-câmera.
- Detecção automática de câmera movida (pode virar item futuro).

## 8. Entregáveis

- `engine/source.py` (novo) e testes correspondentes.
- Patch em `engine/pipeline.py`, `app_demo.py`, `iniciar-demo-api.bat`.
- Documentação atualizada (`README-API.md`, `VALIDACAO.md`).
- Relatório de validação (modelo do `relatorio.md`, após restaurá-lo; ver Fase 0) com a comparação de regressão e os testes ao vivo.

## 9. Estimativa

| Fase | Esforço |
|---|---|
| 0. Preparação | 0,5 dia |
| 1. Camada de fonte | 1 dia |
| 2. Integração no pipeline | 1–2 dias |
| 3. API e dashboard | 0,5 dia |
| 4. Launcher e docs | 0,5 dia |
| 5. Validação | 1–2 dias |
| **Total** | **~4,5 a 6,5 dias** |

## 10. Uso final (exemplos)

```powershell
# Vídeo gravado (igual a hoje)
python demo_integrada_v3.py --video ine.mp4

# Câmera por USB / webcam virtual (índice 0)
python demo_integrada_v3.py --video 0 --fonte camera --calib-nome celular-hotel

# Celular por Wi-Fi (URL local, mesma rede)
python demo_integrada_v3.py --video rtsp://192.168.0.20:8554/live --calib-nome celular-hotel

# Celular via Tailscale (IP Webcam em outra rede)
# O IP 100.x.y.z é o do celular no Tailscale; use /video, não /
python demo_integrada_v3.py --video http://100.x.y.z:8080/video --fonte camera --calib-nome celular-hotel

# Execução sem janela, reutilizando calibração salva
python demo_integrada_v3.py --video 0 --fonte camera --calib-nome celular-hotel --reusar-calib --headless

# Fluxo completo: API + site + ponte + motor (recomendado no PC da apresentação)
.\iniciar-ao-vivo.bat http://100.x.y.z:8080/video celular-hotel https://vigia-jade-nine.vercel.app
```

> As opções `--fonte`, `--calib-nome`, `--resolucao`, `--fps-alvo` e `--backend-camera` já estão implementadas. Os exemplos acima usam os nomes atuais.

---

## 11. PC novo: instalação e primeira execução

> **Resposta curta:** os `.bat` **não bastam sozinhos** em um clone novo. Eles automatizam a API, o build do site, a ponte e o motor, mas **não instalam** as dependências do motor, o `node_modules` do site nem o Python 3.11 que os próprios `.bat` usam. Faça a instalação uma vez (seção 11.4); depois os `.bat` funcionam normalmente.

### 11.1 O que vem no clone e o que não vem

| Item | Vem no `git clone`? | Observação |
|---|---|---|
| Modelos `yolo26n.pt` e `yolo26s.pt` | **Sim** | São arquivos rastreados no Git (~5,5 MB e ~20 MB); não é LFS |
| `saida/cam-offshore_calib.json` | **Sim** | Calibração de exemplo que já está no repositório |
| `saida/celular-hotel_calib.json` | **Não** | Calibração do celular usada no ao vivo; copie do PC antigo ou recalibre |
| `web/node_modules` | **Não** | Instale com `npm ci` dentro de `web/` |
| `.venv-api` | **Não** | Criado automaticamente por `iniciar-api.bat` / `iniciar-ao-vivo.bat` |
| Dependências do motor no Python | **Não** | Instale com `python -m pip install -r requirements-engine.txt` |
| `VIGIA_INGEST_TOKEN` | **Não** | Variável de ambiente do Windows; valor igual ao `INGEST_TOKEN` da Vercel |
| `web/.env.local` | **Não** | Só é necessário para `vercel dev`/funções locais; não é necessário para o fluxo com os `.bat` |

### 11.2 Pré-requisitos

| Software | Versão recomendada | Como verificar |
|---|---|---|
| Git for Windows | Qualquer versão recente | `git --version` |
| Python | **3.11+** (o `.bat` tenta `py -3.11`; se você já tem 3.12/3.14, veja a alternativa na seção 11.4) | `python --version` e, se for usar o `.bat` sem alterações, `py -3.11 --version` |
| Node.js | LTS 22 ou 24 (Vite 8 pede Node moderno) | `node --version` e `npm --version` |
| NVIDIA CUDA | Opcional, só se for usar GPU | `nvidia-smi` |

Instalação rápida pelo `winget` (abra um PowerShell novo depois):

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.11   # opcional; veja a alternativa na seção 11.4
winget install -e --id OpenJS.NodeJS.LTS
```

Ou instale manualmente:

- Git: https://git-scm.com/download/win
- Python 3.11: https://www.python.org/downloads/windows/ (marque **Add python.exe to PATH**)
- Node.js LTS: https://nodejs.org/

> **Atenção:** `iniciar-ao-vivo.bat` e `iniciar-api.bat` usam `py -3.11` **somente quando `.venv-api` ainda não existe**. Se o PC só tiver Python 3.12/3.13/3.14, você **não precisa instalar o 3.11**: crie o `.venv-api` manualmente com o Python que já tem (seção 11.4). O PC atual de referência roda a API e o motor com Python **3.14.3**, e as versões fixadas da API estão funcionando. A alternativa é instalar o 3.11 ou trocar `py -3.11` por `py -3.14` nos dois `.bat` (teste antes).

> **Atenção 2:** o motor é executado com o comando `python`, não com `py -3.11`. Instale `requirements-engine.txt` **no mesmo Python que `python --version` mostra**. Se `python` abrir a Microsoft Store, desative o alias em *Configurações → Aplicativos → Aliases de execução de aplicativo* ou instale o Python pelo python.org com PATH.

### 11.3 Clonar o repositório que a Vercel acompanha

```powershell
git clone -b communication https://github.com/ViniAndradeSan/Mandagasqueiros_VIGIA.git
cd Mandagasqueiros_VIGIA
git branch --show-current
git remote -v
```

O resultado de `git branch --show-current` deve ser `communication`.

> **Importante:** o projeto `vigia` da Vercel acompanha o repositório `ViniAndradeSan/Mandagasqueiros_VIGIA`, branch `communication`. Se você clonar o fork `laranjodupy/Mandagasqueiros_VIGIA`, os commits podem não disparar deploy. Se necessário, ajuste o remoto:
>
> ```powershell
> git remote set-url origin https://github.com/ViniAndradeSan/Mandagasqueiros_VIGIA.git
> ```

Confira os modelos:

```powershell
Get-ChildItem yolo26n.pt, yolo26s.pt
```

Os tamanhos devem ser aproximadamente 5,5 MB e 20 MB. Se aparecerem como arquivos de poucos bytes, o clone veio com ponteiros LFS; instale o Git LFS e rode `git lfs pull`.

### 11.4 Instalar as dependências (uma vez)

#### 1) Dependências do motor

```powershell
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements-engine.txt
```

Se for usar GPU NVIDIA, instale o PyTorch com CUDA **antes** do `ultralytics` (o `pip install ultralytics` sozinho tende a instalar a versão CPU). O `iniciar.bat` já faz essa detecção e instala CUDA 12.8/13.0; você pode rodá-lo uma vez e fechar o app depois. Só lembre que ele instala Python **3.12** se não houver Python; se você for usar os `.bat` sem alterações, ainda precisa do **3.11** para criar o `.venv-api` (ou crie o venv manualmente, como abaixo).

Opcional (calibração de lente com GeoCalib, se você usa `--lente`):

```powershell
python -m pip install --no-deps https://github.com/cvg/GeoCalib/archive/refs/heads/main.zip
python -m pip install kornia matplotlib
```

Sem GeoCalib o motor continua funcionando com a calibração por ArUco.

#### 2) Dependências da API

O `.bat` cria o `.venv-api` automaticamente com `py -3.11` **se ele não existir**. Se você já tem outro Python (3.12/3.13/3.14) e não quer instalar o 3.11, crie o venv manualmente com o Python que já usa:

```powershell
python -m venv .venv-api
.venv-api\Scripts\python.exe -m pip install -r requirements-api-dev.txt
```

Depois disso, o `.bat` reutiliza o `.venv-api` e não chama `py -3.11`. O PC atual de referência usa Python 3.14.3 no `.venv-api` e no motor; os imports e as versões fixadas estão funcionando.

Para preparar e testar a API:

```powershell
.\iniciar-api.bat
```

Ele instala `requirements-api-dev.txt` (se necessário) e sobe a API em `http://127.0.0.1:8000`. Deixe rodando ou pare com `Ctrl+C`; o `iniciar-ao-vivo.bat` reutiliza a API se ela já estiver ativa.

#### 3) Dependências do site

```powershell
cd web
npm ci
cd ..
```

`npm ci` usa o `web/package-lock.json` e é mais reproduzível que `npm install`.

#### 4) Token da Vercel

No painel da Vercel, abra o projeto `vigia` → **Settings → Environment Variables** e copie o valor de `INGEST_TOKEN` (ambiente Production). No PC novo, grave o mesmo valor com o nome local `VIGIA_INGEST_TOKEN`:

```powershell
[Environment]::SetEnvironmentVariable("VIGIA_INGEST_TOKEN", "<valor-do-INGEST_TOKEN>", "User")
```

Feche e abra um novo PowerShell para herdar a variável.

```powershell
[Environment]::GetEnvironmentVariable("VIGIA_INGEST_TOKEN", "User")
```

> O token não vai para o Git. Não cole em arquivo, print ou repositório. A ponte usa `VIGIA_INGEST_TOKEN`; a Vercel valida contra `INGEST_TOKEN`. Os valores precisam ser iguais.

#### 5) Conferência rápida

```powershell
python -c "import ultralytics, cv2, shapely, numpy; print('engine ok')"
Test-Path yolo26n.pt
Test-Path web\node_modules
python bridge\vigia_bridge.py --help
```

Os três primeiros devem retornar `engine ok`, `True` e `True`. O último deve mostrar a ajuda da ponte (ela usa só a biblioteca padrão do Python).

### 11.5 Primeira execução completa

```powershell
cd C:\caminho\para\Mandagasqueiros_VIGIA
$env:VIGIA_INGEST_TOKEN = [Environment]::GetEnvironmentVariable("VIGIA_INGEST_TOKEN", "User")
.\iniciar-ao-vivo.bat http://100.x.y.z:8080/video celular-hotel https://vigia-jade-nine.vercel.app
```

Parâmetros:

1. **Fonte**: URL do IP Webcam (`http://100.x.y.z:8080/video`), índice USB (`0`) ou URL RTSP. Use `/video`, não a página `/`.
2. **Nome da calibração**: `celular-hotel` no exemplo. Use o mesmo nome sempre que quiser reutilizar a calibração.
3. **URL da Vercel** (opcional): sem esse terceiro parâmetro, a ponte não é iniciada e a Vercel não recebe telemetria/snapshots.

O `.bat` abre quatro frentes:

| Janela | O que é | Endereço |
|---|---|---|
| `VIGIA API` | FastAPI/uvicorn do motor | `http://127.0.0.1:8000` |
| `VIGIA Web` | Build + preview do site | `http://127.0.0.1:4173` |
| `VIGIA Ponte` | Envia telemetria, snapshots e clipes de alerta para a Vercel | `https://vigia-jade-nine.vercel.app/api/ingest` |
| Motor | `demo_integrada_v3.py` com a câmera | Janela de vídeo/calibração |

Conferências:

```powershell
curl.exe http://127.0.0.1:8000/api/v1/health
curl.exe https://vigia-jade-nine.vercel.app/api/live
```

No `/api/live`, o ideal é ver `frame` preenchido e `stale: false`. Se aparecer `frame: null`, a ponte ou o motor ainda não estão publicando.

> No site local (`127.0.0.1:4173`), o cartão ao vivo usa a API local (`/api/v1`). O endpoint `/api/live` é o caminho público da Vercel; não espere encontrá-lo no preview local.

Para encerrar: aperte `Q` na janela do motor e feche as janelas `VIGIA API`, `VIGIA Web` e `VIGIA Ponte` (ou `Ctrl+C` em cada uma).

### 11.6 Calibração no PC novo

A calibração do celular **não está no Git**. O clone traz `saida/cam-offshore_calib.json`, mas não `saida/celular-hotel_calib.json`.

Duas opções:

**A) Copiar do PC antigo** (se a câmera, a resolução e a lente forem as mesmas):

```powershell
# No PC antigo, copie para um pendrive
Copy-Item saida\celular-hotel_calib.json E:\

# No PC novo
Copy-Item E:\celular-hotel_calib.json saida\
```

**B) Recalibrar no PC novo**

Na primeira execução, o motor abre a sequência de calibração. Siga a ordem das janelas:

1. **CARGA**: desenhe a caixa em volta da carga e aperte `Enter`.
2. **GANCHO**: clique no centro do gancho. Se o gancho não estiver visível, aperte `Esc`.
3. **PRUMO**: clique no ponto do chão exatamente abaixo da carga. Se a carga estiver apoiada no chão, aperte `Esc`.
4. **HOMOGRAFIA (4 CANTOS NO CHÃO)**: clique nos 4 cantos de um retângulo conhecido no chão, nesta ordem:
   ```text
   Superior esquerdo → Superior direito → Inferior direito → Inferior esquerdo
   ```
5. **ÁREA DO CONVÉS / PISO**: clique nos limites da área de circulação e aperte `Enter`. Se preferir a tela toda, aperte `Esc`.
6. No terminal, informe a **largura real** e o **comprimento real** do retângulo em metros (o padrão é `4.0` × `6.0`; aperte `Enter` para aceitar).
7. A largura da carga já vai como `0.6` pelo `.bat` (`--largura-carga 0.6`), então não deve ser perguntada.

O `.bat` chama o motor com `--calib-nome celular-hotel`, mas **não passa `--reusar-calib`**. Isso significa que ele abre a calibração a cada execução, mesmo que o arquivo já exista. Para reutilizar a calibração salva, rode o motor manualmente:

```powershell
python demo_integrada_v3.py --video http://100.x.y.z:8080/video --fonte camera --calib-nome celular-hotel --modelo yolo26n.pt --reusar-calib --largura-carga 0.6 --resolucao 1280x720 --fps-alvo 30 --backend-camera auto --saida saida/demo-api --dump --api-url http://127.0.0.1:8000 --camera-id mesa-ao-vivo
```

> Dica: se quiser que o `.bat` reuse automaticamente, acrescente `--reusar-calib` na linha do `demo_integrada_v3.py` dentro de `iniciar-ao-vivo.bat`. No modo normal (sem `--headless`), se o arquivo de calibração não existir, ele calibra e salva mesmo assim.

### 11.7 O que cada `.bat` faz

| Arquivo | O que faz | Instala dependências? |
|---|---|---|
| `iniciar.bat` | Instala Python 3.12 se faltar, dependências do motor, CUDA/GeoCalib opcional e abre o `app_demo.py` | **Sim**, mas só do motor; não instala Python 3.11 nem Node |
| `iniciar-api.bat` | Cria `.venv-api` (se faltar), instala `requirements-api-dev.txt` e sobe a API na porta 8000 | **Sim**, da API |
| `iniciar-ao-vivo.bat` | Orquestra API + build/preview + ponte + motor | **Não**; só cria o `.venv-api` se faltar |
| `iniciar-demo-api.bat` | Roda o motor com câmera/arquivo; espera a API já ativa em 8000 | **Não** |
| `iniciar-ponte-vercel.bat` | Roda somente a ponte para a Vercel | **Não** |

### 11.8 Problemas comuns no PC novo

| Sintoma | Causa provável | Solução |
|---|---|---|
| `py -3.11` não encontrado | Python 3.11 não instalado e `.venv-api` ainda não existe | Instale o 3.11, crie o `.venv-api` manualmente com o Python atual ou ajuste os `.bat` para a sua versão |
| `npm` não encontrado | Node não instalado ou PATH antigo | Instale o Node LTS e abra um PowerShell novo |
| `vite: not found` ou build falha | `web/node_modules` não existe | `cd web; npm ci` |
| `ModuleNotFoundError: ultralytics` | Dependências do motor não estão no `python` usado pelo `.bat` | `python -m pip install -r requirements-engine.txt` |
| `python` abre a Microsoft Store | Alias do Windows | Desative o alias ou instale o Python pelo python.org com PATH |
| API não sobe / porta 8000 ocupada | Execução anterior ainda ativa | Feche a janela antiga ou veja `Get-NetTCPConnection -LocalPort 8000` |
| Preview em branco | `npm run build` falhou | Leia a janela `VIGIA Web` e rode `npm ci` novamente |
| Ponte avisa que o token não está definido | `VIGIA_INGEST_TOKEN` ausente na sessão | Defina a variável de usuário e abra um terminal novo |
| `/api/live` com `frame: null` | Motor/ponte parados, token diferente ou Tailscale offline | Confira as janelas, o token e o teste `http://100.x.y.z:8080/video` |
| Calibração errada | Cantos fora de ordem, câmera movida ou lente trocada | Recalibre no tripé, na ordem indicada, e trave zoom/foco |
| Celular para de transmitir | Otimização de bateria do Android | Desative a otimização para IP Webcam e Tailscale; mantenha carregando |

### 11.9 Checklist do PC novo

- [ ] Git, Python 3.11+ (ou `.venv-api` criado manualmente) e Node.js instalados.
- [ ] Repositório clonado de `ViniAndradeSan/Mandagasqueiros_VIGIA`, branch `communication`.
- [ ] `yolo26n.pt` e `yolo26s.pt` presentes e com tamanho normal.
- [ ] `python -m pip install -r requirements-engine.txt` executado no Python do motor.
- [ ] `cd web && npm ci` executado.
- [ ] `VIGIA_INGEST_TOKEN` definido com o valor do `INGEST_TOKEN` da Vercel.
- [ ] `saida/celular-hotel_calib.json` copiado ou calibração refeita.
- [ ] Tailscale instalado no celular e no PC, mesma conta, e `http://100.x.y.z:8080/video` abre no navegador.
- [ ] `.\iniciar-ao-vivo.bat ...` executado sem erro.
- [ ] `https://vigia-jade-nine.vercel.app/api/live` mostra `frame` e `stale: false`.

---

## 12. Acesso remoto via Tailscale (resumo)

O guia detalhado está em [`GUIA_TAILSCALE_CAMERA_IP.md`](GUIA_TAILSCALE_CAMERA_IP.md). O resumo para o cenário validado (celular com IP Webcam):

1. Instale o **Tailscale no celular** e faça login.
2. Instale o **Tailscale no PC** e faça login na **mesma conta**.
3. No celular, veja o IP `100.x.y.z` no app do Tailscale (ou em https://login.tailscale.com/admin/machines).
4. No PC, teste:
   ```powershell
   tailscale status
   tailscale ip -4
   Test-NetConnection 100.x.y.z -Port 8080
   ```
5. Abra no navegador:
   ```text
   http://100.x.y.z:8080/
   ```
   e depois use o stream:
   ```text
   http://100.x.y.z:8080/video
   ```
6. No V.I.G.I.A.:
   ```powershell
   .\iniciar-ao-vivo.bat http://100.x.y.z:8080/video celular-hotel https://vigia-jade-nine.vercel.app
   ```

Pontos importantes:

- O `192.168.x.x` continua sendo o endereço local do celular; o Tailscale **adiciona** o `100.x.y.z`, não substitui.
- **Não** é preciso abrir porta no roteador, configurar DDNS ou expor a câmera na internet.
- O IP `100.x.y.z` só é acessível dentro da sua tailnet. Não habilite o Funnel e não compartilhe esse endereço.
- Se a câmera for uma **câmera IP dedicada** (Tapo, Intelbras, Hikvision etc.), o cenário é outro: é preciso um **subnet router** na rede da câmera e a URL local `192.168...` continua valendo. Veja o cenário B no guia detalhado.
- Se a ponte estiver ativa, o site da Vercel recebe telemetria, snapshots e clipes de alerta. Se o site for público, trate esse material como público; o vídeo contínuo completo não sai do PC.

---

## 13. Comandos manuais (se o `.bat` falhar)

Use quatro terminais separados.

**Terminal 1 — API:**

```powershell
cd C:\caminho\para\Mandagasqueiros_VIGIA
.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — site:**

```powershell
cd C:\caminho\para\Mandagasqueiros_VIGIA\web
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --bypass-lock
```

**Terminal 3 — ponte:**

```powershell
cd C:\caminho\para\Mandagasqueiros_VIGIA
$env:VIGIA_INGEST_URL="https://vigia-jade-nine.vercel.app/api/ingest"
$env:VIGIA_CLIP_URL="https://vigia-jade-nine.vercel.app/api/clip"
$env:VIGIA_SNAPSHOT_URL="https://vigia-jade-nine.vercel.app/api/snapshot"
python bridge\vigia_bridge.py --cam mesa-ao-vivo --w 640 --h 480 --hz 2 --snapshot-url $env:VIGIA_SNAPSHOT_URL
```

**Terminal 4 — motor:**

```powershell
cd C:\caminho\para\Mandagasqueiros_VIGIA
python demo_integrada_v3.py --video http://100.x.y.z:8080/video --fonte camera --calib-nome celular-hotel --modelo yolo26n.pt --reusar-calib --largura-carga 0.6 --resolucao 1280x720 --fps-alvo 30 --backend-camera auto --saida saida/demo-api --dump --api-url http://127.0.0.1:8000 --camera-id mesa-ao-vivo
```

Na primeira calibração, remova `--reusar-calib` para o motor abrir a tela de marcação dos 4 cantos. Depois de salvar, volte a usar `--reusar-calib`.