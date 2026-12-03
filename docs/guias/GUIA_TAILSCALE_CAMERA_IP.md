# Tailscale + câmera IP: acesso remoto para o V.I.G.I.A.

Este guia explica, do zero, como fazer um PC que está em **outra rede/Wi-Fi** enxergar
uma câmera IP que está na rede local de casa (ou do local da câmera), usando Tailscale.

Público-alvo: **Windows 10/11**. No fim há um apêndice para Raspberry Pi/Linux.

---

## 1. Resposta curta

- O IP `192.168.x.x` da câmera **não muda**. Ele continua sendo o endereço dela na
  rede local.
- O Tailscale cria uma rede separada, com endereços `100.x.y.z`, só entre os
  dispositivos que têm Tailscale instalado.
- Como a câmera normalmente **não roda Tailscale**, você precisa de um dispositivo
  na mesma rede dela fazendo o papel de **subnet router** (roteador de sub-rede).
- Esse dispositivo anuncia a faixa `192.168.x.0/24` para o seu Tailscale. A partir
  daí, o PC externo consegue acessar `192.168.x.y` como se estivesse na mesma rede.
- O site na Vercel **não precisa** de Tailscale. Quem acessa a câmera é o notebook
  que roda o motor do V.I.G.I.A.; a ponte envia telemetria, snapshots e clipes de
  alerta para a Vercel.

---

## 2. O que muda e o que não muda

| Item | Antes | Depois do Tailscale |
|---|---|---|
| IP da câmera | `192.168.1.12` | `192.168.1.12` (não muda) |
| IP do PC que fica na rede da câmera | `192.168.1.50` | continua `192.168.1.50`; ganha também um `100.x.y.z` |
| IP do PC externo (notebook V.I.G.I.A.) | `192.168.0.30` (exemplo) | continua o local; ganha também um `100.a.b.c` |
| URL usada pelo motor | `http://192.168.1.12:8080/video` | a mesma URL (Cenário B) |
| Port forwarding no roteador | necessário sem Tailscale | **não é necessário** |
| Vercel | pública | não muda; não entra no Tailscale |

> **Exceção:** se a câmera for um **celular Android** rodando IP Webcam, você pode
> instalar Tailscale no próprio celular. Nesse caso a URL passa a usar o IP
> `100.x.y.z` do celular (Cenário A). O `192...` continua existindo, mas o acesso
> remoto usa o `100...`.

---

## 3. Decida o seu cenário

```text
A câmera e o PC que roda o V.I.G.I.A. vão ficar no mesmo local/rede?
│
├── SIM → não precisa de Tailscale. Use o IP 192.168.x.y normalmente.
│
└── NÃO → precisa de Tailscale:
    │
    ├── A câmera é um celular Android com IP Webcam?
    │   └── Cenário A: instalar Tailscale no próprio celular.
    │
    └── É uma câmera IP fixa (Tapo, Intelbras, Hikvision, RTSP etc.)?
        └── Cenário B: subnet router na rede da câmera.
```

### Diagrama do Cenário B

```text
        Rede local da câmera (ex.: 192.168.1.0/24)
        ┌──────────────────────────────────────────┐
        │  Câmera IP        PC-CAMERA              │
        │  192.168.1.12     192.168.1.50           │
        │       │                │                 │
        │       └──── Wi-Fi ─────┘                 │
        └────────────────────────┬─────────────────┘
                                 │
                    Tailscale (100.64.0.0/10)
                    criptografado pela internet
                                 │
        ┌────────────────────────┴─────────────────┐
        │  PC-EXTERNO (notebook V.I.G.I.A.)        │
        │  100.a.b.c                               │
        │       │                                  │
        │       ├── motor lê http://192.168.1.12   │
        │       ├── API local em 127.0.0.1:8000    │
        │       └── ponte envia snapshots p/ Vercel│
        └──────────────────────────────────────────┘
```

- **PC-CAMERA**: dispositivo que fica ligado na mesma rede da câmera (pode ser um
  mini PC, um notebook antigo, um Raspberry Pi ou o roteador, se ele suportar
  Tailscale). Ele é o **subnet router**.
- **PC-EXTERNO**: notebook onde o motor do V.I.G.I.A. roda.
- **CAM**: câmera IP. Ela não roda Tailscale no Cenário B.

---

## 4. Pré-requisitos

Antes de começar, confirme:

- [ ] A câmera já abre no PC-CAMERA pelo IP local (ex.: `http://192.168.1.12:8080/video`
      ou VLC com `rtsp://192.168.1.12:554/...`).
- [ ] Você sabe o IP da câmera e a máscara da rede (`ipconfig` no PC-CAMERA).
- [ ] Você tem acesso ao roteador da rede da câmera (para reservar o IP).
- [ ] O PC-CAMERA vai ficar ligado e conectado nessa rede durante o uso.
- [ ] Você consegue instalar programas com permissão de administrador nos dois PCs.
- [ ] Você vai usar **a mesma conta Tailscale** nos dois PCs.

Conta Tailscale: https://tailscale.com/

Console de administração: https://login.tailscale.com/admin/machines

O plano gratuito atende bem para uso pessoal/demonstração.

---

## Cenário A — câmera é um celular Android (IP Webcam)

Use este caminho se a câmera for um celular rodando IP Webcam (ou app similar que
publique vídeo por HTTP/RTSP).

### A1. Instalar Tailscale no celular

1. Instale **Tailscale** pela Play Store.
2. Abra e faça login com a mesma conta que você usará no PC.
3. Autorize a criação da VPN.
4. No app, veja o IP `100.x.y.z` do celular. Anote.

### A2. Confirmar o IP Webcam

1. Abra o **IP Webcam** e inicie o servidor.
2. O app mostra uma URL parecida com:
   ```text
   http://192.168.0.15:8080
   ```
3. O endpoint de vídeo normalmente é:
   ```text
   http://192.168.0.15:8080/video
   ```

### A3. Instalar Tailscale no PC-EXTERNO

1. Baixe em https://tailscale.com/download/windows.
2. Instale, abra o ícone na bandeja e clique em **Log in**.
3. Faça login com a mesma conta.
4. Confirme que o celular aparece:
   ```powershell
   tailscale status
   ```

### A4. Testar

No PC-EXTERNO, usando o IP `100.x.y.z` do celular:

```powershell
ping 100.x.y.z
Test-NetConnection 100.x.y.z -Port 8080
```

Se o teste de porta der `TcpTestSucceeded : True`, abra no navegador:

```text
http://100.x.y.z:8080/video
```

### A5. Rodar o V.I.G.I.A.

```bat
cd C:\caminho\para\Mandagasqueiros_VIGIA
.\iniciar-ao-vivo.bat http://100.x.y.z:8080/video celular-hotel https://vigia-jade-nine.vercel.app
```

> **Cuidados com o celular**
> - Mantenha o celular carregando.
> - Desative a otimização de bateria para o **IP Webcam** e para o **Tailscale**.
> - Se o Android matar o app em segundo plano, use a opção “manter tela ligada” do
>   IP Webcam ou deixe a tela ativa durante a demonstração.
> - O celular pode estar em 4G/5G: o Tailscale funciona por cima da internet móvel.

---

## Cenário B — câmera IP fixa (subnet router)

Use este caminho para câmeras que não rodam aplicativos: Tapo, Intelbras, Hikvision,
câmeras RTSP, etc.

### B1. Descobrir o IP e a faixa da rede

No **PC-CAMERA** (o que está na mesma rede da câmera), abra o PowerShell:

```powershell
ipconfig
```

Exemplo de saída:

```text
Adaptador de Rede sem Fio Wi-Fi:
   Endereço IPv4. . . . . . . . . : 192.168.1.50
   Máscara de Sub-rede . . . . . . : 255.255.255.0
   Gateway Padrão. . . . . . . . . : 192.168.1.1
```

Isso significa:

- Rede local: `192.168.1.0/24`
- Câmera (exemplo): `192.168.1.12`
- Rota que você vai anunciar no Tailscale: `192.168.1.0/24`

Confirme que o PC-CAMERA alcança a câmera:

```powershell
ping 192.168.1.12
```

Se a câmera for HTTP/MJPEG:

```powershell
Test-NetConnection 192.168.1.12 -Port 8080
```

Se for RTSP:

```powershell
Test-NetConnection 192.168.1.12 -Port 554
```

> Se você não souber o IP da câmera, veja a lista de clientes no roteador ou rode
> `arp -a` no PC-CAMERA. O aplicativo da câmera também costuma mostrar a URL.

### B2. Reservar o IP da câmera no roteador

Faça isso **antes** de configurar o Tailscale:

1. Entre no painel do roteador (normalmente `http://192.168.1.1`).
2. Procure **DHCP Reservation**, **Reserva de IP** ou **Endereço fixo**.
3. Reserve o IP `192.168.1.12` para o MAC da câmera.
4. Se preferir, configure IP fixo direto na câmera, fora da faixa do DHCP.

Sem isso, a câmera pode pegar outro IP ao reiniciar e a rota continuar apontando
para o endereço antigo.

### B3. Criar a conta Tailscale

1. Acesse https://tailscale.com/ e clique em **Get started**.
2. Entre com Google, Microsoft, GitHub ou e-mail.
3. Guarde a conta: você vai usar a mesma nos dois PCs.

### B4. Instalar Tailscale no PC-CAMERA

1. Baixe o instalador para Windows:
   - https://tailscale.com/download/windows
   - Link direto: https://pkgs.tailscale.com/stable/tailscale-setup-latest.exe
2. Execute o instalador.
3. Clique no ícone do Tailscale na bandeja do Windows.
4. Clique em **Log in** e autentique no navegador.
5. Confirme no PowerShell:

```powershell
tailscale status
tailscale ip -4
```

Anote o IP `100.x.y.z` do PC-CAMERA.

> Se o comando `tailscale` não for reconhecido, use o caminho completo:
> ```powershell
> & "C:\Program Files\Tailscale\tailscale.exe" status
> & "C:\Program Files\Tailscale\tailscale.exe" ip -4
> ```

### B5. Ativar o encaminhamento de pacotes no Windows

O PC-CAMERA precisa repassar pacotes entre a interface do Tailscale e a rede local.
No Windows isso não vem ligado por padrão.

Abra o **PowerShell como Administrador** e rode:

```powershell
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters" `
  -Name "IPEnableRouter" -Value 1 -PropertyType DWord -Force
```

Reinicie o PC-CAMERA:

```powershell
Restart-Computer
```

Depois do reboot, confira:

```powershell
Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters" -Name "IPEnableRouter"
Get-NetIPInterface | Select-Object ifAlias, AddressFamily, Forwarding
```

O valor deve ser `1`, e as interfaces IPv4 devem aparecer com `Forwarding : Enabled`.

> Se `Forwarding` continuar `Disabled`, rode como administrador:
> ```powershell
> Get-NetIPInterface -AddressFamily IPv4 | Set-NetIPInterface -Forwarding Enabled
> ```
> e confira novamente. Em alguns casos é preciso reiniciar de novo.

### B6. Anunciar a rota da câmera

Ainda no PC-CAMERA:

```powershell
tailscale set --advertise-routes=192.168.1.0/24
```

Troque `192.168.1.0/24` pela faixa que você descobriu no B1.

> Em versões mais antigas do Tailscale, o comando pode ser:
> ```powershell
> tailscale up --advertise-routes=192.168.1.0/24
> ```
> Prefira `tailscale set` se ele existir.

Confira:

```powershell
tailscale status
```

O PC-CAMERA deve aparecer como node da sua tailnet. No console web, ele vai ganhar
um selo **Subnets**.

### B7. Aprovar a rota no console do Tailscale

1. Abra https://login.tailscale.com/admin/machines
2. Localize o PC-CAMERA (use o filtro `property:subnet` se precisar).
3. Clique no menu `...` → **Edit route settings**.
4. Marque a caixa `192.168.1.0/24`.
5. Clique em **Save**.

> Aprove também em **Disable key expiry** nas opções do PC-CAMERA. Assim ele não
> pede login de novo no meio de uma demonstração. Isso é seguro para um dispositivo
> seu que fica fixo na rede da câmera.

### B8. Instalar Tailscale no PC-EXTERNO

1. Baixe e instale o Tailscale no notebook que roda o V.I.G.I.A.
2. Faça login com **a mesma conta**.
3. Confirme que os dois aparecem:

```powershell
tailscale status
```

No Windows, as rotas de sub-rede são aceitas automaticamente. Se houver uma opção
**Use Tailscale subnets** no menu do Tailscale, deixe marcada.

### B9. Testar a conexão

No **PC-EXTERNO**, que deve estar em outro Wi-Fi/rede:

```powershell
tailscale ping 100.x.y.z
```

(substitua pelo IP Tailscale do PC-CAMERA)

Depois teste a rota até a câmera:

```powershell
ping 192.168.1.12
Test-NetConnection 192.168.1.12 -Port 8080
```

Para RTSP, troque a porta para `554`.

Se a porta abrir, teste o vídeo:

```powershell
curl.exe --max-time 5 -o NUL http://192.168.1.12:8080/video
```

Ou abra no navegador:

```text
http://192.168.1.12:8080/video
```

> O `ping` pode falhar se a câmera bloquear ICMP, mesmo com o HTTP funcionando.
> O teste definitivo é a porta e o vídeo.

### B10. Rodar o V.I.G.I.A. com a URL original

No PC-EXTERNO:

```bat
cd C:\caminho\para\Mandagasqueiros_VIGIA
.\iniciar-ao-vivo.bat http://192.168.1.12:8080/video celular-hotel https://vigia-jade-nine.vercel.app
```

Para RTSP:

```bat
.\iniciar-ao-vivo.bat rtsp://192.168.1.12:554/stream1 celular-hotel https://vigia-jade-nine.vercel.app
```

O terceiro parâmetro é opcional; ele inicia a ponte para a Vercel. O token
`VIGIA_INGEST_TOKEN` precisa estar configurado no Windows, como descrito em
`docs/GUIA_AO_VIVO_VERCEL.md`.

**A URL da câmera continua sendo `192.168.1.12`.** O Tailscale só transporta os
pacotes até o PC-CAMERA, que repassa para a câmera.

---

## 5. Ajuste de banda e latência

O Tailscale adiciona criptografia e pode passar por um relay (DERP) quando não
consegue conexão direta. Para vídeo, isso pode aumentar a latência.

- Prefira `640x480` e `10 fps` se a rede estiver instável.
- O launcher usa `1280x720` e `30 fps` por padrão. Para reduzir, rode o motor
  manualmente com os flags `--resolucao 640x480 --fps-alvo 10`, mantendo a API e a
  ponte já iniciadas.
- Teste com `tailscale ping 100.x.y.z`: se aparecer `direct`, melhor; se aparecer
  `relay`, a conexão está passando por um servidor da Tailscale.
- Para MJPEG, o consumo é maior que RTSP. RTSP costuma ser mais eficiente.

Exemplo de motor manual com resolução menor:

```powershell
$env:VIGIA_API_URL="http://127.0.0.1:8000"
$env:VIGIA_CAMERA_ID="mesa-ao-vivo"

python demo_integrada_v3.py `
  --video "http://192.168.1.12:8080/video" `
  --fonte camera `
  --calib-nome celular-hotel `
  --modelo yolo26n.pt `
  --largura-carga 0.6 `
  --resolucao 640x480 `
  --fps-alvo 10 `
  --backend-camera auto `
  --saida saida/demo-api `
  --dump `
  --api-url http://127.0.0.1:8000 `
  --camera-id mesa-ao-vivo
```

---

## 6. Conflito de sub-redes (muito importante)

O Tailscale só consegue rotear `192.168.1.12` para a câmera se o PC-EXTERNO **não
estiver usando a mesma faixa** na rede local dele.

Exemplo de problema:

```text
Rede da câmera:        192.168.1.0/24
Wi-Fi do PC-EXTERNO:   192.168.1.0/24  ← conflito
```

Nesse caso, o PC-EXTERNO tenta acessar `192.168.1.12` na própria rede local e nunca
chega na câmera. Soluções:

1. Use outro Wi-Fi no PC-EXTERNO (ex.: `192.168.0.x` ou `10.x.x.x`).
2. Mude a faixa do roteador da câmera para `192.168.50.0/24`, ajuste o IP da câmera
   e anuncie `192.168.50.0/24`.
3. Se a câmera for um celular, use o Cenário A com o IP `100.x.y.z`.

Para conferir a rota no Windows:

```powershell
route print
tracert 192.168.1.12
```

---

## 7. Firewall do Windows

Se o `tailscale ping` funciona, mas o `ping 192.168.1.12` ou a porta da câmera não:

1. No PC-CAMERA, confira se a rede Wi-Fi está como **Privada**:
   ```powershell
   Get-NetConnectionProfile
   ```
2. Teste temporariamente com o firewall desligado **apenas para diagnóstico**:
   ```powershell
   Set-NetFirewallProfile -Profile Private -Enabled False
   ```
   Se funcionar, reative e crie regras específicas:
   ```powershell
   Set-NetFirewallProfile -Profile Private -Enabled True
   ```
3. Verifique também se o roteador da câmera tem isolamento de clientes (AP isolation)
   ou firewall bloqueando comunicação entre dispositivos.

> Não deixe o firewall desligado permanentemente. Use apenas para descobrir se ele
> é a causa.

---

## 8. Segurança e ACL

Se você nunca alterou **Access Controls** no Tailscale, a política padrão permite que
os dispositivos da sua tailnet se comuniquem. Para uso pessoal, costuma ser
suficiente.

Se você usa ACLs restritivas, libere a faixa da câmera. Exemplo de regra no formato
novo (`grants`), que deve ser **mesclada** com a sua política existente, não
substituída às cegas:

```json
{
  "grants": [
    {
      "src": ["autogroup:member"],
      "dst": ["192.168.1.0/24"],
      "ip": ["*:*"]
    }
  ]
}
```

Cuidados:

- A câmera costuma ser HTTP sem senha. Qualquer dispositivo da sua tailnet que
  tenha permissão de rede consegue acessá-la.
- Restrinja a ACL ao seu usuário/dispositivo, se tiver outras pessoas na tailnet.
- **Não use Tailscale Funnel** para expor a câmera na internet pública. Funnel serve
  para publicar serviços; aqui você quer acesso privado.
- Não faça port forwarding da câmera no roteador. O Tailscale elimina essa
  necessidade.

---

## 9. Manter funcionando

- **PC-CAMERA sempre ligado**: desative suspensão.
  ```powershell
  powercfg /change standby-timeout-ac 0
  powercfg /change monitor-timeout-ac 0
  ```
- Se for notebook, configure a tampa para “não fazer nada” ao fechar.
- **Tailscale no boot**: o cliente do Windows já inicia com o sistema; confirme nas
  configurações do app.
- **Desative a expiração de chave** do PC-CAMERA no console, para não precisar
  reautenticar durante o uso.
- **Reserve o IP da câmera** no DHCP (passo B2).
- Prefira um mini PC ou Raspberry Pi como PC-CAMERA; um notebook que suspende pode
  derrubar a conexão.

---

## 10. Diagnóstico rápido

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `tailscale status` não mostra o outro PC | Contas diferentes ou Tailscale desconectado | Use a mesma conta e confira o login nos dois |
| `tailscale ping 100.x` falha | Firewall/rede bloqueando UDP, node offline, relay indisponível | Confira se o Tailscale está ativo; teste `tailscale netcheck` |
| `tailscale ping` funciona, `ping 192.168.1.12` falha | Rota não aprovada, IP forwarding desligado ou faixa errada | Revise B5, B6 e B7; confira `Get-NetIPInterface` |
| `ping` funciona, mas a porta 8080/554 falha | Serviço da câmera, porta errada ou firewall | Teste no PC-CAMERA primeiro; confira a URL/porta |
| Funciona no PC-CAMERA e não no PC-EXTERNO | Rota não aceita, ACL ou conflito de sub-rede | Confira B8, seção 6 e ACL |
| Funcionava e parou sozinho | IP da câmera mudou, PC-CAMERA dormiu ou chave expirou | Reserva DHCP, energia e “Disable key expiry” |
| Muito lento ou travando | Conexão via relay/DERP ou link ruim | `tailscale ping` mostra `relay`; reduza resolução/FPS |
| Vídeo não abre no motor, mas abre no navegador | Codec/RTSP, autenticação ou backend do OpenCV | Teste com VLC/ffplay e ajuste `--backend-camera` |
| Descoberta automática da câmera não funciona | Tailscale não transporta broadcast/multicast | Adicione a câmera pelo IP, não pela descoberta |

Comandos úteis no PC-EXTERNO:

```powershell
tailscale status
tailscale ip -4
tailscale ping 100.x.y.z
tailscale netcheck
ping 192.168.1.12
Test-NetConnection 192.168.1.12 -Port 8080
curl.exe --max-time 5 -o NUL http://192.168.1.12:8080/video
```

---

## 11. Checklist final

- [ ] IP da câmera reservado no roteador.
- [ ] PC-CAMERA na mesma rede da câmera, ligado e sem suspender.
- [ ] Tailscale instalado e logado nos dois PCs, na mesma conta.
- [ ] IP forwarding ligado no PC-CAMERA (Windows) e PC reiniciado.
- [ ] Rota `192.168.1.0/24` anunciada e **aprovada** no console.
- [ ] `tailscale ping` do PC-EXTERNO para o PC-CAMERA funciona.
- [ ] `ping 192.168.1.12` e a porta da câmera funcionam no PC-EXTERNO.
- [ ] URL usada no `iniciar-ao-vivo.bat` é a mesma de antes (`192.168.1.12`).
- [ ] `VIGIA_INGEST_TOKEN` configurado e ponte apontando para a Vercel.
- [ ] `/api/live` na Vercel mostra `frame` e `snapshot_url` quando o motor está ativo.

---

## Apêndice A — Raspberry Pi/Linux como subnet router

Se o PC-CAMERA for um Raspberry Pi ou outra máquina Linux:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Ative o encaminhamento de pacotes:

```bash
echo 'net.ipv4.ip_forward = 1' | sudo tee -a /etc/sysctl.d/99-tailscale.conf
echo 'net.ipv6.conf.all.forwarding = 1' | sudo tee -a /etc/sysctl.d/99-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
```

Anuncie a rota:

```bash
sudo tailscale set --advertise-routes=192.168.1.0/24
```

Depois aprove a rota no console (B7). No cliente Linux que for acessar a câmera,
pode ser necessário aceitar rotas:

```bash
sudo tailscale set --accept-routes
```

---

## Apêndice B — Alternativa com roteador de viagem

Roteadores GL.iNet e alguns modelos com Tailscale integrado podem fazer o papel de
subnet router sem um PC dedicado:

1. Configure o Tailscale no painel do roteador.
2. Anuncie a sub-rede `192.168.1.0/24` (ou a faixa usada por ele).
3. Aprove a rota no console.

É útil quando a câmera e o roteador ficam no mesmo local e você não quer deixar um
PC ligado.

---

## Observação final sobre o V.I.G.I.A.

O fluxo público continua o mesmo:

```text
câmera (192.168.x.y)
  → PC-EXTERNO/motor (via Tailscale)
  → API local 127.0.0.1:8000
  → ponte Python
  → Redis/Blob na Vercel
  → site público
```

O Tailscale entra **somente** entre o PC-EXTERNO e a rede da câmera. A Vercel não
precisa de Tailscale, e o navegador que abre o site público também não.
