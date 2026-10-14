import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_API_PROXY_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      // Cho phép mở web qua link Cloudflare Tunnel (xxx.trycloudflare.com) để gửi nhóm xem.
      // Vite mặc định chặn mọi tên miền lạ ngoài localhost.
      allowedHosts: [".trycloudflare.com"],
      proxy: {
        "/api": { target, changeOrigin: true },
        "/health": { target, changeOrigin: true },
      },
    },
    // `npm run share` chạy bản build ở cổng 4173; nó dùng lại proxy + allowedHosts ở trên.
    preview: {
      port: 4173,
    },
  };
});
