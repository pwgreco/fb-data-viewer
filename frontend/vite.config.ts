import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

const backend = 'http://127.0.0.1:8765';

export default defineConfig({
  plugins: [svelte()],
  build: {
    outDir: '../src/fbviewer/static',
    emptyOutDir: true,
  },
  server: {
    proxy: {
      '/api': backend,
      '/file': backend,
      '/thumb': backend,
    },
  },
});
