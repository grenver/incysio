import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Proxy API + uploaded images to the FastAPI backend so the frontend can use
// same-origin relative URLs (/api/..., /uploads/...) with no CORS friction.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/uploads": "http://localhost:8000",
    },
  },
});
