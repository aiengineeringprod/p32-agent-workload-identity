import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API listens on 8000 inside Compose and on 8232 natively. For native development only, the proxy adds the
// operator key from P32_API_KEY, as nginx does in Compose. The key is never sent to the browser.
const target = process.env.P32_API_URL || "http://127.0.0.1:8232";
const apiKey = process.env.P32_API_KEY || "";

const api = {
  target,
  changeOrigin: true,
  configure: (proxy: { on: (event: string, handler: (request: { setHeader: (k: string, v: string) => void }) => void) => void }) => {
    proxy.on("proxyReq", (request) => {
      if (apiKey) request.setHeader("X-API-Key", apiKey);
    });
  },
};
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/.well-known"].map((path) => [
    path,
    path === "/api" ? api : { target, changeOrigin: true },
  ]),
);

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
