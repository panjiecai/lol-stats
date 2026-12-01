<script setup lang="ts">
import { computed, ref } from "vue"
import {
  archLabel,
  heroCombos,
  rankHeroes,
  satisfactionData,
  type HeroFunRow,
} from "../../src/satisfaction"
import { avatarStyle } from "../championArt"

const emit = defineEmits<{ (event: "open-mine"): void }>()

type Mode = "fun" | "unique"
const mode = ref<Mode>("fun")
const role = ref("")
const keyword = ref("")
const expanded = ref<number | null>(null)

const roles = computed(() => {
  const seen = new Map<string, string>()
  for (const hero of satisfactionData.heroes) {
    if (!seen.has(hero.role)) seen.set(hero.role, hero.roleCn)
  }
  return [...seen.entries()].map(([value, label]) => ({ value, label }))
})

const rows = computed(() => {
  let list = rankHeroes(satisfactionData, mode.value, role.value || undefined)
  const kw = keyword.value.trim()
  if (kw) list = list.filter((hero) => hero.name.includes(kw))
  return list
})

const podium = computed(() => rows.value.slice(0, 3))
const rest = computed(() => rows.value.slice(3))
const top = computed(() => satisfactionData.heroes.find((hero) => hero.rank === 1))
const bottom = computed(() => [...satisfactionData.heroes].sort((a, b) => a.fun - b.fun)[0])

function scoreOf(hero: HeroFunRow) {
  return mode.value === "unique" ? hero.unique : hero.fun
}

function comboText(hero: HeroFunRow) {
  if (!hero.best) return "没有 ≥55 强度的专属胡法"
  return `${hero.best.label} · ${hero.best.archCn}`
}

function comboMeta(hero: HeroFunRow) {
  if (!hero.best) return ""
  const win = hero.best.liftWin >= 0 ? `+${(hero.best.liftWin * 100).toFixed(1)}pp` : `${(hero.best.liftWin * 100).toFixed(1)}pp`
  return `${hero.best.n} 局 · 胜率 ${win}`
}

function pct(value: number) {
  return `${(value * 100).toFixed(1)}%`
}

function signedPct(value: number) {
  const raw = (value * 100).toFixed(1)
  return value >= 0 ? `+${raw}pp` : `${raw}pp`
}

function toggle(id: number) {
  expanded.value = expanded.value === id ? null : id
}

const podiumOrder = computed(() => {
  // 视觉顺序：2 - 1 - 3
  const list = podium.value
  if (list.length < 3) return list.map((hero, index) => ({ hero, rank: index + 1 }))
  return [
    { hero: list[1], rank: 2 },
    { hero: list[0], rank: 1 },
    { hero: list[2], rank: 3 },
  ]
})
</script>

<template>
  <div class="rank-page">
    <section class="hero">
      <p class="eyebrow">海克斯大乱斗 · 全英雄</p>
      <h1>
        不是<span class="strike">胜率榜</span>，<br />
        是<b>爽度榜</b>。
      </h1>
      <p class="lede">
        杀得多不等于爽。我们把爽感拆成两层：<b>廉价爽</b>（击杀、爆发、主宰，人人都能拿到）和
        <b>独特爽</b>（英雄 × 强化符文的专属「胡法」，才是决定上限的那一层）。
      </p>
      <div class="hero-stats">
        <div class="stat">
          <span class="stat-label">与胜率的秩相关</span>
          <strong class="mono">{{ satisfactionData.spearmanWinFun.toFixed(3) }}</strong>
          <span class="stat-note">几乎不相关</span>
        </div>
        <div class="stat">
          <span class="stat-label">爽度第一</span>
          <strong class="mono">{{ top?.fun.toFixed(1) }}</strong>
          <span class="stat-note">{{ top?.name }} · 胜率只排第 {{ top?.winRank }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">垫底</span>
          <strong class="mono">{{ bottom?.fun.toFixed(1) }}</strong>
          <span class="stat-note">{{ bottom?.name }} · 打不还手</span>
        </div>
        <div class="stat">
          <span class="stat-label">样本</span>
          <strong class="mono">{{ (satisfactionData.matches / 10000).toFixed(1) }} 万局</strong>
          <span class="stat-note">173 位英雄 · {{ satisfactionData.samplePlayers.toLocaleString("zh-CN") }} 名玩家</span>
        </div>
      </div>
      <button class="cta" @click="emit('open-mine')">
        算我自己的爽感 <span aria-hidden="true">→</span>
      </button>
    </section>

    <section class="board">
      <div class="toolbar">
        <div class="segmented">
          <button :class="{ active: mode === 'fun' }" @click="mode = 'fun'">总爽度</button>
          <button :class="{ active: mode === 'unique' }" @click="mode = 'unique'">独特爽法</button>
        </div>

        <div class="chips">
          <button :class="['chip', { active: role === '' }]" @click="role = ''">全部</button>
          <button
            v-for="item in roles"
            :key="item.value"
            :class="['chip', { active: role === item.value }]"
            @click="role = item.value"
          >
            {{ item.label }}
          </button>
        </div>

        <input v-model="keyword" class="search" type="search" placeholder="搜英雄名" />
      </div>

      <p v-if="mode === 'unique'" class="mode-note">
        单独按「独特爽法」排序：只奖励那些能把强化组合玩出乘算效果、或换一种玩法赢的英雄。没有专属胡法的英雄在这里会掉到 0 分。
      </p>

      <div v-if="podium.length" class="podium">
        <article
          v-for="item in podiumOrder"
          :key="item.hero.id"
          :class="['podium-card', `p${item.rank}`]"
        >
          <span class="podium-rank">{{ item.rank }}</span>
          <i class="champ-art podium-avatar" :style="avatarStyle(item.hero.id, 64)" :aria-label="item.hero.name" />
          <h3>{{ item.hero.name }}</h3>
          <p class="podium-role">{{ item.hero.roleCn }}</p>
          <p class="podium-combo">{{ comboText(item.hero) }}</p>
          <strong class="podium-score mono">{{ scoreOf(item.hero).toFixed(1) }}</strong>
        </article>
      </div>

      <ol class="list">
        <li v-for="(hero, index) in rest" :key="hero.id" class="row-wrap">
          <button class="row" :class="{ open: expanded === hero.id }" @click="toggle(hero.id)">
            <span class="rank mono">{{ index + 4 }}</span>
            <i class="champ-art avatar" :style="avatarStyle(hero.id, 38)" :aria-label="hero.name" />
            <span class="ident">
              <strong>{{ hero.name }}</strong>
              <small>{{ hero.roleCn }} · 胜率 {{ pct(hero.winRate) }}</small>
            </span>
            <span class="combo">
              <span class="combo-label">{{ comboText(hero) }}</span>
              <small v-if="hero.best">{{ comboMeta(hero) }}</small>
            </span>
            <span class="bar" aria-hidden="true">
              <i :style="{ width: `${Math.max(scoreOf(hero), 1.5)}%` }" />
            </span>
            <span class="score mono">{{ scoreOf(hero).toFixed(1) }}</span>
          </button>

          <div v-if="expanded === hero.id" class="detail">
            <div class="detail-grid">
              <div><span>总爽度</span><b class="mono">{{ hero.fun.toFixed(1) }}</b></div>
              <div><span>独特爽法</span><b class="mono">{{ hero.unique.toFixed(1) }}</b></div>
              <div><span>基础爽感</span><b class="mono">{{ hero.basic.toFixed(1) }}</b></div>
              <div><span>稳定性</span><b class="mono">{{ hero.stability.toFixed(1) }}</b></div>
              <div><span>中位单局</span><b class="mono">{{ hero.median.toFixed(1) }}</b></div>
              <div><span>高爽率</span><b class="mono">{{ pct(hero.highRate) }}</b></div>
              <div><span>坐牢率</span><b class="mono">{{ pct(hero.lowRate) }}</b></div>
              <div><span>样本</span><b class="mono">{{ hero.n.toLocaleString("zh-CN") }} 局</b></div>
            </div>

            <div v-if="heroCombos(hero.id).length" class="detail-combos">
              <h4>已识别胡法 <small>按强度排序，只收 ≥55</small></h4>
              <ul>
                <li v-for="combo in heroCombos(hero.id).slice(0, 6)" :key="`${combo.a}-${combo.b}`">
                  <span class="combo-name">{{ combo.label }}</span>
                  <span class="tag">{{ archLabel(combo.arch) }}</span>
                  <span class="combo-stat mono">{{ combo.power.toFixed(1) }} 强度</span>
                  <span class="combo-stat mono">{{ combo.n }} 局</span>
                  <span class="combo-stat mono">{{ signedPct(combo.liftWin) }}</span>
                </li>
              </ul>
            </div>
            <p v-else class="detail-empty">
              这个英雄没有 ≥55 强度的专属组合 —— 只能吃通用爽感，所以上限低。
            </p>
          </div>
        </li>
      </ol>

      <p v-if="!rows.length" class="empty">没有匹配的英雄。</p>
    </section>

    <section class="how">
      <h2>榜单怎么算的</h2>
      <div class="how-grid">
        <div>
          <span class="how-index">01</span>
          <h3>先砍掉廉价爽</h3>
          <p>
            击杀、伤害占比、主宰率合成「基础爽感」，单局封顶 72 分。杀得再多也就这么多 ——
            这也是为什么纯 carry 局的上限不高。
          </p>
        </div>
        <div>
          <span class="how-index">02</span>
          <h3>再奖励独特胡法</h3>
          <p>
            从 9.8 万局里挖出「英雄 × 强化组合」，用胜率、伤害、击杀的提升幅度衡量强度，
            再用「这个组合只对这个英雄有用」的独特性加权。
          </p>
        </div>
        <div>
          <span class="how-index">03</span>
          <h3>最后合成爽度</h3>
          <p>
            总爽度 = 独特爽法 × 0.75 + 基础爽感 × 0.15 + 稳定性 × 0.10。
            独特爽法决定了天花板，基础和稳定只决定下限。
          </p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.rank-page {
  padding-top: 34px;
}

.hero {
  padding: 8px 0 30px;
}

.eyebrow {
  margin: 0 0 12px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--accent);
}

h1 {
  margin: 0;
  font-size: clamp(30px, 5vw, 48px);
  line-height: 1.14;
  letter-spacing: -0.02em;
  font-weight: 800;
}

h1 b {
  color: var(--accent-deep);
}

.strike {
  position: relative;
  color: var(--muted);
  font-weight: 500;
}

.strike::after {
  content: "";
  position: absolute;
  left: -3%;
  right: -3%;
  top: 56%;
  height: 0.09em;
  background: var(--danger);
  opacity: 0.72;
  transform: rotate(-1.4deg);
}

.lede {
  max-width: 660px;
  margin: 16px 0 0;
  font-size: 15px;
  line-height: 1.85;
  color: var(--ink-soft);
}

.lede b {
  color: var(--accent-deep);
}

.hero-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-top: 26px;
}

.stat {
  padding: 14px 16px;
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stat-label {
  font-size: 11.5px;
  color: var(--muted);
  font-weight: 600;
}

.stat strong {
  font-size: 23px;
  letter-spacing: -0.01em;
  color: var(--ink);
}

.stat-note {
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.4;
}

.cta {
  margin-top: 22px;
  padding: 11px 20px;
  border-radius: 11px;
  background: var(--accent);
  color: #fff;
  font-size: 13.5px;
  font-weight: 700;
  box-shadow: 0 8px 20px rgba(46, 125, 107, 0.26);
  transition: 0.18s ease;
}

.cta:hover {
  background: var(--accent-deep);
  transform: translateY(-1px);
}

.board {
  margin-top: 8px;
  padding: 16px;
  border-radius: 20px;
  background: var(--surface);
  border: 1px solid var(--line);
  box-shadow: var(--shadow);
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--line);
}

.segmented {
  display: flex;
  gap: 3px;
  padding: 3px;
  border-radius: 10px;
  background: rgba(27, 43, 39, 0.05);
}

.segmented button {
  padding: 6px 13px;
  border-radius: 8px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-soft);
}

.segmented button.active {
  background: var(--surface);
  color: var(--accent-deep);
  box-shadow: var(--shadow-soft);
}

.chips {
  display: flex;
  gap: 5px;
  flex-wrap: wrap;
}

.chip {
  padding: 5px 11px;
  border-radius: 999px;
  border: 1px solid var(--line);
  font-size: 12px;
  color: var(--ink-soft);
  background: var(--surface-soft);
}

.chip.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-deep);
  font-weight: 600;
}

.search {
  margin-left: auto;
  width: 148px;
  padding: 6px 11px;
  border-radius: 9px;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  font-size: 12.5px;
}

.search:focus {
  outline: 2px solid rgba(46, 125, 107, 0.24);
  outline-offset: 1px;
  background: var(--surface);
}

.mode-note {
  margin: 12px 0 0;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--muted);
}

.podium {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 18px 0 8px;
  align-items: end;
}

.podium-card {
  position: relative;
  padding: 18px 16px 16px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: linear-gradient(180deg, #fbfdfc, #f4f8f7);
  text-align: center;
}

.podium-card.p1 {
  border-color: rgba(192, 138, 30, 0.34);
  background: linear-gradient(180deg, #fff9ea, #fdf3d9);
  box-shadow: 0 12px 26px rgba(192, 138, 30, 0.14);
  padding-top: 26px;
  padding-bottom: 22px;
}

.champ-art {
  display: block;
  background-repeat: no-repeat;
  background-color: #e3ebe8;
}

.podium-avatar {
  width: 64px;
  height: 64px;
  margin: 0 auto;
  border-radius: 15px;
  border: 2px solid #fff;
  box-shadow: var(--shadow-soft);
}

.podium-card.p1 .podium-avatar {
  box-shadow: 0 6px 18px rgba(192, 138, 30, 0.22);
}

.podium-rank {
  position: absolute;
  top: 10px;
  left: 12px;
  font-size: 12px;
  font-weight: 800;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}

.podium-card.p1 .podium-rank {
  color: var(--gold);
}

.podium-card h3 {
  margin: 8px 0 2px;
  font-size: 16px;
}

.podium-role {
  margin: 0;
  font-size: 11.5px;
  color: var(--muted);
}

.podium-combo {
  margin: 8px 0 0;
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink-soft);
  min-height: 34px;
}

.podium-score {
  display: block;
  margin-top: 6px;
  font-size: 21px;
  color: var(--accent-deep);
}

.podium-card.p1 .podium-score {
  color: var(--gold);
  font-size: 25px;
}

.list {
  list-style: none;
  margin: 6px 0 0;
  padding: 0;
}

.row-wrap + .row-wrap {
  border-top: 1px solid var(--line);
}

.row {
  width: 100%;
  display: grid;
  grid-template-columns: 30px 40px minmax(96px, 1.1fr) minmax(150px, 2fr) 88px 52px;
  align-items: center;
  gap: 10px;
  padding: 9px 8px;
  border-radius: 10px;
  text-align: left;
  transition: background 0.14s ease;
}

.row:hover,
.row.open {
  background: var(--surface-soft);
}

.rank {
  font-size: 12px;
  color: var(--muted);
  text-align: right;
}

.avatar {
  width: 38px;
  height: 38px;
  border-radius: 10px;
}

.ident {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.ident strong {
  font-size: 13.5px;
  font-weight: 600;
}

.ident small,
.combo small {
  font-size: 11px;
  color: var(--muted);
}

.combo {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}

.combo-label {
  font-size: 12.5px;
  color: var(--ink-soft);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.bar {
  height: 6px;
  border-radius: 3px;
  background: rgba(27, 43, 39, 0.07);
  overflow: hidden;
}

.bar i {
  display: block;
  height: 100%;
  border-radius: 3px;
  background: linear-gradient(90deg, #8fbfae, var(--accent));
}

.score {
  font-size: 14.5px;
  font-weight: 700;
  color: var(--accent-deep);
  text-align: right;
}

.detail {
  padding: 4px 8px 16px 88px;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  padding: 12px;
  border-radius: 12px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
}

.detail-grid div {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.detail-grid span {
  font-size: 11px;
  color: var(--muted);
}

.detail-grid b {
  font-size: 15px;
}

.detail-combos {
  margin-top: 12px;
}

.detail-combos h4 {
  margin: 0 0 6px;
  font-size: 12.5px;
  color: var(--ink-soft);
}

.detail-combos h4 small {
  font-weight: 400;
  color: var(--muted);
  margin-left: 6px;
}

.detail-combos ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.detail-combos li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-radius: 8px;
  background: var(--surface-soft);
  font-size: 12px;
}

.combo-name {
  font-weight: 600;
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tag {
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-deep);
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
}

.combo-stat {
  color: var(--muted);
  white-space: nowrap;
}

.detail-empty {
  margin: 12px 0 0;
  font-size: 12.5px;
  color: var(--muted);
}

.empty {
  padding: 28px;
  text-align: center;
  color: var(--muted);
  font-size: 13px;
}

.how {
  margin-top: 42px;
}

.how h2 {
  font-size: 19px;
  margin: 0 0 16px;
}

.how-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.how-grid > div {
  padding: 18px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.66);
  border: 1px solid var(--line);
}

.how-index {
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.1em;
  color: var(--gold);
}

.how-grid h3 {
  margin: 6px 0 6px;
  font-size: 14px;
}

.how-grid p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.8;
  color: var(--ink-soft);
}

@media (max-width: 860px) {
  .hero-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .row {
    grid-template-columns: 26px 36px minmax(0, 1fr) 52px;
    gap: 8px;
  }

  .row .combo,
  .row .bar {
    display: none;
  }

  .detail {
    padding-left: 10px;
  }

  .detail-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .how-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .podium {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .podium-card {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) auto;
    align-items: center;
    gap: 4px 12px;
    text-align: left;
    padding: 12px 14px;
    min-width: 0;
  }

  .podium-card.p1 {
    padding: 12px 14px;
    order: -1;
  }

  .podium-combo {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .podium-avatar {
    grid-row: span 3;
  }

  .podium-card h3 {
    margin: 0;
    font-size: 14px;
  }

  .podium-role,
  .podium-combo {
    margin: 0;
    min-height: 0;
  }

  .podium-combo {
    grid-column: 2;
    font-size: 11px;
  }

  .podium-score,
  .podium-card.p1 .podium-score {
    grid-column: 3;
    grid-row: 1;
    margin: 0;
    font-size: 19px;
  }

  .podium-rank {
    display: none;
  }

  .search {
    margin-left: 0;
    width: 100%;
  }
}
</style>
