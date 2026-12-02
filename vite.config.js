import { defineConfig } from 'vite';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  root: 'frontend',
  base: '/studio/',
  plugins: [tailwindcss()],
  build: { outDir: '../frontend-dist', emptyOutDir: true },
});
