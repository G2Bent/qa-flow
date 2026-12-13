import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  root: here,
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      // 前端只认相对路径 /api，端口和后端地址不进业务代码
      "/api": { target: process.env.API_ORIGIN ?? "http://localhost:4000", changeOrigin: true },
    },
  },
  build: { outDir: path.resolve(here, "dist"), emptyOutDir: true },
});