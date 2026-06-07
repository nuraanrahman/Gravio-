import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev proxy: the SPA calls "/api/..." and Vite forwards it to the FastAPI
// backend, so there's no CORS configuration needed in either dev or prod
// (in prod, nginx performs the same proxy — see frontend/Dockerfile + nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
