# V.I.G.I.A. — Plano de ação: entrada de vídeo gravado **e** câmera ao vivo

Data: 01/12/2026
Escopo: permitir que o motor (`engine/`) leia tanto arquivos de vídeo quanto uma câmera ao vivo (celular por USB/webcam virtual ou por Wi-Fi/URL), **sem alterar o comportamento atual com vídeo gravado**.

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

# Celular por Wi-Fi (URL)
python demo_integrada_v3.py --video rtsp://192.168.0.20:8554/live --calib-nome celular-hotel

# Execução sem janela, reutilizando calibração salva
python demo_integrada_v3.py --video 0 --fonte camera --calib-nome celular-hotel --reusar-calib --headless
```

> Os nomes das opções novas (`--fonte`, `--calib-nome`, etc.) são propostas e podem ser ajustados na Fase 1.