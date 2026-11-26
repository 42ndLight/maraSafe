import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import http from 'http';
import path from 'path';
import {defineConfig} from 'vite';

function isDjangoHealthUp(port: number): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(
      {hostname: '127.0.0.1', port, path: '/api/health/', timeout: 400},
      (res) => {
        resolve(res.statusCode === 200);
        res.resume();
      },
    );
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

export default defineConfig(async () => {
  let apiTarget = process.env.VITE_API_TARGET;
  if (!apiTarget) {
    const port8000IsDjango = await isDjangoHealthUp(8000);
    const port8001IsDjango = !port8000IsDjango && (await isDjangoHealthUp(8001));
    apiTarget = port8001IsDjango ? 'http://127.0.0.1:8001' : 'http://127.0.0.1:8000';
  }

  return {
    root: __dirname,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    build: {
      outDir: path.resolve(__dirname, '../dist'),
      emptyOutDir: true,
    },
    server: {
      port: 3000,
      host: '0.0.0.0',
      hmr: process.env.DISABLE_HMR !== 'true',
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
