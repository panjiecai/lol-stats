// 机主电脑的中继服务 + 站点托管。
//
// 两条通道，优先走「反向长轮询」：
// 1) 反向通道：机主应用主动来 /__pull 领请求，执行完 POST /__result 送回。
//    不依赖 cloudflared，也就不会被快速隧道的 429 限流卡住，域名永远固定。
// 2) 隧道兜底：应用若登记过 cloudflared 地址，反向通道断开时退回直连转发。
//
// 网页与接口同源，不需要 ?api= 参数，也不会触发浏览器的本地网络权限提示。

import http from "node:http"
import { randomUUID } from "node:crypto"
import { readFile, stat } from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"

const PORT = Number(process.env.PORT || 3000)
const TOKEN = process.env.RELAY_TOKEN || "lol-stats-owner-OM76PWU2EG"

/** 隧道地址 3 分钟没续约就判失效 */
const TUNNEL_TTL_MS = 180_000
const PROXY_TIMEOUT_MS = 40_000

/** 反向通道：一次 /__pull 最多挂 12 秒，避免被平台网关掐断 */
const PULL_HOLD_MS = 12_000
/** 访客请求等机主回结果的上限 */
const RESULT_TIMEOUT_MS = 38_000
/** 机主最近一次来领任务的时间，超过这个就算离线 */
const CHANNEL_ONLINE_MS = 18_000
const MAX_QUEUE = 64
const MAX_BATCH = 16

const HERE = path.dirname(fileURLToPath(import.meta.url))
const WEB_ROOT = path.join(HERE, "web")

/** @type {{url: string, at: number}} */
let tunnel = { url: "", at: 0 }

/** 待机主执行的请求：id -> {resolve, reject, timer} */
const pending = new Map()
/** 待领取的请求队列 */
const queue = []
/** 挂起中的 /__pull 连接 */
let waiters = []
let lastPullAt = 0

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET,POST,OPTIONS",
  "access-control-allow-headers": "content-type,x-relay-token",
  "cache-control": "no-store",
}

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".txt": "text/plain; charset=utf-8",
}

function sendJson(res, status, body) {
  res.writeHead(status, { ...CORS, "content-type": "application/json; charset=utf-8" })
  res.end(JSON.stringify(body))
}

function readBody(req, limit = 4 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    let size = 0
    const chunks = []
    req.on("data", (chunk) => {
      size += chunk.length
      if (size > limit) {
        reject(new Error("body too large"))
        req.destroy()
        return
      }
      chunks.push(chunk)
    })
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")))
    req.on("error", reject)
  })
}

function tunnelLive() {
  return Boolean(tunnel.url) && Date.now() - tunnel.at < TUNNEL_TTL_MS
}

function channelLive() {
  return lastPullAt > 0 && Date.now() - lastPullAt < CHANNEL_ONLINE_MS
}

function ownerOnline() {
  return channelLive() || tunnelLive()
}

/** 把排队的请求塞给挂起的 pull；没有挂起的连接就等它们来。 */
function flushQueue() {
  while (queue.length && waiters.length) {
    const waiter = waiters.shift()
    clearTimeout(waiter.timer)
    if (waiter.res.writableEnded || waiter.res.destroyed) continue
    const items = queue.splice(0, MAX_BATCH)
    try {
      waiter.res.writeHead(200, { ...CORS, "content-type": "application/json; charset=utf-8" })
      waiter.res.end(JSON.stringify({ ok: true, items }))
    } catch {
      // 访客已经断开就丢掉，别把中继带崩。
    }
  }
}

/** 访客请求 → 交给机主执行 → 等结果 */
function viaChannel(method, pathname, search) {
  return new Promise((resolve, reject) => {
    if (queue.length >= MAX_QUEUE) {
      reject(new Error("busy"))
      return
    }
    const id = randomUUID()
    const timer = setTimeout(() => {
      pending.delete(id)
      const index = queue.findIndex((item) => item.id === id)
      if (index >= 0) queue.splice(index, 1)
      reject(new Error("timeout"))
    }, RESULT_TIMEOUT_MS)
    pending.set(id, { resolve, reject, timer })
    queue.push({ id, method, path: pathname, search })
    flushQueue()
  })
}

async function proxyByTunnel(res, targetUrl) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), PROXY_TIMEOUT_MS)
  try {
    const upstream = await fetch(targetUrl, {
      signal: controller.signal,
      redirect: "follow",
      headers: { accept: "application/json", "user-agent": "lol-stats-relay/3" },
    })
    const buffer = Buffer.from(await upstream.arrayBuffer())
    res.writeHead(upstream.status, {
      ...CORS,
      "content-type": upstream.headers.get("content-type") || "application/json; charset=utf-8",
    })
    res.end(buffer)
  } catch (error) {
    const timeout = error?.name === "AbortError"
    sendJson(res, timeout ? 504 : 502, {
      ok: false,
      error: timeout ? "机主电脑响应超时（网络慢，或正在实时拉战绩）" : "中继连不上机主电脑",
      hint: "让机主确认 lol-stats 还开着；应用会自动重连，几秒后重试即可。",
    })
  } finally {
    clearTimeout(timer)
  }
}

/** 静态文件；找不到且不像资源文件时回 index.html（单页应用）。 */
async function serveStatic(res, pathname) {
  let rel = decodeURIComponent(pathname)
  if (rel === "/" || rel === "") rel = "/index.html"
  const target = path.join(WEB_ROOT, path.normalize(rel).replace(/^(\.\.[/\\])+/, ""))
  if (!target.startsWith(WEB_ROOT)) {
    sendJson(res, 403, { ok: false, error: "forbidden" })
    return
  }
  try {
    const info = await stat(target)
    if (!info.isFile()) throw new Error("not a file")
    const body = await readFile(target)
    const ext = path.extname(target).toLowerCase()
    res.writeHead(200, {
      ...CORS,
      "content-type": MIME[ext] || "application/octet-stream",
      "cache-control": ext === ".html" ? "no-store" : "public, max-age=3600",
    })
    res.end(body)
  } catch {
    if (path.extname(rel)) {
      res.writeHead(404, CORS)
      res.end("not found")
      return
    }
    try {
      const body = await readFile(path.join(WEB_ROOT, "index.html"))
      res.writeHead(200, { ...CORS, "content-type": MIME[".html"], "cache-control": "no-store" })
      res.end(body)
    } catch {
      sendJson(res, 503, { ok: false, error: "站点还没构建：缺少 relay/web/index.html" })
    }
  }
}

function authorized(req, url) {
  const fromHeader = req.headers["x-relay-token"]
  if (typeof fromHeader === "string" && fromHeader === TOKEN) return true
  return url.searchParams.get("token") === TOKEN
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`)

  if (req.method === "OPTIONS") {
    res.writeHead(204, CORS)
    res.end()
    return
  }

  // 机主应用来领任务：有活立刻给，没活挂 12 秒。
  if (url.pathname === "/__pull") {
    if (!authorized(req, url)) {
      sendJson(res, 403, { ok: false, error: "口令不对" })
      return
    }
    lastPullAt = Date.now()
    if (queue.length) {
      const items = queue.splice(0, MAX_BATCH)
      sendJson(res, 200, { ok: true, items })
      return
    }
    const waiter = { res, timer: null }
    waiter.timer = setTimeout(() => {
      waiters = waiters.filter((item) => item !== waiter)
      if (res.writableEnded || res.destroyed) return
      try {
        sendJson(res, 200, { ok: true, items: [], idle: true })
      } catch {
        // 连接已经被网关回收，下次领任务会重开。
      }
    }, PULL_HOLD_MS)
    waiters.push(waiter)
    req.on("close", () => {
      clearTimeout(waiter.timer)
      waiters = waiters.filter((item) => item !== waiter)
    })
    return
  }

  // 机主应用回结果
  if (url.pathname === "/__result") {
    if (!authorized(req, url)) {
      sendJson(res, 403, { ok: false, error: "口令不对" })
      return
    }
    try {
      const raw = await readBody(req)
      const body = JSON.parse(raw || "{}")
      const items = Array.isArray(body.items) ? body.items : []
      let done = 0
      for (const item of items) {
        const entry = pending.get(item?.id)
        if (!entry) continue
        pending.delete(item.id)
        clearTimeout(entry.timer)
        entry.resolve({
          status: Number(item.status) || 502,
          contentType: item.contentType || "application/json; charset=utf-8",
          body: typeof item.body === "string" ? item.body : JSON.stringify(item.body ?? {}),
        })
        done += 1
      }
      sendJson(res, 200, { ok: true, done })
    } catch (error) {
      sendJson(res, 400, { ok: false, error: String(error?.message || error) })
    }
    return
  }

  // 兼容旧的隧道登记（现在只是兜底通道）
  if (req.method === "POST" && url.pathname === "/__publish") {
    try {
      const raw = await readBody(req)
      const body = JSON.parse(raw || "{}")
      if (body.token !== TOKEN) {
        sendJson(res, 403, { ok: false, error: "口令不对" })
        return
      }
      const candidate = String(body.url || "").trim().replace(/\/+$/, "")
      if (!/^https?:\/\//i.test(candidate)) {
        sendJson(res, 400, { ok: false, error: "url 必须是 http(s) 地址" })
        return
      }
      tunnel = { url: candidate, at: Date.now() }
      sendJson(res, 200, { ok: true, url: candidate })
    } catch (error) {
      sendJson(res, 400, { ok: false, error: String(error?.message || error) })
    }
    return
  }

  if (url.pathname === "/__status") {
    sendJson(res, 200, {
      ok: true,
      live: ownerOnline(),
      channel: channelLive(),
      channelAgeSec: lastPullAt ? Math.round((Date.now() - lastPullAt) / 1000) : -1,
      tunnel: tunnelLive(),
      tunnelAgeSec: tunnel.at ? Math.round((Date.now() - tunnel.at) / 1000) : -1,
      queue: queue.length,
      waiters: waiters.length,
    })
    return
  }

  if (url.pathname.startsWith("/api/")) {
    if (channelLive()) {
      try {
        const result = await viaChannel(req.method || "GET", url.pathname, url.search)
        res.writeHead(result.status, { ...CORS, "content-type": result.contentType })
        res.end(result.body)
      } catch (error) {
        const timeout = String(error?.message) === "timeout"
        const busy = String(error?.message) === "busy"
        sendJson(res, timeout ? 504 : busy ? 429 : 502, {
          ok: false,
          error: timeout
            ? "机主电脑响应超时（可能正在实时拉战绩）"
            : busy
              ? "机主电脑正在处理太多请求，稍后再试"
              : "中继与机主电脑的通道断了",
          hint: "应用开着的话几秒内会自动恢复，刷新重试即可。",
        })
      }
      return
    }
    if (tunnelLive()) {
      await proxyByTunnel(res, `${tunnel.url}${url.pathname}${url.search}`)
      return
    }
    sendJson(res, 503, {
      ok: false,
      error: "机主电脑当前没连上（应用没开，或正在重连）",
      hint: "应用开着的话通常几秒内自动恢复，稍后刷新即可。",
    })
    return
  }

  await serveStatic(res, url.pathname)
})

server.listen(PORT, "0.0.0.0", () => {
  console.log(`[relay] listening on ${PORT}, web root ${WEB_ROOT}`)
})
