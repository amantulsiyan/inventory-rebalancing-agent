import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// /api requests are proxied to the FastAPI backend
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://localhost:8000" } },
  // pdfmake and its fonts (~850 KB each) are lazy chunks loaded only on "Download PDF"
  build: { chunkSizeWarningLimit: 1000 },
});
