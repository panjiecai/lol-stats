<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue"
import RankBoard from "./components/RankBoard.vue"
import MySatisfaction from "./components/MySatisfaction.vue"
import {
  DEFAULT_BASE,
  describeError,
  localApi,
  normalizeBase,
  rememberApiBase,
  resolveApiBase,
  type LocalHealth,
} from "./api"
import { satisfactionData } from "../src/satisfaction"
import { ownerSnapshot } from "./ownerSnapshot"

type Tab = "rank" | "mine"
type Status = "idle" | "checking" | "online" | "offline"

function initialTab(): Tab {
  try {
    return new URLSearchParams(window.location.search).get("tab") === "mine" ? "mine" : "rank"
  } catch {
    return "rank"
  }
}

const tab = ref<Tab>(initialTab())
const apiBase = ref(resolveApiBase())
const draftBase = ref(apiBase.value)
const status = ref<Status>("idle")
const health = ref<LocalHealth | null>(null)
const errorText = ref("")
const showSettings = ref(false)
const copiedShare = ref(false)

const isLoopback = computed(() => /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/i.test(apiBase.value))
/**
 * https 页面访问本机回环地址属于 Local Network Access，必须在用户点击里发起，否则会被直接拒绝。
 * 但如果 api 指向的是一台公网 https 服务（Cloudflare 隧道），就不受这条限制，可以自动连。
 */
const needsGesture = computed(() => window.location.protocol === "https:" && isLoopback.value)
const statusText = computed(() => {
  if (status.value === "checking") return "连接中"
  if (status.value === "online") return isLoopback.value ? "已连接本机" : "已连接远端"
  // 没连上但页面里有打包好的机主快照 —— 别人打开就是这样，别写成“未连接”。
  if (ownerSnapshot.games.length) return "只读快照"
  if (status.value === "offline") return "未连接"
  return "待连接"
})

async function connect(base = apiBase.value) {
  status.value = "checking"
  errorText.value = ""
  // 中继刚重启/刚换版本时会有一两秒的抖动，自动再试一次，别让人手动刷新。
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      health.value = await localApi.health(base)
      status.value = "online"
      const normalized = normalizeBase(base)
      if (normalized !== apiBase.value) {
        apiBase.value = normalized
        rememberApiBase(normalized)
      }
      return
    } catch (error) {
      if (attempt === 0) {
        await new Promise((resolve) => window.setTimeout(resolve, 1200))
        continue
      }
      health.value = null
      status.value = "offline"
      errorText.value = describeError(error)
    }
  }
}

function applyBase() {
  const normalized = normalizeBase(draftBase.value) || DEFAULT_BASE
  apiBase.value = normalized
  draftBase.value = normalized
  rememberApiBase(normalized)
  showSettings.value = false
  void connect(normalized)
}

function resetBase() {
  draftBase.value = DEFAULT_BASE
  apiBase.value = DEFAULT_BASE
  rememberApiBase("")
  showSettings.value = false
  void connect(DEFAULT_BASE)
}

function selectAll(event: Event) {
  const element = event.target as HTMLInputElement | null
  element?.select()
}

async function copyShare() {
  const value = health.value?.share
  if (!value) return
  try {
    await navigator.clipboard.writeText(value)
    copiedShare.value = true
    window.setTimeout(() => (copiedShare.value = false), 1600)
  } catch {
    // 剪贴板被拒就让用户自己选中输入框
  }
}

onMounted(() => {
  // 本地预览（http）可以直接探测；线上是 https，必须等用户点一下才能请求本机。
  if (!needsGesture.value) void connect()
})

// 让标签页可以被人直接分享：/ ?tab=mine
watch(tab, (value) => {
  try {
    const url = new URL(window.location.href)
    if (value === "mine") url.searchParams.set("tab", "mine")
    else url.searchParams.delete("tab")
    window.history.replaceState(null, "", url)
  } catch {
    /* 忽略 */
  }
})
</script>

<template>
  <div class="site">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand">
          <span class="brand-mark">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M13.4 2 5 13.6h5.6L9.4 22 19 10.2h-5.8l.2-8.2Z" fill="currentColor" />
            </svg>
          </span>
          <div class="brand-text">
            <strong>爽感榜</strong>
            <span>海克斯大乱斗</span>
          </div>
        </div>

        <nav class="tabs">
          <button :class="['tab', { active: tab === 'rank' }]" @click="tab = 'rank'">英雄爽度榜</button>
          <button :class="['tab', { active: tab === 'mine' }]" @click="tab = 'mine'">我的爽感</button>
        </nav>

        <button class="conn" :class="status" @click="showSettings = !showSettings">
          <span class="dot" />
          {{ statusText }}
        </button>
      </div>

      <div v-if="showSettings" class="settings">
        <div class="settings-row">
          <label>数据地址</label>
          <input v-model="draftBase" spellcheck="false" placeholder="http://127.0.0.1:17890" @keyup.enter="applyBase" />
          <button class="btn primary" @click="applyBase">连接</button>
          <button class="btn ghost" @click="resetBase">恢复默认</button>
        </div>
        <div v-if="isLoopback && health?.share" class="settings-row">
          <label>分享链接</label>
          <input :value="health.share" readonly @focus="selectAll" />
          <button class="btn primary" @click="copyShare">{{ copiedShare ? '已复制' : '复制' }}</button>
        </div>
        <p class="settings-hint">
          <template v-if="isLoopback">
            默认连的是<b>你自己这台电脑</b>上的 lol-stats。应用会主动连到固定域名的中继，
            别人打开上面这条分享链接，请求就会转回你这台机器——不用隧道，链接也不会变。
            <template v-if="!health?.relay">反向通道还在连，通常 3–5 秒。</template>
          </template>
          <template v-else>
            正在使用远程地址 <code>{{ apiBase }}</code>，数据来自对方机器上运行的 lol-stats。
          </template>
        </p>
        <p v-if="errorText" class="settings-error">{{ errorText }}</p>
      </div>
    </header>

    <main class="shell">
      <RankBoard v-if="tab === 'rank'" @open-mine="tab = 'mine'" />
      <MySatisfaction
        v-else
        :api-base="apiBase"
        :status="status"
        :health="health"
        :error-text="errorText"
        :needs-gesture="needsGesture"
        @reconnect="connect()"
      />
    </main>

    <footer class="footer">
      <div class="shell footer-inner">
        <p>
          数据口径：海克斯大乱斗（队列 2400，单局 ≥ 8 分钟），共
          <b class="mono">{{ satisfactionData.matches.toLocaleString("zh-CN") }}</b> 局 / 173 位英雄，样本区间
          <b class="mono">{{ satisfactionData.since }}</b>，生成于
          <b class="mono">{{ satisfactionData.generatedAt }}</b>。
        </p>
        <p>
          爽感 ≠ 胜率：两者秩相关只有 <b class="mono">{{ satisfactionData.spearmanWinFun.toFixed(3) }}</b>。榜单只反映「打起来爽不爽」，不代表强弱。
        </p>
        <p class="footer-fine">
          页面本身是纯静态的，不含任何服务器；个人数据只会在你本机与浏览器之间流转，不会上传。
        </p>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.site {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(247, 250, 249, 0.86);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--line);
}

.topbar-inner {
  max-width: 1120px;
  margin: 0 auto;
  padding: 12px 20px;
  display: flex;
  align-items: center;
  gap: 20px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-mark {
  width: 34px;
  height: 34px;
  display: grid;
  place-items: center;
  border-radius: 11px;
  background: linear-gradient(140deg, var(--accent), var(--accent-deep));
  color: #fff;
  box-shadow: 0 4px 12px rgba(46, 125, 107, 0.32);
}

.brand-mark svg {
  width: 20px;
  height: 20px;
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.brand-text strong {
  font-size: 15px;
  letter-spacing: 0.3px;
}

.brand-text span {
  font-size: 11px;
  color: var(--muted);
}

.tabs {
  display: flex;
  gap: 4px;
  padding: 3px;
  border-radius: 11px;
  background: rgba(27, 43, 39, 0.05);
}

.tab {
  padding: 7px 14px;
  border-radius: 8px;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ink-soft);
  transition: 0.16s ease;
}

.tab:hover {
  color: var(--ink);
}

.tab.active {
  background: var(--surface);
  color: var(--accent-deep);
  box-shadow: var(--shadow-soft);
}

.conn {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 7px 13px;
  border-radius: 999px;
  border: 1px solid var(--line-strong);
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-soft);
  background: var(--surface);
}

.conn .dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--muted);
}

.conn.online {
  border-color: rgba(46, 125, 107, 0.35);
  background: var(--accent-soft);
  color: var(--accent-deep);
}

.conn.online .dot {
  background: #2fa37f;
  box-shadow: 0 0 0 3px rgba(47, 163, 127, 0.2);
}

.conn.checking .dot {
  background: var(--gold);
  animation: pulse 1s infinite;
}

.conn.offline .dot {
  background: #c0705f;
}

@keyframes pulse {
  50% {
    opacity: 0.3;
  }
}

.settings {
  max-width: 1120px;
  margin: 0 auto;
  padding: 4px 20px 16px;
}

.settings-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.settings-row label {
  font-size: 12.5px;
  color: var(--muted);
  font-weight: 600;
}

.settings-row input {
  flex: 1 1 320px;
  min-width: 200px;
  padding: 8px 12px;
  border-radius: 9px;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.settings-row input:focus {
  outline: 2px solid rgba(46, 125, 107, 0.28);
  outline-offset: 1px;
}

.btn {
  padding: 8px 14px;
  border-radius: 9px;
  font-size: 12.5px;
  font-weight: 600;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink-soft);
}

.btn.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}

.btn.ghost:hover {
  background: var(--surface-soft);
}

.settings-hint {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--muted);
}

.settings-hint code,
.footer code {
  padding: 1px 5px;
  border-radius: 5px;
  background: rgba(27, 43, 39, 0.06);
  font-size: 11.5px;
}

.settings-error {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--danger);
}

.footer {
  margin-top: auto;
  border-top: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.5);
}

.footer-inner {
  padding: 22px 20px 40px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.footer p {
  margin: 0;
  font-size: 12px;
  line-height: 1.75;
  color: var(--muted);
}

.footer b {
  color: var(--ink-soft);
  font-weight: 600;
}

.footer-fine {
  opacity: 0.8;
}

@media (max-width: 720px) {
  .topbar-inner {
    flex-wrap: wrap;
    gap: 10px;
  }

  .tabs {
    order: 3;
    width: 100%;
  }

  .tab {
    flex: 1;
    text-align: center;
  }

  .conn {
    margin-left: auto;
  }
}
</style>
