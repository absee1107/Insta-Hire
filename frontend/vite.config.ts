import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const CONFIG_DIR = path.dirname(fileURLToPath(import.meta.url));

function readDevApiKey(): string {
  const candidates = [
    path.resolve(CONFIG_DIR, "../backend/.env"),
    path.resolve(CONFIG_DIR, "../.env"),
  ];
  for (const envPath of candidates) {
    if (!fs.existsSync(envPath)) continue;
    const lines = fs.readFileSync(envPath, "utf-8").split(/\r?\n/);
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith("#") || !trimmed.startsWith("API_KEY=")) continue;
      const rawVal = trimmed.slice("API_KEY=".length).split("#")[0].trim();
      const unquoted = rawVal.replace(/^["']|["']$/g, "");
      if (unquoted) return unquoted;
    }
  }
  return process.env.API_KEY?.trim() || "";
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendUrl = env.VITE_BACKEND_URL || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: backendUrl,
          changeOrigin: true,
          configure: (proxy) => {
            proxy.on("proxyReq", (proxyReq, req) => {
              if (mode === "development" && !(req.url || "").startsWith("/api/v1/auth/")) {
                const liveApiKey = readDevApiKey();
                if (liveApiKey) {
                  proxyReq.setHeader("x-api-key", liveApiKey);
                }
              }
            });
          },
        },
      },
    },
    test: {
      environment: "jsdom",
      globals: true,
      setupFiles: "./src/test-setup.ts",
      include: ["src/**/*.{test,spec}.{ts,tsx}"],
    },
  };
});
