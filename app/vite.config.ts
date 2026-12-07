import { defineConfig } from "vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import viteReact from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import tsConfigPaths from "vite-tsconfig-paths";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  worker: { format: "es" },
  plugins: [
    tsConfigPaths(),
    tanstackStart({
      server: { entry: "server" },
      pages: [
        { path: "/" },
        { path: "/decrypt" },
        { path: "/text" },
        { path: "/keys" },
        { path: "/about" },
      ],
      prerender: { enabled: true, autoStaticPathsDiscovery: false, crawlLinks: false },
      sitemap: { enabled: false },
    }),
    viteReact(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      injectRegister: null,
      devOptions: { enabled: false },
      manifest: false,
      filename: "sw.js",
      outDir: "dist/client",
      workbox: {
        navigateFallback: null,
        globPatterns: ["**/*.{js,css,svg,png,ico,woff,woff2,wasm,webmanifest}"],
        maximumFileSizeToCacheInBytes: 8 * 1024 * 1024,
        runtimeCaching: [
          {
            urlPattern: ({ request }) => request.mode === "navigate",
            handler: "NetworkFirst",
            options: { networkTimeoutSeconds: 4 },
          },
        ],
      },
    }),
  ],
});
