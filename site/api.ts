// 本地只读 API 的客户端。
//
// 网页是公开的（https），数据在你自己的机器上（http://127.0.0.1:17890）。
// 浏览器把「公网页面 → 本机回环地址」当作 Private Network Access：
// 会先发 OPTIONS 预检，服务端必须回 Access-Control-Allow-Private-Network。
// 本地服务已经处理，这里只负责超时与错误归类。

import type { RecentGame } from "../src/types"

/** 默认与页面同源：线上由中继转发到机主电脑，本地开发时可用 ?api= 覆盖。 */
export const DEFAULT_BASE = ""
const STORAGE_KEY = "lolstats.api.base"
const QUERY_KEY = "api"
const SHARE_KEY = "lolstats.sharecode"

/**
 * 站点前面有平台的门禁：不带分享码的请求会被 403。
 * 门禁既认 cookie（打开过一次页面就有），也认每次请求上的 `?sharecode=`。
 * 这里把分享码记下来、贴到每个接口请求上——浏览器禁用 cookie 时也能用。
 */
function readShareCode(): string {
  try {
    const code = new URLSearchParams(window.location.search).get("sharecode")
    if (code) {
      try {
        localStorage.setItem(SHARE_KEY, code)
      } catch {
        /* 存不了也还能用这一次 */
      }
      return code
    }
  } catch {
    /* 老浏览器忽略 */
  }
  try {
    return localStorage.getItem(SHARE_KEY) || ""
  } catch {
    return ""
  }
}

const SHARE_CODE = readShareCode()

function withShareCode(path: string): string {
  if (!SHARE_CODE) return path
  const joiner = path.includes("?") ? "&" : "?"
  return `${path}${joiner}sharecode=${encodeURIComponent(SHARE_CODE)}`
}

export interface LocalHealth {
  ok: boolean
  app: string
  version: string
  apiVersion: number
  players: number
  matches: number
  playerGames: number
  /** 应用自带的公网隧道地址，没起来时为 null。 */
  tunnel?: string | null
  /** 反向通道是否已连上中继（网页能不能查数据看这个）。 */
  relay?: boolean
  /** 隧道 + 本页拼好的分享链接。 */
  share?: string | null
}

export interface LocalPlayer {
  puuid: string
  name: string
  games: number
  lastPlayed: number
  isSelf: boolean
}

export interface LocalPlayersResponse {
  ok: boolean
  total: number
  self: LocalPlayer | null
  players: LocalPlayer[]
}

export interface LocalRecentResponse {
  ok: boolean
  puuid: string
  name: string
  queueId: number
  requested: number
  returned: number
  skipped: number
  games: RecentGame[]
}

/** `/api/lookup` 的结果：借用机主客户端实时拉到的别人的对局。 */
export interface LocalLookupResponse {
  ok: boolean
  query: string
  puuid: string
  name: string
  profileIconId: number
  summonerLevel: number
  privacy: string
  depthRequested: number
  depthLoaded: number
  /** 拉到的对局总数（含非大乱斗）。 */
  total: number
  /** 其中队列 2400 的局数。 */
  aram: number
  games: RecentGame[]
}

function readQueryBase(): string {
  try {
    const raw = new URLSearchParams(window.location.search).get(QUERY_KEY)
    if (raw) return normalizeBase(decodeURIComponent(raw))
  } catch {
    /* 老浏览器忽略 */
  }
  return ""
}

export function normalizeBase(raw: string): string {
  let value = (raw || "").trim()
  if (!value) return ""
  if (!/^https?:\/\//i.test(value)) value = `http://${value}`
  return value.replace(/\/+$/, "")
}

/** 连接地址优先级：URL 参数 → 本地保存（旧隧道地址已失效则忽略） → 同源。 */
export function resolveApiBase(): string {
  const fromQuery = readQueryBase()
  if (fromQuery) return fromQuery
  try {
    const saved = normalizeBase(localStorage.getItem(STORAGE_KEY) || "")
    // 以前的分享链接会把一次性隧道地址存进 localStorage，隧道一换就成了死地址。
    if (saved && !saved.includes("trycloudflare.com") && saved !== "http://127.0.0.1:17890") {
      return saved
    }
    if (saved) localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* 隐私模式下 localStorage 会抛错 */
  }
  return DEFAULT_BASE
}

export function rememberApiBase(base: string) {
  try {
    const normalized = normalizeBase(base)
    if (normalized && normalized !== DEFAULT_BASE) localStorage.setItem(STORAGE_KEY, normalized)
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* 存不了就算了，不影响本次会话 */
  }
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status = 0) {
    super(message)
    this.status = status
  }
}

async function request<T>(base: string, path: string, timeoutMs: number): Promise<T> {
  const controller = new AbortController()
  const timer = window.setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${base}${withShareCode(path)}`, {
      signal: controller.signal,
      mode: "cors",
      cache: "no-store",
    })
    const text = await response.text()
    let body: unknown = null
    try {
      body = text ? JSON.parse(text) : null
    } catch {
      throw new ApiError("返回的不是 JSON，可能连接到了别的服务", response.status)
    }
    if (!response.ok) {
      const message =
        body && typeof body === "object" && "error" in body
          ? String((body as { error: unknown }).error)
          : `请求失败（HTTP ${response.status}）`
      throw new ApiError(message, response.status)
    }
    return body as T
  } finally {
    window.clearTimeout(timer)
  }
}

export const localApi = {
  health: (base: string) => request<LocalHealth>(base, "/api/health", 3500),
  players: (base: string) => request<LocalPlayersResponse>(base, "/api/players?limit=40", 8000),
  recent: (base: string, puuid: string, limit = 60) =>
    request<LocalRecentResponse>(
      base,
      `/api/recent?puuid=${encodeURIComponent(puuid)}&limit=${limit}&queue=2400`,
      20000,
    ),
  /** 借用机主的客户端查任意 Riot ID。首次要拉几十局，给足超时。 */
  lookup: (base: string, query: string, depth = 40) =>
    request<LocalLookupResponse>(
      base,
      `/api/lookup?query=${encodeURIComponent(query)}&depth=${depth}`,
      150000,
    ),
}

/** 把连接错误翻译成人话。 */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof DOMException && error.name === "AbortError") return "连接超时"
  if (error instanceof TypeError) return "连不上（服务未启动或端口被拦）"
  return error instanceof Error ? error.message : "未知错误"
}
