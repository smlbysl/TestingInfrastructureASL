import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import { defineConfig } from 'vite';

// npm run build -> asl_testing/ui/static (served by asl-ui; shipped with the Python package).
// npm run dev   -> http://localhost:5173 with /api forwarded to a running asl-ui (port 8765).
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  build: {
    outDir: path.resolve(__dirname, '../../asl_testing/ui/static'),
    emptyOutDir: true,
  },
  server: {
    proxy: { '/api': 'http://127.0.0.1:8765' },
  },
});
