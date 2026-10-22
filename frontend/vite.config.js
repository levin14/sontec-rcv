import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
// Config de Vite para el frontend React de SONTEC-RCV
export default defineConfig({ plugins: [react()], server: { port: 5173 } });
