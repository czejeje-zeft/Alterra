import { defineConfig } from 'vite';

export default defineConfig({
  server: {
    host: '127.0.0.1',
    port: 5173,
    fs: { strict: false },
  },
  build: {
    target: 'esnext',
    chunkSizeWarningLimit: 3500,
  },
  optimizeDeps: {
    exclude: ['@dimforge/rapier3d-compat'],
    esbuildOptions: {
      target: 'esnext',
    },
  },
});
