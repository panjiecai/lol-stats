import { defineConfig } from "vite"
import vue from "@vitejs/plugin-vue"
import { fileURLToPath } from "node:url"

const root = fileURLToPath(new URL(".", import.meta.url))

export default defineConfig({
  root: fileURLToPath(new URL("./site", import.meta.url)),
  plugins: [vue()],
  base: "./",
  build: {
    outDir: fileURLToPath(new URL("./relay/web", import.meta.url)),
    emptyOutDir: true,
    target: "es2020",
    assetsInlineLimit: 4096,
  },
  server: {
    port: 1430,
    strictPort: true,
    fs: { allow: [root] },
  },
})
