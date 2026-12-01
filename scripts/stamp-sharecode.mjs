// 构建后给静态资源贴上分享码。
//
// 平台的分享门禁同时管着 /assets/*：没有 cookie 时直接 403。
// 正常浏览器打开过一次入口页就有 cookie，但无痕模式、禁用 cookie、
// 或者某些内置浏览器不认 SameSite=None 的 cookie 时，JS 会 403、页面直接白屏。
// 入口页本身是靠 ?sharecode= 进的，把同一个码贴到资源地址上，就不依赖 cookie 了。

import { readdir, readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"

const CODE = process.env.SHARE_CODE || "OM76PWU2EG"
const HERE = path.dirname(fileURLToPath(import.meta.url))
const WEB = path.join(HERE, "..", "relay", "web")
const ASSETS = path.join(WEB, "assets")

const suffix = `?sharecode=${CODE}`

function stamp(text) {
  return text
    // index.html 里的 ./assets/xxx.js|css
    .replace(/(["'(])(\.?\/?assets\/[A-Za-z0-9._-]+\.(?:js|css|webp|png|jpe?g|svg|woff2?))(?=["')])/g,
      (_all, quote, url) => `${quote}${url}${suffix}`)
    // 打包后的 chunk 里，图片可能只剩裸文件名
    .replace(/(["'(])(champions-[A-Za-z0-9_-]+\.webp)(?=["')])/g,
      (_all, quote, url) => `${quote}${url}${suffix}`)
}

const htmlPath = path.join(WEB, "index.html")
const html = await readFile(htmlPath, "utf8")
await writeFile(htmlPath, stamp(html))

let touched = 0
for (const name of await readdir(ASSETS)) {
  if (!/\.(js|css)$/.test(name)) continue
  const target = path.join(ASSETS, name)
  const before = await readFile(target, "utf8")
  const after = stamp(before)
  if (after !== before) {
    await writeFile(target, after)
    touched += 1
  }
}

console.log(`[stamp] index.html + ${touched} 个资源已带上 sharecode=${CODE}`)
