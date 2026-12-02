# Usar celular como câmera ao vivo (Wi-Fi) no V.I.G.I.A.

Este guia cobre **somente Wi-Fi**: o celular publica o vídeo na rede local e o PC se conecta nessa URL. O PC não precisa abrir porta para receber a câmera.

> Pré-requisitos: código na branch `feat/entrada-ao-vivo`, dependências do motor instaladas (OpenCV, Ultralytics etc.) e celular + PC na **mesma rede Wi-Fi**.

---

## 1. Configurar o celular

1. Conecte o **celular e o PC no mesmo Wi-Fi**.
   - Evite “Wi-Fi de convidado” ou redes com isolamento entre dispositivos.
2. Instale um app de **câmera IP**:
   - **Android:** IP Webcam (comum).
   - **iPhone:** app de “IP Camera / RTSP Server” que forneça uma URL local.
3. Configure o app:
   - Câmera traseira.
   - Resolução: **640×480** ou **1280×720**.
   - FPS: **8 a 15** (30 fps costuma causar descarte de quadros se o processamento for mais lento).
   - Desative economia de bateria para o app.
   - Deixe o app em primeiro plano enquanto usar.
4. Inicie o servidor do app e anote a URL exibida. Exemplos:

   ```text
   http://192.168.1.23:8080/video        # MJPEG (comum no IP Webcam)
   rtsp://192.168.1.23:8554/live         # RTSP (se o app oferecer)
   ```

   Substitua `192.168.1.23` pelo IP do seu celular.

---

## 2. Testar a URL no PC (antes do V.I.G.I.A.)

No PowerShell, na pasta do projeto:

```powershell
python -c "import cv2; u='http://192.168.1.23:8080/video'; c=cv2.VideoCapture(u); ok=c.isOpened(); print('ABRIU' if ok else 'FALHOU'); c.release()"
```

- **ABRIU**: pode seguir para o passo 3.
- **FALHOU**: confira antes de continuar:
  - Celular e PC estão na mesma rede?
  - O app ainda está transmitindo?
  - IP, porta e caminho da URL estão corretos?
  - Se tiver RTSP, teste a URL RTSP.
  - Teste no VLC: **Mídia → Abrir fluxo de rede**.
  - Firewall do Windows pode estar bloqueando o Python.

---

## 3. Rodar o V.I.G.I.A. com a câmera

### Primeira vez (calibrar)

A calibração acontece no **primeiro quadro ao vivo**, sem rebobinar o vídeo.

```powershell
python demo_integrada_v3.py --video http://192.168.1.23:8080/video --fonte camera --calib-nome celular-wifi --largura-carga 0.6 --resolucao 640x480 --fps-alvo 10
```

Durante a execução:

- Aponte o celular para a cena (carga, gancho, prumo e chão).
- Siga as janelas de calibração.
- Informe as medidas solicitadas.
- Ajuste `--largura-carga` para a largura real da carga, em metros.

A calibração será salva em:

```text
saida/celular-wifi_calib.json
```

### Próximas vezes (reusar calibração)

```powershell
python demo_integrada_v3.py --video http://192.168.1.23:8080/video --fonte camera --calib-nome celular-wifi --reusar-calib --largura-carga 0.6 --resolucao 640x480 --fps-alvo 10
```

### Sem janela (headless)

Só depois de já existir a calibração:

```powershell
python demo_integrada_v3.py --video http://192.168.1.23:8080/video --fonte camera --calib-nome celular-wifi --reusar-calib --headless --largura-carga 0.6
```

Para encerrar: **Q** na janela de vídeo, ou **Ctrl+C** no terminal.

---

## 4. Opcional: visualizar no dashboard/API

### Terminal 1 — API

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Abra no PC: `http://127.0.0.1:8000`.

### Terminal 2 — motor

```powershell
python demo_integrada_v3.py --video http://192.168.1.23:8080/video --fonte camera --calib-nome celular-wifi --reusar-calib --api-url http://127.0.0.1:8000 --camera-id celular-wifi --largura-carga 0.6 --resolucao 640x480 --fps-alvo 10
```

A execução aparece como `source_mode=camera`.

Se quiser abrir o dashboard **no próprio celular**, rode a API em todas as interfaces e libere a porta 8000 no firewall do PC:

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

No celular, abra: `http://IP_DO_PC:8000`.

> A API não tem autenticação/HTTPS. Não exponha fora da rede local confiável.

---

## 5. Parâmetros úteis

| Parâmetro | Exemplo | Função |
|---|---|---|
| `--video` | `http://IP:8080/video` | URL/índice da câmera |
| `--fonte` | `camera` | Força modo câmera ao vivo |
| `--calib-nome` | `celular-wifi` | Nome base de `saida/<nome>_calib.json` (sem `.json`) |
| `--reusar-calib` | — | Reusa calibração salva |
| `--resolucao` | `640x480` | Resolução pedida ao dispositivo |
| `--fps-alvo` | `10` | FPS pedido ao dispositivo |
| `--backend-camera` | `dshow` | Backend OpenCV para câmera local; para URL geralmente não é necessário |
| `--timeout-sem-imagem` | `5` | Segundos sem quadro novo antes de declarar `sem_imagem` |
| `--largura-carga` | `0.6` | Largura real da carga (m) |
| `--headless` | — | Sem janela; exige calibração já existente |
| `--max-frames` | `120` | Só para teste; encerra após N quadros processados |

---

## 6. O que esperar em caso de problemas

| Sintoma | O que verificar |
|---|---|
| `FALHOU` no teste da URL | Mesma rede, app transmitindo, URL correta, teste no VLC |
| Câmera abre mas trava | Reduza resolução/FPS no app; use `--resolucao 640x480 --fps-alvo 8` |
| “SEM IMAGEM” | App perdeu foco, Wi-Fi oscilou, bateria; o motor tenta reconectar sozinho |
| Dashboard `stale` | Sem quadro novo há 5 s; esperado durante queda de stream |
| Muitos alertas perdidos | Processamento mais lento que a câmera; reduza FPS/resolução ou `--imgsz` |
| Calibração errada | Use a mesma calibração só para a mesma câmera/posição/cena; recalibre se mudar |

---

## 7. Observações de segurança

- Sem imagem, o sistema **não calcula risco**, **não zera alertas** e publica telemetria `indeterminate/unavailable`.
- O comportamento de câmera foi validado por testes automatizados e simulações; **teste com o hardware real** antes de qualquer uso operacional.
- A API de monitoramento local não tem autenticação nem HTTPS. Use somente em rede local confiável.