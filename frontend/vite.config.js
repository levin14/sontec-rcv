import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Versión de SONTEC: se toma de package.json («version») y se inyecta en el código como
// __APP_VERSION__ (la muestra el login). Así hay un solo lugar donde actualizarla.
const { version } = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf-8'));

// Config de Vite para el frontend React de SONTEC
export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
  define: { __APP_VERSION__: JSON.stringify(version) },
});
