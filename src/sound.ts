/**
 * 提示音：用 Web Audio 现场合成，不引入音频文件。
 *
 * 好处是不用管资源打包路径和授权，坏处是必须遵守浏览器的自动播放策略 ——
 * AudioContext 在用户手势之前是 suspended 状态，所以要在「开始监控」这类点击里解锁。
 */

type AudioContextCtor = typeof AudioContext

let context: AudioContext | null = null
let lastPlayedAt = 0

/** 同一批账号同时命中时，不要叠成一串噪音 */
const MIN_GAP_MS = 900

function audioContextCtor(): AudioContextCtor | null {
  if (typeof window === "undefined") return null
  const legacy = (window as unknown as { webkitAudioContext?: AudioContextCtor })
    .webkitAudioContext
  return window.AudioContext ?? legacy ?? null
}

function ensureContext(): AudioContext | null {
  if (context) return context
  const Ctor = audioContextCtor()
  if (!Ctor) return null
  try {
    context = new Ctor()
  } catch {
    context = null
  }
  return context
}

/** 在用户手势里调用一次，把音频上下文从 suspended 拉起来。 */
export function unlockSound() {
  const ctx = ensureContext()
  if (ctx && ctx.state === "suspended") void ctx.resume()
}

function tone(
  ctx: AudioContext,
  startAt: number,
  frequency: number,
  duration: number,
  peak: number,
) {
  const oscillator = ctx.createOscillator()
  const gain = ctx.createGain()
  oscillator.type = "sine"
  oscillator.frequency.setValueAtTime(frequency, startAt)
  // 短促起音 + 指数衰减，听起来像「叮」而不是「嘟」
  gain.gain.setValueAtTime(0, startAt)
  gain.gain.linearRampToValueAtTime(peak, startAt + 0.012)
  gain.gain.exponentialRampToValueAtTime(0.0001, startAt + duration)
  oscillator.connect(gain).connect(ctx.destination)
  oscillator.start(startAt)
  oscillator.stop(startAt + duration + 0.02)
}

function chime(ctx: AudioContext) {
  const start = ctx.currentTime + 0.01
  tone(ctx, start, 880, 0.26, 0.13)
  tone(ctx, start + 0.11, 1318.51, 0.44, 0.11)
}

/** 发现新对局时的两声上行提示音（A5 → E6）。 */
export function playNewMatchChime() {
  const now = Date.now()
  if (now - lastPlayedAt < MIN_GAP_MS) return
  const ctx = ensureContext()
  if (!ctx) return
  lastPlayedAt = now

  // 上下文还没解锁时，等 resume 完成再排音，否则声音会被丢掉
  if (ctx.state === "suspended") {
    void ctx
      .resume()
      .then(() => chime(ctx))
      .catch(() => undefined)
    return
  }
  chime(ctx)
}
