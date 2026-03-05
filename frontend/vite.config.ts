import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        // docker-compose 환경: service명 'backend'로 접근
        // 로컬 직접 실행: VITE_BACKEND_URL=http://localhost:8000
        target: process.env.VITE_BACKEND_URL ?? "http://backend:8000",
        changeOrigin: true,
      },
    },
  },
});
