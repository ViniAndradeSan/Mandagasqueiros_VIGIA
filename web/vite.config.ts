import { defineConfig } from 'vite';

// Proxy local: no notebook da mesa o site roda em http://127.0.0.1:5173 e fala
// com a API do motor em 127.0.0.1:8000 pela MESMA origem (sem CORS e sem
// expor a porta 8000). No link publico da Vercel isso nao e usado.
const apiProxy = {
  '/api/v1': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
};

export default defineConfig({
  build: {
    target: 'es2020',
    cssMinify: 'lightningcss',
  },
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
});
