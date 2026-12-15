import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: { outDir: process.env.VITE_SERVER ? "dist-phone" : "dist" },
  server: { proxy: { "/api": "http://127.0.0.1:8020" } },
});
