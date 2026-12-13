import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built into ../app_dist, which the FastAPI server serves at /app/ (see main.py).
export default defineConfig({
  plugins: [react()],
  base: "/app/",
  build: { outDir: "../app_dist", emptyOutDir: true, target: "es2020" },
  server: { proxy: { "/api": "http://localhost:8080" } },
});
