import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const STAND_PROGRAM = 'http://127.0.0.1:8791';

export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/state': { target: STAND_PROGRAM, changeOrigin: true },
      '/command': { target: STAND_PROGRAM, changeOrigin: true },
      '/sessions': { target: STAND_PROGRAM, changeOrigin: true },
    },
  },
});
