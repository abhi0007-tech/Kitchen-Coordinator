import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

export default defineConfig(({ mode }) => {
  const publicEnv = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)), 'VITE_');
  for (const name of Object.keys(publicEnv)) {
    if (name !== 'VITE_API_BASE_URL') throw new Error(`Unsupported public variable ${name}. Keep credentials in the backend environment.`);
  }
  const base = publicEnv.VITE_API_BASE_URL || '/api';
  try {
    const url = new URL(base, 'https://app.example');
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) throw new Error();
  } catch {
    throw new Error('VITE_API_BASE_URL must be an API path or URL without credentials, query, or fragment.');
  }
  return {
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
  };
});
