# Inspeção visual da API em localhost

Browser local em http://127.0.0.1:8000, sem exposição externa. Reutilizada a API existente, preservando as runs em RAM.

- Dashboard carregou e executou polling: API conectada, seleção de execução funcional. Selecionada explicitamente etapa1-yolo-synthetic / 7b10cb8a-255a-48fd-9c8d-629e9caddac7.
- Estado exibido: Execução encerrada, em laranja, com texto Não interpretar o último resultado como risco atual; contadores atuais vazios. Nenhuma indicação enganosa de segurança atual.
- Três eventos visíveis, frames 877/519/423, IDs 5/12/5 e links de clipes com run_id correto. Métricas: 960 frames, 11 FPS, 3 alertas do motor.
- Capturas dashboard.png e dashboard-metrics.png mostram layout legível, sem sobreposição/corte crítico. Rodapé explicita limitações e IDs de rastreamento.
- Swagger carregou versão 0.4.0, OAS 3.1, rotas e schemas. Expandido health, Try it out e Execute: resposta real HTTP 200 com status=ok e service=vigia-api. Capturas swagger.png, swagger-health.png e swagger-response.png.
- browser-console.json registrou zero mensagens warn/error nas duas páginas durante esta inspeção. Houve prova funcional de JavaScript pelo polling, seleção e requisição Swagger; isto não cobre todos os fluxos possíveis.
- Links foram conferidos na UI e os downloads reais foram exercitados por HTTP nas evidências originais e nas novas verificações, com tamanho, SHA-256 e tipo de mídia. Não se afirma compatibilidade de reprodução MPEG-4 Part 2 em todos os navegadores.

Não foi testado celular, vibração, rede externa ou câmera ao vivo. Nenhuma mudança em frontend, autenticação ou segurança foi feita.
