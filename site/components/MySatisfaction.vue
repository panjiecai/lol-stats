<script setup lang="ts">
import { computed, ref, watch } from "vue"
import {
  archLabel,
  augmentLabel,
  augmentRarityOf,
  buildSatisfactionProfile,
  explainGame,
  satisfactionData,
  type GameSatisfaction,
} from "../../src/satisfaction"
import { describeError, localApi, type LocalHealth, type LocalPlayer } from "../api"
import { avatarStyle } from "../championArt"
import { ownerSnapshot } from "../ownerSnapshot"
import type { RecentGame } from "../../src/types"

const props = defineProps<{
  apiBase: string
  status: "idle" | "checking" | "online" | "offline"
  health: LocalHealth | null
  errorText: string
  needsGesture: boolean
}>()

const emit = defineEmits<{ (event: "reconnect"): void }>()

const players = ref<LocalPlayer[]>([])
const selected = ref("")
/** 原始对局（未截断），统计范围变化时在这里重新聚合。 */
const rawGames = ref<RecentGame[]>([])
/** 统计范围：0 表示全部。 */
const sampleLimit = ref(50)
const SAMPLE_PRESETS = [20, 50, 100, 0]
const PAGE_SIZE = 8
const page = ref(1)
const expandedId = ref<number | null>(null)
const loadingPlayers = ref(false)
const loadingGames = ref(false)
const gamesError = ref("")
const lastLoaded = ref("")
const rawCount = ref(0)
/** 搜索框与「借用机主客户端查别人」的状态。 */
const lookupQuery = ref("")
const lookingUp = ref(false)
const lookupHint = ref("")
const lookupTarget = ref("")
/** live = 连上了某台机器的接口；snapshot = 打包进页面的机主快照；empty = 什么也没有。 */
const source = ref<"live" | "snapshot" | "empty">("empty")

const heroOf = (id: number) => satisfactionData.heroes.find((hero) => hero.id === id)
const heroName = (id: number) => heroOf(id)?.name ?? `英雄 ${id}`

const profile = computed(() =>
  buildSatisfactionProfile(rawGames.value, {
    limit: sampleLimit.value || 999,
    championNameOf: heroName,
  }),
)

const totalPages = computed(() =>
  Math.max(1, Math.ceil(profile.value.games.length / PAGE_SIZE)),
)
/** 可参与统计的局数，用来禁用超出范围的档位。 */
const aramCount = computed(
  () =>
    rawGames.value.filter(
      (game) =>
        game.queueId === satisfactionData.queueId &&
        (game.gameDuration || 0) >= satisfactionData.minDuration,
    ).length,
)
const pagedRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return profile.value.games.slice(start, start + PAGE_SIZE)
})
const explainMap = computed(
  () => new Map(profile.value.games.map((game) => [game.gameId, explainGame(game)])),
)

watch([sampleLimit, () => profile.value.games.length], () => {
  page.value = 1
  expandedId.value = null
})

function toggleGame(game: GameSatisfaction) {
  expandedId.value = expandedId.value === game.gameId ? null : game.gameId
}

function goPage(next: number) {
  page.value = Math.min(totalPages.value, Math.max(1, next))
  expandedId.value = null
}

function augTone(id: number) {
  const rarity = augmentRarityOf(id)
  if (rarity === "prismatic") return "prismatic"
  if (rarity === "silver" || rarity === "bronze") return "silver"
  return "gold"
}

const online = computed(() => props.status === "online")
/** 连的是别人电脑上的 lol-stats（隧道地址），而不是本机回环。 */
const remote = computed(() => !/^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|\/|$)/i.test(props.apiBase))

const snapshotLabel = computed(() => {
  if (!ownerSnapshot.capturedAt) return ""
  const date = new Date(ownerSnapshot.capturedAt)
  const pad = (value: number) => String(value).padStart(2, "0")
  return `${date.getMonth() + 1}/${date.getDate()} ${pad(date.getHours())}:${pad(date.getMinutes())}`
})

/** 连不上任何一台机器时退回机主快照，别人打开链接也不至于看到空白。 */
function useSnapshot() {
  if (!ownerSnapshot.games.length) {
    source.value = "empty"
    return
  }
  rawCount.value = ownerSnapshot.games.length
  rawGames.value = ownerSnapshot.games
  lastLoaded.value = snapshotLabel.value
  source.value = "snapshot"
}

const ring = computed(() => {
  const radius = 52
  const circumference = 2 * Math.PI * radius
  const ratio = Math.min(Math.max(profile.value.avg / 100, 0), 1)
  return { radius, circumference, offset: circumference * (1 - ratio) }
})

const dims = computed(() => {
  const value = profile.value.dims
  return [
    { key: "perf", label: "L1 表现", value: value.perf ?? 0 },
    { key: "universal", label: "L2 通用", value: value.universal ?? 0 },
    { key: "signature", label: "L3 独特", value: value.signature ?? 0 },
  ]
})

const bars = computed(() =>
  [...profile.value.games]
    .slice(0, 20)
    .reverse()
    .map((game) => ({
      score: game.score,
      combo: Boolean(game.combo),
      label: `${heroName(game.championId)} · ${game.score.toFixed(1)} 分 · ${
        game.combo ? game.combo.label : (game.tiers?.label ?? archLabel(game.arch))
      }`,
    })),
)

const pct = (value: number) => `${(value * 100).toFixed(0)}%`

async function loadPlayers() {
  if (!online.value) return
  loadingPlayers.value = true
  gamesError.value = ""
  try {
    const data = await localApi.players(props.apiBase)
    players.value = data.players
    const preferred =
      data.self?.puuid ||
      players.value.find((player) => player.puuid === selected.value)?.puuid ||
      players.value[0]?.puuid ||
      ""
    if (preferred) {
      await selectPlayer(preferred)
    } else {
      rawGames.value = []
    }
  } catch (error) {
    gamesError.value = describeError(error)
  } finally {
    loadingPlayers.value = false
  }
}

async function selectPlayer(puuid: string) {
  selected.value = puuid
  lookupTarget.value = ""
  lookupHint.value = ""
  if (!puuid) return
  loadingGames.value = true
  gamesError.value = ""
  try {
    const data = await localApi.recent(props.apiBase, puuid, 60)
    rawCount.value = data.returned
    rawGames.value = data.games
    lastLoaded.value = new Date().toLocaleTimeString("zh-CN", { hour12: false })
  } catch (error) {
    gamesError.value = describeError(error)
    rawGames.value = []
  } finally {
    loadingGames.value = false
  }
}

/** 后端错误里最常见的是「机主没开客户端」，翻成人话。 */
function lookupErrorText(raw: string) {
  if (/Riot Client|客户端未连接|RiotClient/i.test(raw)) {
    return "机主这会儿没打开英雄联盟客户端，查不了别人的号。让他打开客户端后再试。"
  }
  if (/PlayerNotFound|不存在|没找到|没有找到|not found/i.test(raw)) {
    return raw
  }
  if (/超时/.test(raw)) {
    return "拉取超时了。首次查一个号要从 SGP 拉几十局，网络慢时容易失败，重试一次通常就好。"
  }
  return raw
}

/** 访客输入 Riot ID，由机主的客户端去查，再用同一套算法评分。 */
async function lookup(raw?: string) {
  const query = (raw ?? lookupQuery.value).trim()
  if (!query || !online.value || lookingUp.value) return
  lookingUp.value = true
  gamesError.value = ""
  lookupHint.value = ""
  try {
    const data = await localApi.lookup(props.apiBase, query)
    if (!data.games.length) {
      gamesError.value = `查到了 ${data.name}，但一局都没拿到。可能是战绩隐私关闭，或者这个号确实很久没打了。`
      return
    }
    if (!players.value.some((player) => player.puuid === data.puuid)) {
      players.value = [
        {
          puuid: data.puuid,
          name: data.name,
          games: data.aram,
          lastPlayed: Date.now(),
          isSelf: false,
        },
        ...players.value,
      ]
    }
    selected.value = data.puuid
    lookupTarget.value = data.name
    rawCount.value = data.games.length
    rawGames.value = data.games
    lastLoaded.value = new Date().toLocaleTimeString("zh-CN", { hour12: false })
    lookupQuery.value = ""
    const counted = profile.value.games.length
    lookupHint.value = counted
      ? `已查到 ${data.name}：拉到 ${data.games.length} 局，其中 ${counted} 局海克斯大乱斗计入爽感。`
      : `查到了 ${data.name}，但最近 ${data.games.length} 局里没有海克斯大乱斗 —— 这套评分只算大乱斗。`
  } catch (error) {
    gamesError.value = lookupErrorText(describeError(error))
  } finally {
    lookingUp.value = false
  }
}

function refresh() {
  if (lookupTarget.value) void lookup(lookupTarget.value)
  else if (selected.value) void selectPlayer(selected.value)
  else void loadPlayers()
}

watch(
  () => props.status,
  (status) => {
    if (status === "online") {
      source.value = "live"
      void loadPlayers()
    } else if (source.value !== "live") {
      useSnapshot()
    }
  },
  { immediate: true },
)

function fmtDuration(seconds: number) {
  const min = Math.floor(seconds / 60)
  const rest = Math.round(seconds % 60)
  return `${min}:${String(rest).padStart(2, "0")}`
}

function comboOf(game: GameSatisfaction) {
  return game.combo ? game.combo.label : ""
}
</script>

<template>
  <div class="mine-page">
    <!-- 未连接 -->
    <section v-if="!online && source === 'empty'" class="connect card">
      <div class="connect-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
          <path d="M9 3v5M15 3v5M6.5 8h11v3.5a5.5 5.5 0 0 1-11 0V8ZM12 17.2V21" />
        </svg>
      </div>
      <h2>{{ status === 'checking' ? (remote ? '正在连接对方电脑…' : '正在连接本机…') : needsGesture && status === 'idle' ? '点一下，连接你的电脑' : remote ? '对方电脑没响应' : '还没连上你的电脑' }}</h2>
      <p v-if="status === 'checking'" class="connect-text">正在向 {{ apiBase }} 发起探测。</p>
      <template v-else-if="needsGesture && status === 'idle'">
        <p class="connect-text">
          个人爽感要用你<b>本机缓存里的逐局数据</b>（强化符文、伤害占比、击杀）来算，这些数据不上传，
          所以网页必须直接连到你电脑上运行的 <b>lol-stats</b>。
        </p>
        <p class="connect-text">
          浏览器接下来会问一句「是否允许访问本地网络」，选<b>允许</b>就能读到。这是 Chrome / Edge 的
          安全策略：公网页面碰本机，必须由你亲手点一次。
        </p>
        <button class="btn primary" @click="emit('reconnect')">连接我的电脑</button>
        <p class="connect-fine">还没装 lol-stats？左边的「英雄爽度榜」不需要连接，直接能看。</p>
      </template>
      <template v-else-if="remote">
        <p class="connect-text">
          这条链接指的是 <code>{{ apiBase }}</code>，也就是<b>对方电脑</b>上运行的 lol-stats。
          现在没连上，通常是对方关掉了应用，或者隧道已经断开。
        </p>
        <ol class="steps">
          <li>让对方打开 <b>lol-stats</b>（本地服务和公网隧道都随应用启动）。</li>
          <li>隧道地址每次启动都会变，<b>旧的分享链接会失效</b>，让对方重新发一条。</li>
          <li>点下面的「重新连接」再试一次。</li>
        </ol>
        <p v-if="errorText || gamesError" class="connect-error">具体原因：{{ errorText || gamesError }}</p>
        <button class="btn primary" @click="emit('reconnect')">重新连接</button>
        <p class="connect-fine">左边的「英雄爽度榜」是打包在页面里的公共数据，不需要连任何东西就能看。</p>
      </template>
      <template v-else>
        <p class="connect-text">
          个人爽感要用你<b>本机缓存里的逐局数据</b>（强化符文、伤害占比、击杀）来算，这些数据不上传，
          所以网页必须直接连到你电脑上运行的 <b>lol-stats</b>。
        </p>
        <ol class="steps">
          <li>确认 <b>lol-stats</b> 正在运行（这是唯一的必要条件，本地服务随应用启动）。</li>
          <li>点下面的「重新连接」，浏览器若询问本地网络权限，选允许。</li>
          <li>如果还是失败，检查是不是被安全软件拦了 17890 端口。</li>
        </ol>
        <p v-if="errorText || gamesError" class="connect-error">具体原因：{{ errorText || gamesError }}</p>
        <button class="btn primary" @click="emit('reconnect')">重新连接</button>
        <p class="connect-fine">
          没有装？左边的「英雄爽度榜」不需要连接任何东西，直接能看。
        </p>
      </template>
    </section>

    <template v-else>
      <div v-if="source === 'snapshot'" class="snapbar">
        <span class="snap-badge">快照</span>
        <span class="snap-text">
          这是 <b>{{ ownerSnapshot.name }}</b> 最近 50 局的成绩，截至 {{ snapshotLabel }}。
          机主这会儿没在线，所以不是实时数据。想查你自己的号，需要机主把应用里
          <code>/share</code> 那条在线链接发给你。
        </span>
        <button class="btn ghost" @click="emit('reconnect')">连我自己的电脑</button>
        <span v-if="errorText" class="snap-err">连接失败：{{ errorText }}（先看快照）</span>
      </div>

      <div class="bar">
        <div class="who">
          <select
            v-if="source === 'live'"
            :value="selected"
            :disabled="loadingPlayers"
            @change="selectPlayer(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="player in players" :key="player.puuid" :value="player.puuid">
              {{ player.name }} · 缓存 {{ player.games }} 局{{ player.isSelf ? ' · 本机主号' : '' }}
            </option>
          </select>
          <span v-else class="who-name">{{ ownerSnapshot.name }}</span>
          <span class="who-note">
            <template v-if="source === 'live'">
              {{ players.length }} 位缓存玩家
              <template v-if="lastLoaded"> · 更新于 {{ lastLoaded }}</template>
            </template>
            <template v-else>{{ rawCount }} 局 · 导出 {{ snapshotLabel }}</template>
          </span>
        </div>
        <button v-if="source === 'live'" class="btn ghost" :disabled="loadingGames" @click="refresh">
          {{ loadingGames ? '读取中…' : '刷新' }}
        </button>
      </div>

      <form v-if="source === 'live'" class="lookup" @submit.prevent="lookup()">
        <label class="lookup-label" for="lookup-input">查别人的号</label>
        <input
          id="lookup-input"
          v-model="lookupQuery"
          type="search"
          autocomplete="off"
          spellcheck="false"
          placeholder="名字#TAG"
          :disabled="lookingUp"
        />
        <button class="btn primary" type="submit" :disabled="lookingUp || !lookupQuery.trim()">
          {{ lookingUp ? '查询中…' : '查这个号' }}
        </button>
        <span class="lookup-note">
          {{
            lookingUp
              ? '正借用机主的客户端拉对局，通常 5–20 秒'
              : '由机主的客户端实时去查，你自己不用装客户端'
          }}
        </span>
      </form>
      <p v-if="lookupHint" class="lookup-hint">{{ lookupHint }}</p>

      <div class="sample-bar">
        <span class="sample-label">统计范围</span>
        <button
          v-for="preset in SAMPLE_PRESETS"
          :key="preset"
          type="button"
          :class="['sample-btn', { active: sampleLimit === preset }]"
          :disabled="preset > aramCount"
          @click="sampleLimit = preset"
        >
          {{ preset ? `近 ${preset} 局` : "全部" }}
        </button>
        <span class="sample-note">按时间取最近 {{ profile.sampleGames }} 局参与计分</span>
      </div>

      <p v-if="gamesError" class="err">{{ gamesError }}</p>

      <div v-if="loadingGames" class="loading card">正在解析缓存里的对局…</div>

      <template v-else-if="profile.dataReady">
        <section class="scorecard card">
          <div class="ring">
            <svg viewBox="0 0 120 120" role="img" :aria-label="`爽感 ${profile.avg} 分`">
              <defs>
                <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stop-color="#5fb99d" />
                  <stop offset="100%" stop-color="#1f5c4e" />
                </linearGradient>
              </defs>
              <circle cx="60" cy="60" :r="ring.radius" fill="none" stroke="rgba(27,43,39,.07)" stroke-width="10" />
              <circle
                cx="60"
                cy="60"
                :r="ring.radius"
                fill="none"
                stroke="url(#ringGrad)"
                stroke-width="10"
                stroke-linecap="round"
                :stroke-dasharray="ring.circumference"
                :stroke-dashoffset="ring.offset"
                transform="rotate(-90 60 60)"
              />
            </svg>
            <div class="ring-center">
              <strong class="mono">{{ profile.avg.toFixed(1) }}</strong>
              <span>爽感</span>
            </div>
          </div>

          <div class="score-main">
            <div class="tags">
              <span v-for="tag in profile.tags" :key="tag" class="tag">{{ tag }}</span>
            </div>
            <p class="conclusion">{{ profile.conclusion }}</p>
            <div class="quick">
              <div>
                <span>全服前</span>
                <b class="mono">{{ Math.max(1, 100 - Math.round(profile.percentile)) }}%</b>
              </div>
              <div>
                <span>近 {{ profile.games.length }} 局胜率</span>
                <b class="mono">{{ pct(profile.winRate) }}</b>
              </div>
              <div>
                <span>高爽率</span>
                <b class="mono">{{ pct(profile.highRate) }}</b>
              </div>
              <div>
                <span>坐牢率</span>
                <b class="mono">{{ pct(profile.lowRate) }}</b>
              </div>
              <div>
                <span>最高 / 最低</span>
                <b class="mono">{{ profile.max.toFixed(1) }} / {{ profile.min.toFixed(1) }}</b>
              </div>
              <div>
                <span>凑出胡法</span>
                <b class="mono">{{ profile.comboGames }} 局</b>
              </div>
            </div>
          </div>
        </section>

        <section class="dims card">
          <h3>爽感从哪来</h3>
          <div class="dim-grid">
            <div v-for="dim in dims" :key="dim.key" class="dim">
              <div class="dim-head">
                <span>{{ dim.label }}</span>
                <b class="mono">{{ dim.value.toFixed(0) }}</b>
              </div>
              <div class="dim-bar"><i :style="{ width: `${Math.max(dim.value, 1)}%` }" /></div>
            </div>
          </div>
          <p class="dim-note">
            「胡法」这一项低是正常的 —— {{ profile.games.length }} 局里能凑出英雄专属组合的机会本来就不多，
            但它决定了单局的上限。
          </p>
        </section>

        <section class="trend card">
          <div class="trend-head">
            <h3>最近 {{ bars.length }} 局</h3>
            <span class="trend-legend"><i class="dot normal" />普通局 <i class="dot combo" />胡法局</span>
          </div>
          <div class="chart">
            <div v-for="(bar, index) in bars" :key="index" class="col" :title="bar.label">
              <div class="col-track">
                <i
                  :class="['col-fill', { combo: bar.combo }]"
                  :style="{ height: `${Math.max(bar.score, 3)}%` }"
                />
              </div>
              <span class="col-score mono">{{ Math.round(bar.score) }}</span>
            </div>
          </div>
          <p class="chart-axis"><span>更早</span><span>最近一局</span></p>
        </section>

        <section class="games card">
          <div class="games-head">
            <h3>逐局明细</h3>
            <span class="games-page">第 {{ page }} / {{ totalPages }} 页</span>
          </div>
          <p class="games-tip">点一行展开：这局选的海克斯，以及「为什么爽 / 怎么胡的 / 为什么不爽 / 烂在哪」。</p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>英雄</th>
                  <th>结果</th>
                  <th>KDA</th>
                  <th>伤害占比</th>
                  <th>爽感层级</th>
                  <th class="right">爽感</th>
                </tr>
              </thead>
              <tbody>
                <template v-for="game in pagedRows" :key="game.gameId">
                  <tr
                    :class="{ open: expandedId === game.gameId }"
                    @click="toggleGame(game)"
                  >
                    <td>
                      <div class="champ">
                        <i class="champ-art row-avatar" :style="avatarStyle(game.championId, 26)" />
                        <span>{{ heroName(game.championId) }}</span>
                      </div>
                    </td>
                    <td>
                      <span :class="['result', game.win ? 'win' : 'lose']">{{ game.win ? '胜' : '负' }}</span>
                    </td>
                    <td class="mono">{{ game.kills }}/{{ game.deaths }}/{{ game.assists }}</td>
                    <td class="mono">{{ pct(game.dmgShare) }}</td>
                    <td class="combo-cell">
                      <template v-if="game.combo">
                        <span class="combo-tag">{{ comboOf(game) }}</span>
                        <small>{{ archLabel(game.arch) }}</small>
                      </template>
                      <span v-else class="muted">{{ game.tiers?.label || '通用爽感' }}</span>
                    </td>
                    <td class="right">
                      <b class="mono score-cell">{{ game.score.toFixed(1) }}</b>
                      <span class="expand-hint">{{ expandedId === game.gameId ? '收起' : '详情' }}</span>
                    </td>
                  </tr>
                  <tr v-if="expandedId === game.gameId" class="detail-row">
                    <td colspan="6">
                      <div class="detail">
                        <div class="detail-augs">
                          <span class="detail-label">海克斯</span>
                          <span
                            v-for="aid in game.augmentIds"
                            :key="aid"
                            :class="['aug-chip', augTone(aid)]"
                          >
                            {{ augmentLabel(aid) }}
                          </span>
                          <span v-if="!game.augmentIds.length" class="muted">这局没记录到海克斯</span>
                        </div>
                        <div class="detail-grid">
                          <div class="explain why">
                            <h4>为什么爽</h4>
                            <ul>
                              <li v-for="line in explainMap.get(game.gameId)?.why || []" :key="line">{{ line }}</li>
                            </ul>
                          </div>
                          <div class="explain how">
                            <h4>怎么胡的</h4>
                            <ul>
                              <li v-for="line in explainMap.get(game.gameId)?.how || []" :key="line">{{ line }}</li>
                            </ul>
                          </div>
                          <div class="explain not">
                            <h4>为什么不爽</h4>
                            <ul>
                              <li v-for="line in explainMap.get(game.gameId)?.whyNot || []" :key="line">{{ line }}</li>
                            </ul>
                          </div>
                          <div class="explain weak">
                            <h4>烂在哪</h4>
                            <ul>
                              <li v-for="line in explainMap.get(game.gameId)?.weak || []" :key="line">{{ line }}</li>
                            </ul>
                          </div>
                        </div>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
          <div class="pager">
            <button class="btn ghost" type="button" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
            <span class="mono">{{ page }} / {{ totalPages }}</span>
            <button class="btn ghost" type="button" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
          </div>
          <p class="games-note">
            <template v-if="lookupTarget">
              这是 {{ lookupTarget }} 的数据：借用机主客户端实时拉到 {{ rawCount }} 局，按时间取最近 {{ profile.sampleGames }} 局参与计算。
            </template>
            <template v-else>
              从本机缓存读取 {{ rawCount }} 局海克斯大乱斗，按时间取最近 {{ profile.sampleGames }} 局参与计算。
            </template>
          </p>
        </section>

        <section class="extremes">
          <article v-if="profile.best" class="extreme best card">
            <span class="extreme-label">最爽的一局</span>
            <div class="extreme-body">
              <i class="champ-art extreme-avatar" :style="avatarStyle(profile.best.championId, 42)" />
              <div>
                <h4>{{ heroName(profile.best.championId) }}</h4>
                <p class="mono">{{ profile.best.kills }}/{{ profile.best.deaths }}/{{ profile.best.assists }} · {{ fmtDuration(profile.best.duration) }}</p>
                <p v-if="profile.best.combo" class="extreme-combo">{{ profile.best.combo.label }}</p>
              </div>
              <strong class="mono">{{ profile.best.score.toFixed(1) }}</strong>
            </div>
          </article>
          <article v-if="profile.worst" class="extreme worst card">
            <span class="extreme-label">最憋屈的一局</span>
            <div class="extreme-body">
              <i class="champ-art extreme-avatar" :style="avatarStyle(profile.worst.championId, 42)" />
              <div>
                <h4>{{ heroName(profile.worst.championId) }}</h4>
                <p class="mono">{{ profile.worst.kills }}/{{ profile.worst.deaths }}/{{ profile.worst.assists }} · {{ fmtDuration(profile.worst.duration) }}</p>
                <p v-if="profile.worst.combo" class="extreme-combo">{{ profile.worst.combo.label }}</p>
              </div>
              <strong class="mono">{{ profile.worst.score.toFixed(1) }}</strong>
            </div>
          </article>
        </section>

        <p class="privacy">
          这些数字只在你的浏览器里计算，页面没有服务器，也没有任何上传。
          <template v-if="profile.comboGames === 0">
            这 {{ profile.sampleGames }} 局里一局胡法都没凑出来，所以分数基本由基础爽感撑着。
          </template>
        </p>
      </template>

      <section v-else-if="!loadingPlayers" class="empty card">
        <h3>没读到海克斯大乱斗的对局</h3>
        <p>
          这位玩家在本机缓存里还没有队列 2400（海克斯大乱斗）、单局 ≥ 8 分钟的记录。
          换一个玩家，或者先在 lol-stats 里查一次最近战绩。
        </p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.mine-page {
  padding-top: 30px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.card {
  padding: 18px;
}

.btn {
  padding: 8px 16px;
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
  box-shadow: 0 6px 16px rgba(46, 125, 107, 0.24);
}

.btn:disabled {
  opacity: 0.6;
}

/* 未连接 */
.connect {
  text-align: center;
  padding: 46px 26px 40px;
}

.connect-icon {
  width: 46px;
  height: 46px;
  margin: 0 auto;
  display: grid;
  place-items: center;
  border-radius: 14px;
  background: var(--accent-soft);
  color: var(--accent);
}

.connect-icon svg {
  width: 25px;
  height: 25px;
}

.connect h2 {
  margin: 10px 0 8px;
  font-size: 21px;
}

.connect-text {
  max-width: 560px;
  margin: 0 auto;
  font-size: 13.5px;
  line-height: 1.9;
  color: var(--ink-soft);
}

.connect-text b {
  color: var(--accent-deep);
}

.steps {
  max-width: 480px;
  margin: 18px auto;
  padding: 14px 18px 14px 34px;
  text-align: left;
  border-radius: 12px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  font-size: 12.5px;
  line-height: 1.9;
  color: var(--ink-soft);
}

.connect-error {
  max-width: 520px;
  margin: 0 auto 16px;
  padding: 8px 12px;
  border-radius: 9px;
  background: rgba(180, 72, 60, 0.08);
  color: var(--danger);
  font-size: 12px;
  line-height: 1.7;
}

.connect .btn {
  margin-top: 6px;
}

.connect-fine {
  margin: 16px 0 0;
  font-size: 11.5px;
  color: var(--muted);
}

/* 顶栏 */
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.snapbar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: 12px;
  border: 1px solid rgba(176, 132, 38, 0.28);
  background: linear-gradient(180deg, rgba(253, 246, 227, 0.95), rgba(250, 240, 218, 0.8));
  font-size: 12.5px;
  line-height: 1.6;
  color: #6b5423;
}

.snap-badge {
  flex: none;
  padding: 2px 8px;
  border-radius: 999px;
  background: #b08426;
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.snap-text {
  flex: 1 1 320px;
}

.snapbar .btn {
  margin-left: auto;
}

.snap-err {
  flex: 1 1 100%;
  color: #92501a;
  font-size: 11.5px;
}

.who-name {
  font-size: 13.5px;
  font-weight: 700;
  color: var(--ink);
}

.who {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  flex: 1 1 320px;
}

.who select {
  padding: 8px 12px;
  border-radius: 9px;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  font-size: 13px;
  font-weight: 600;
  min-width: 0;
  flex: 1 1 300px;
  max-width: 420px;
}

.who-note {
  font-size: 11.5px;
  color: var(--muted);
}

.bar .btn {
  margin-left: auto;
}

/* 查任何人的号 */
.lookup {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 12px;
  padding: 10px 12px 10px 14px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
}

.lookup-label {
  flex: none;
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
  white-space: nowrap;
}

.lookup input {
  flex: 1 1 170px;
  min-width: 0;
  padding: 8px 12px;
  border-radius: 9px;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  font-size: 13px;
}

.lookup input:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(46, 125, 107, 0.13);
}

.lookup .btn {
  flex: none;
}

.lookup-note {
  flex: 1 1 210px;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--muted);
}

.lookup-hint {
  margin: 8px 2px 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--accent-deep);
}

.err {
  margin: 0;
  padding: 9px 13px;
  border-radius: 9px;
  background: rgba(180, 72, 60, 0.08);
  color: var(--danger);
  font-size: 12.5px;
}

.loading {
  padding: 48px;
  text-align: center;
  color: var(--muted);
  font-size: 13px;
}

/* 分数卡 */
.scorecard {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  gap: 24px;
  align-items: center;
  padding: 24px;
}

.ring {
  position: relative;
  width: 148px;
  height: 148px;
  margin: 0 auto;
}

.ring svg {
  width: 100%;
  height: 100%;
}

.ring-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
}

.ring-center strong {
  font-size: 33px;
  letter-spacing: -0.02em;
  color: var(--accent-deep);
  line-height: 1;
}

.ring-center span {
  font-size: 11px;
  color: var(--muted);
  letter-spacing: 0.08em;
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tag {
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-deep);
  font-size: 11.5px;
  font-weight: 600;
}

.conclusion {
  margin: 10px 0 14px;
  font-size: 13.5px;
  line-height: 1.85;
  color: var(--ink-soft);
}

.quick {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 8px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}

.quick div {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.quick span {
  font-size: 10.5px;
  color: var(--muted);
}

.quick b {
  font-size: 14.5px;
  color: var(--ink);
}

/* 维度 */
.dims h3,
.trend h3,
.games h3 {
  margin: 0 0 14px;
  font-size: 14.5px;
}

.dim-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px 18px;
}

.dim-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 5px;
}

.dim-head span {
  font-size: 12px;
  color: var(--ink-soft);
}

.dim-head b {
  font-size: 13px;
  color: var(--accent-deep);
}

.dim-bar {
  height: 6px;
  border-radius: 3px;
  background: rgba(27, 43, 39, 0.07);
  overflow: hidden;
}

.dim-bar i {
  display: block;
  height: 100%;
  border-radius: 3px;
  background: linear-gradient(90deg, #a8d2c4, var(--accent));
}

.dim-note {
  margin: 14px 0 0;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--muted);
}

/* 柱状 */
.trend-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.trend-head h3 {
  margin: 0;
}

.trend-legend {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--muted);
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  display: inline-block;
}

.dot.normal {
  background: #a8d2c4;
}

.dot.combo {
  background: var(--gold);
  margin-left: 8px;
}

.chart {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 148px;
  padding: 0 2px;
}

.col {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  height: 100%;
}

.col-track {
  position: relative;
  width: 100%;
  flex: 1;
  display: flex;
  align-items: flex-end;
}

.col-fill {
  display: block;
  width: 100%;
  border-radius: 4px 4px 2px 2px;
  background: linear-gradient(180deg, #7ec0a9, #cbe6dc);
  transition: height 0.4s ease;
}

.col-fill.combo {
  background: linear-gradient(180deg, #e0b45a, #f6e2b4);
  box-shadow: 0 0 0 1.5px rgba(192, 138, 30, 0.5);
}

.col-score {
  font-size: 9.5px;
  color: var(--muted);
}

.chart-axis {
  display: flex;
  justify-content: space-between;
  margin: 8px 0 0;
  font-size: 10.5px;
  color: var(--muted);
}

/* 表格 */
.table-wrap {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}

th {
  text-align: left;
  padding: 7px 8px;
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
  border-bottom: 1px solid var(--line);
  white-space: nowrap;
}

td {
  padding: 8px;
  border-bottom: 1px solid var(--line);
  vertical-align: middle;
}

tbody tr:last-child td {
  border-bottom: 0;
}

.right {
  text-align: right;
}

.champ-art {
  display: block;
  background-repeat: no-repeat;
  background-color: #e3ebe8;
  flex: none;
}

.champ {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 96px;
}

.row-avatar {
  width: 26px;
  height: 26px;
  border-radius: 7px;
}

.champ span {
  font-weight: 600;
  white-space: nowrap;
}

.result {
  display: inline-block;
  min-width: 22px;
  text-align: center;
  padding: 2px 6px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 700;
}

.result.win {
  background: rgba(46, 125, 107, 0.14);
  color: var(--accent-deep);
}

.result.lose {
  background: rgba(180, 72, 60, 0.12);
  color: var(--danger);
}

.combo-cell {
  max-width: 200px;
}

.combo-tag {
  display: inline-block;
  padding: 2px 7px;
  border-radius: 6px;
  background: var(--gold-soft);
  color: #8a6112;
  font-size: 11px;
  font-weight: 600;
  margin-right: 6px;
}

.combo-cell small {
  font-size: 10.5px;
  color: var(--muted);
}

.muted {
  color: var(--muted);
}

.score-cell {
  font-size: 13.5px;
  color: var(--accent-deep);
}

.games-note {
  margin: 12px 0 0;
  font-size: 11px;
  color: var(--muted);
}

/* 统计范围 */
.sample-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 10px 14px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
}

.sample-label {
  font-size: 12.5px;
  font-weight: 700;
  color: var(--ink);
}

.sample-btn {
  padding: 4px 12px;
  border-radius: 999px;
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink-soft);
  font-size: 12px;
  font-weight: 600;
}

.sample-btn.active {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}

.sample-btn:disabled {
  opacity: 0.4;
}

.sample-note {
  margin-left: auto;
  font-size: 11.5px;
  color: var(--muted);
}

/* 逐局明细 */
.games-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}

.games-head h3 {
  margin: 0;
}

.games-page {
  font-size: 11.5px;
  color: var(--muted);
}

.games-tip {
  margin: 6px 0 12px;
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--muted);
}

tbody tr {
  cursor: pointer;
}

tbody tr:hover td {
  background: rgba(46, 125, 107, 0.04);
}

tbody tr.open td {
  background: rgba(46, 125, 107, 0.07);
}

.expand-hint {
  display: block;
  margin-top: 2px;
  font-size: 9.5px;
  font-weight: 500;
  color: var(--muted);
}

tr.detail-row td {
  padding: 0 8px 10px;
  background: transparent;
  cursor: default;
}

.detail {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  border: 1px dashed var(--line-strong);
  border-radius: 10px;
  background: var(--surface);
}

.detail-augs {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.detail-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--muted);
}

.aug-chip {
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
}

.aug-chip.gold {
  background: var(--gold-soft);
  color: #8a6112;
}

.aug-chip.prismatic {
  background: #e9e3f7;
  color: #59459b;
}

.aug-chip.silver {
  background: rgba(27, 43, 39, 0.07);
  color: #5e7480;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 18px;
}

.explain h4 {
  margin: 0 0 4px;
  font-size: 11.5px;
  font-weight: 700;
}

.explain ul {
  margin: 0;
  padding-left: 15px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.explain li {
  font-size: 12px;
  line-height: 1.65;
  color: var(--ink-soft);
}

.explain.why h4 {
  color: var(--accent-deep);
}

.explain.how h4 {
  color: var(--gold);
}

.explain.not h4 {
  color: #a4761c;
}

.explain.weak h4 {
  color: var(--danger);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 14px;
  font-size: 12px;
  color: var(--muted);
}

.pager .btn {
  padding: 5px 14px;
}

.pager .btn:disabled {
  opacity: 0.45;
}

@media (max-width: 720px) {
  .detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .sample-note {
    margin-left: 0;
  }
}

/* 极值 */
.extremes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.extreme {
  padding: 16px 18px;
}

.extreme-label {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.1em;
  color: var(--muted);
}

.extreme.best .extreme-label {
  color: var(--gold);
}

.extreme-body {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 8px;
}

.extreme-avatar {
  width: 42px;
  height: 42px;
  border-radius: 11px;
}

.extreme-body > div {
  flex: 1;
  min-width: 0;
}

.extreme-body h4 {
  margin: 0;
  font-size: 14px;
}

.extreme-body p {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--muted);
}

.extreme-combo {
  color: var(--gold) !important;
  font-weight: 600;
}

.extreme-body strong {
  font-size: 21px;
  color: var(--accent-deep);
}

.extreme.worst .extreme-body strong {
  color: var(--muted);
}

.privacy {
  margin: 4px 0 0;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--muted);
}

.empty {
  padding: 44px 28px;
  text-align: center;
}

.empty h3 {
  margin: 0 0 8px;
  font-size: 16px;
}

.empty p {
  max-width: 520px;
  margin: 0 auto;
  font-size: 13px;
  line-height: 1.85;
  color: var(--muted);
}

@media (max-width: 860px) {
  .scorecard {
    grid-template-columns: 1fr;
    justify-items: center;
    text-align: center;
  }

  .tags {
    justify-content: center;
  }

  .quick {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    text-align: left;
  }

  .dim-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .extremes {
    grid-template-columns: 1fr;
  }

  .bar .btn {
    margin-left: 0;
  }
}

@media (max-width: 560px) {
  .quick {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .chart {
    height: 120px;
  }

  .col-score {
    display: none;
  }
}
</style>
