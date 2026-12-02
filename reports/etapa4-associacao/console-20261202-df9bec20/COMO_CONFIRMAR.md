# Confirmação local preparada

O motor está parado. O operador não precisa abrir PowerShell nem iniciar Codex CLI.

1. Mantenha aberta a janela VIGIA de confirmação, atualmente em AGUARDANDO_SOLICITACAO_DA_RUN.
2. No chat, autorize o início somente com INICIAR_RUN_AGORA. Esta frase não confirma associação.
3. Depois da captura, confira a imagem que abrirá no visualizador local e os dados mostrados no terminal.
4. Digite diretamente no terminal CONFIRMO_ASSOCIACAO para autorizar essa associação ou CANCELAR para recusar. A solicitação dura 20 segundos. Nenhuma entrada antecipada é reaproveitada.
5. Aguarde a revalidação. Fechamento/minimização/seleção da console, mudança de track, stale, finished, expiração ou divergência impedem a escrita. Não há repetição automática.

O helper registra a decisão e não grava grants. O coordenador só chama o provisionador após validar o canal, a imagem e a run atual. Os hashes do canal são de dados públicos da solicitação e captura; não incluem segredos ou hashes de arquivos privados. Os testes de protocolo usam fixtures isolados, sem simular decisão no canal operacional.

Nenhuma run desta preparação foi iniciada. Nenhuma confirmação anterior tem validade aqui. A associação é de figuras sintéticas dentro de uma run, sem identidade física permanente. HTTPS e Etapa 5 permanecem fora desta preparação.
