# Teste sintético sem confirmação por run

O usuário autorizou este modo em 02/12/2026. A autorização aplica-se ao teste com figuras geradas: azul = worker-a, vermelho = worker-b. Não equivale a reconhecimento de uma pessoa real nem a confirmação humana de uma associação operacional.

O gerador produz uma nova entrada gravada de 120 segundos, 1800 frames a 15 FPS. As figuras permanecem em posições controladas. Câmera, carga, renderização e motor originais são preservados. Não há loop do vídeo antigo, pausa, reaproveitamento de run encerrada ou extensão de timeout de autenticação. A calibração original compatível com a câmera sintética é copiada sem alteração; este teste não aprova precisão geométrica ou qualidade de risco.

O observador inicia uma única run com câmera nova, executa YOLO real em CUDA e identifica as cores nas caixas detectadas. Exige dois IDs distintos, não negativos, pelo menos 15 amostras e intervalo de 30 frames. Ambiguidade, perda ou mudança após associação bloqueiam o teste; não há reassociação nem tentativa automática de nova run. O estado é reconsultado antes e depois de cada verificação HTTP. Uma captura é marcada explicitamente como teste automático sem confirmação humana.

O harness cria três contas e grants apenas no ambiente do processo Next. Senhas, hashes, segredo da sessão e bindings são efêmeros. Não executa o provisionador operacional, não escreve `.env.local` nem `.demo-credentials.json`. A API FastAPI local e a inferência são reais. O Redis externo também é real: uma ponte REST restrita a loopback acrescenta um prefixo exclusivo às chaves e encaminha os mesmos scripts Lua da aplicação, sem simular estado. Somente GET, SET de revogação e os dois scripts Lua exatos são aceitos. Ao final, as chaves registradas são removidas individualmente e a ausência é comprovada. Não há KEYS ou FLUSH.

Para reproduzir, com API isolada em 127.0.0.1:8014, Redis privado já configurado, build Next válido e nenhum motor concorrente, crie um diretório novo sob `reports/etapa4-associacao`. A partir da raiz do repositório:

```powershell
$autoFolder = Join-Path (Get-Location) ('reports/etapa4-associacao/auto-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $autoFolder | Out-Null
.venv-engine/Scripts/python.exe reports/etapa4-associacao/auto_scene.py preview $autoFolder
if ($LASTEXITCODE -ne 0) { throw 'Preview recusado; nenhuma run iniciada' }
.venv-engine/Scripts/python.exe reports/etapa4-associacao/auto_scene.py render $autoFolder
if ($LASTEXITCODE -ne 0) { throw 'Render recusado; nenhuma run iniciada' }
Push-Location frontend
try {
  node --conditions=react-server --import tsx tests/synthetic-auto-integration.ts $autoFolder
  if ($LASTEXITCODE -ne 0) { throw 'Consulte automatic-result.json; nenhuma repetição automática' }
} finally { Pop-Location }
```

Não há pedido de confirmação por run neste caminho. A execução recusa diretório já iniciado, contas operacionais existentes, Redis não configurado, porta ocupada ou fonte inválida. O motor percorre o vídeo finito até o encerramento natural. A porta local do Next é 3146 e o processo é encerrado pelo próprio teste.

O cliente de teste transporta explicitamente o cookie Secure por HTTP de loopback. Portanto, esse resultado não comprova funcionamento do navegador em HTTPS. Não foi iniciado deploy, túnel ou Etapa 5. A associação humana supervisionada anterior mantém seu histórico e não é marcada como concluída por este teste automático.
