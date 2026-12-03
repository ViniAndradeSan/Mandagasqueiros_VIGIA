# V.I.G.I.A. — site da demo

Front público (Vite + TypeScript) servido na Vercel, com replay das câmeras
processadas e cartão ao vivo alimentado pela ponte PC → Vercel.

## Decisões registradas

- **B5 — `ine.mp4` (02/12):** nenhuma pessoa entrou em zona vermelha/amarela
  (100% `g`, `lv=green`, 0 alertas). Cena tratada como **"sem alerta (correto)"**;
  `startAt_s = 7` (trecho com 2 pessoas visíveis). Não há falso negativo a esconder.

## URL de produção

- _(preencher no B9, só a URL de produção curta — nunca a de deployment)_

## Organização do projeto

Consulte `ESTRUTURA.md` para ver a divisão atual das pastas. Guias operacionais ficam em `docs/guias/`, planos em `docs/planos/` e materiais de demonstração em `docs/demos/`.

- Início rápido da API: `iniciar-api.bat`
- Demo com vídeo/câmera: `iniciar-demo-api.bat`
- Aplicativo desktop: `iniciar.bat`
- Fluxo ao vivo completo local: `iniciar-ao-vivo.bat 0 celular-hotel`
- Ponte para Vercel: `iniciar-ponte-vercel.bat https://SEU-SITE.vercel.app`
- Guia completo: `docs/GUIA_AO_VIVO_VERCEL.md`
