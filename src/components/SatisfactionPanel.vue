<script setup lang="ts">
import { computed, ref } from "vue"
import { Flame, Info, Sparkles, Trophy } from "lucide-vue-next"
import {
  buildAugmentRarityMap,
  buildSatisfactionProfile,
  rankHeroes,
  satisfactionData,
  type FunRankMode,
  type GameSatisfaction,
  type HeroFunRow,
} from "../satisfaction"
import type { ChampionSummaryItem, GameAssetEntry, RecentGame } from "../types"
import { championName } from "../utils"
import ChampionAvatar from "./ChampionAvatar.vue"

const props = defineProps<{
  games: RecentGame[]
  champions: Record<number, ChampionSummaryItem>
  augments?: GameAssetEntry[]
}>()

const dataset = satisfactionData
const rankMode = ref<FunRankMode>("fun")
const roleFilter = ref("")
const showAll = ref(false)

const rarityMap = computed(() => buildAugmentRarityMap(props.augments || []))

const profile = computed(() =>
  buildSatisfactionProfile(props.games, {
    augmentRarity: rarityMap.value.size ? rarityMap.value : undefined,
    championNameOf: (championId) => championLabel(championId),
  }),
)

function championLabel(championId: number) {
  const name = championName(props.champions, championId)
  if (name && !name.startsWith("英雄 ")) return name
  return dataset.heroes.find((hero) => hero.id === championId)?.name || name
}

const roles = computed(() => {
  const seen = new Set<string>()
  for (const hero of dataset.heroes) {
    if (hero.role) seen.add(hero.role)
  }
  const label = new Map<string, string>()
  for (const hero of dataset.heroes) {
    if (!label.has(hero.role)) label.set(hero.role, hero.roleCn)
  }
  return [...seen].map((role) => ({ role, label: label.get(role) || role }))
})

const rankedRows = computed(() => {
  const rows = rankHeroes(dataset, rankMode.value, roleFilter.value || undefined)
  if (rankMode.value === "role" && roleFilter.value) {
    return [...rows].sort((left, right) => left.roleRank - right.roleRank)
  }
  return rows
})

const visibleRows = computed(() => (showAll.value ? rankedRows.value : rankedRows.value.slice(0, 12)))
const bottomRows = computed(() => dataset.heroes.slice(-3).reverse())

const dimRows = computed(() => [
  { key: "kill", label: "击杀", value: profile.value.dims.kill, hint: "击杀数、伤害转化、参团" },
  { key: "damage", label: "输出", value: profile.value.dims.damage, hint: "伤害占比、分均伤害" },
  { key: "build", label: "成型", value: profile.value.dims.build, hint: "强化数量与稀有度、装备" },
  { key: "domination", label: "主宰", value: profile.value.dims.domination, hint: "胜负、人头差、结束速度" },
  { key: "highlight", label: "高光", value: profile.value.dims.highlight, hint: "零死多杀、超神、40% 伤占" },
  { key: "combo", label: "胡法", value: profile.value.dims.combo, hint: "英雄专属强化组合强度" },
])

const chartGames = computed(() => profile.value.games.slice(0, 20).reverse())

const recentGames = computed(() => profile.value.games.slice(0, 10))

const hasData = computed(() => profile.value.dataReady)

function barHeight(score: number) {
  return `${Math.max(6, Math.min(100, score))}%`
}

function scoreTone(score: number) {
  if (score >= 75) return "high"
  if (score >= 55) return "mid"
  if (score >= 40) return "low"
  return "pain"
}

function percent(value: number) {
  return `${(value * 100).toFixed(0)}%`
}

function fixed(value: number, digits = 1) {
  return value.toFixed(digits)
}

function comboText(game: GameSatisfaction) {
  if (!game.combo) return "—"
  return `${game.combo.label} · ${game.combo.archCn}`
}

function gameTime(timestamp: number) {
  const date = new Date(timestamp)
  const pad = (value: number) => String(value).padStart(2, "0")
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function rankScore(row: HeroFunRow) {
  return rankMode.value === "unique" ? row.unique : row.fun
}
</script>

<template>
  <section class="sat-panel">
    <header class="sat-head">
      <div class="sat-head-main">
        <div class="sat-title">
          <Flame :size="18" />
          <strong>爽感指数</strong>
          <span class="sat-badge">两层模型</span>
        </div>
        <p class="sat-sub">
          近 {{ profile.sampleGames || 0 }} 局海克斯大乱斗（样本 {{ dataset.matches.toLocaleString() }} 局 ·
          胜率与爽度秩相关 {{ dataset.spearmanWinFun }}）
        </p>
      </div>
      <div v-if="hasData" class="sat-head-score" :class="scoreTone(profile.avg)">
        <strong>{{ fixed(profile.avg) }}</strong>
        <span>/ 100</span>
      </div>
    </header>

    <div v-if="!hasData" class="sat-empty">
      <Info :size="16" />
      <span>
        当前筛选下没有海克斯大乱斗对局（队列 {{ dataset.queueId }}、时长 ≥
        {{ Math.round(dataset.minDuration / 60) }} 分钟）。爽感值只统计该模式，避免和其他模式混算。
      </span>
    </div>

    <template v-else>
      <div class="sat-tagline">
        <div class="sat-tags">
          <span v-for="tag in profile.tags" :key="tag" class="sat-tag">{{ tag }}</span>
        </div>
        <div class="sat-tagline-meta">
          全服前 {{ Math.max(1, 100 - Math.round(profile.percentile)) }}% ·
          中位 {{ fixed(profile.median) }} · P90 {{ fixed(profile.p90) }} ·
          高爽率 {{ percent(profile.highRate) }} · 坐牢率 {{ percent(profile.lowRate) }}
        </div>
      </div>

      <div class="sat-body">
        <section class="sat-dims">
          <div v-for="dim in dimRows" :key="dim.key" class="sat-dim" :title="dim.hint">
            <span class="sat-dim-label">{{ dim.label }}</span>
            <div class="sat-dim-track">
              <div class="sat-dim-fill" :style="{ width: `${Math.min(100, dim.value)}%` }"></div>
            </div>
            <strong>{{ fixed(dim.value, 0) }}</strong>
          </div>
        </section>

        <section class="sat-chart">
          <header>
            <span>近 {{ chartGames.length }} 局走势</span>
            <em v-if="profile.trend !== 0" :class="profile.trend > 0 ? 'up' : 'down'">
              {{ profile.trend > 0 ? "+" : "" }}{{ fixed(profile.trend) }}
            </em>
          </header>
          <div class="sat-bars">
            <div
              v-for="game in chartGames"
              :key="game.gameId"
              class="sat-bar"
              :class="[scoreTone(game.score), { combo: Boolean(game.combo) }]"
              :title="`${championLabel(game.championId)} · ${game.win ? '胜' : '负'} · ${game.score.toFixed(1)} 分`"
            >
              <div class="sat-bar-fill" :style="{ height: barHeight(game.score) }"></div>
            </div>
          </div>
          <div class="sat-bar-axis">
            <span>{{ chartGames.length }} 局前</span>
            <span>最新</span>
          </div>
        </section>
      </div>

      <section class="sat-games">
        <header>
          <span>最近 {{ recentGames.length }} 局明细</span>
          <em>胡法局带金框</em>
        </header>
        <table>
          <thead>
            <tr>
              <th>时间</th>
              <th>英雄</th>
              <th>结果</th>
              <th>K / D / A</th>
              <th>伤害占比</th>
              <th>本局胡法</th>
              <th class="num">爽感</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="game in recentGames" :key="game.gameId" :class="{ combo: Boolean(game.combo) }">
              <td class="dim">{{ gameTime(game.gameCreation) }}</td>
              <td class="champ">{{ championLabel(game.championId) }}</td>
              <td :class="game.win ? 'win' : 'lose'">{{ game.win ? "胜" : "负" }}</td>
              <td>{{ game.kills }} / {{ game.deaths }} / {{ game.assists }}</td>
              <td>{{ percent(game.dmgShare) }}</td>
              <td class="combo-cell">
                <span v-if="game.combo" class="combo-pill" :class="game.combo.arch">
                  {{ comboText(game) }}
                </span>
                <span v-else class="dim">—</span>
              </td>
              <td class="num">
                <strong :class="['score', scoreTone(game.score)]">{{ fixed(game.score) }}</strong>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="sat-board">
        <header class="sat-board-head">
          <div class="sat-title">
            <Trophy :size="16" />
            <strong>全英雄爽度榜</strong>
            <span class="sat-badge">独特爽法 75% · 基础 15% · 稳定 10%</span>
          </div>
          <div class="sat-board-modes">
            <button
              type="button"
              :class="{ active: rankMode === 'fun' }"
              @click="rankMode = 'fun'"
            >
              总榜
            </button>
            <button
              type="button"
              :class="{ active: rankMode === 'unique' }"
              @click="rankMode = 'unique'"
            >
              独特爽法
            </button>
          </div>
        </header>

        <div class="sat-role-filter">
          <button type="button" :class="{ active: !roleFilter }" @click="roleFilter = ''">全部</button>
          <button
            v-for="role in roles"
            :key="role.role"
            type="button"
            :class="{ active: roleFilter === role.role }"
            @click="roleFilter = roleFilter === role.role ? '' : role.role"
          >
            {{ role.label }}
          </button>
        </div>

        <ol class="sat-rank-list">
          <li v-for="row in visibleRows" :key="row.id">
            <span class="sat-rank-index">{{ rankMode === "unique" ? "" : row.rank }}</span>
            <ChampionAvatar :champion-id="row.id" :champions="champions" :size="28" />
            <div class="sat-rank-main">
              <div class="sat-rank-name">
                <strong>{{ championLabel(row.id) }}</strong>
                <em>{{ row.roleCn }}</em>
                <span v-if="row.best" class="sat-arch" :class="row.best.arch">
                  {{ row.best.archCn }}
                </span>
              </div>
              <div class="sat-rank-combo">
                <span v-if="row.best">{{ row.best.label }}</span>
                <span v-else class="dim">无 ≥55 强度胡法</span>
                <em v-if="row.best">
                  {{ row.best.n }} 局 · 胜率 +{{ (row.best.liftWin * 100).toFixed(1) }}pp · 伤害
                  +{{ (row.best.liftDmg * 100).toFixed(1) }}pp
                </em>
              </div>
            </div>
            <div class="sat-rank-score">
              <strong :class="['score', scoreTone(rankScore(row))]">{{ fixed(rankScore(row)) }}</strong>
              <span v-if="rankMode === 'fun'">独特 {{ fixed(row.unique) }}</span>
              <span v-else>基础 {{ fixed(row.basic) }}</span>
            </div>
          </li>
        </ol>

        <div class="sat-board-foot">
          <button v-if="rankedRows.length > 12" type="button" @click="showAll = !showAll">
            {{ showAll ? "收起" : `展开全部 ${rankedRows.length} 位` }}
          </button>
          <span class="sat-bottom">
            垫底：{{ bottomRows.map((row) => `${championLabel(row.id)} ${fixed(row.fun)}`).join(" · ") }}
          </span>
        </div>
      </section>

      <footer class="sat-note">
        <Sparkles :size="14" />
        <span>
          爽感 = 廉价爽（击杀/输出/主宰，上限封顶 72）× 独特爽法加成。凑出英雄专属胡法时按
          <b>{{ "+45% × 组合强度" }}</b> 提上限，所以胜率高但没胡法的英雄不一定排前面。
          <template v-if="profile.bestCombo">
            本账号最强胡法：{{ profile.bestCombo.label }}（{{ profile.bestCombo.archCn }} · 强度
            {{ fixed(profile.bestCombo.power) }}，{{ profile.bestCombo.n }} 局）。
          </template>
          <template v-else>本账号近 {{ profile.sampleGames }} 局尚未凑出英雄专属胡法。</template>
        </span>
      </footer>
    </template>
  </section>
</template>

<style scoped>
.sat-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px 18px;
  border: 1px solid #d8dee8;
  border-radius: 7px;
  background: #fff;
  box-shadow: 0 8px 24px rgb(30 45 70 / 6%);
  color: #263238;
}

.sat-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.sat-title {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #2e7d6b;
  font-size: 15px;
}

.sat-title strong {
  color: #1d3b34;
  font-size: 15px;
}

.sat-badge {
  border-radius: 999px;
  background: #e8f2ee;
  color: #3c6f60;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
}

.sat-sub {
  margin: 6px 0 0;
  color: #6a7d83;
  font-size: 12px;
  line-height: 1.5;
}

.sat-head-score {
  display: flex;
  align-items: baseline;
  gap: 4px;
  flex-shrink: 0;
}

.sat-head-score strong {
  font-size: 40px;
  font-variant-numeric: tabular-nums;
  font-weight: 800;
  line-height: 1;
}

.sat-head-score span {
  color: #8a9aa0;
  font-size: 12px;
}

.sat-head-score.high strong {
  color: #b4761c;
}

.sat-head-score.mid strong {
  color: #2e7d6b;
}

.sat-head-score.low strong {
  color: #6a7d83;
}

.sat-head-score.pain strong {
  color: #a4544a;
}

.sat-empty {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  border: 1px dashed #cfd8e2;
  border-radius: 6px;
  background: #f7f9fb;
  color: #6a7d83;
  font-size: 12.5px;
  line-height: 1.6;
  padding: 12px 14px;
}

.sat-tagline {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.sat-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.sat-tag {
  border-radius: 999px;
  background: #f3efe4;
  color: #8a6a20;
  font-size: 11.5px;
  font-weight: 600;
  padding: 3px 10px;
}

.sat-tagline-meta {
  color: #6a7d83;
  font-size: 12px;
}

.sat-body {
  display: grid;
  grid-template-columns: minmax(240px, 1fr) minmax(260px, 1.1fr);
  gap: 18px;
  align-items: stretch;
}

.sat-dims {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.sat-dim {
  display: grid;
  grid-template-columns: 34px minmax(0, 1fr) 30px;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}

.sat-dim-label {
  color: #6a7d83;
}

.sat-dim-track {
  height: 7px;
  border-radius: 999px;
  background: #eef2f5;
  overflow: hidden;
}

.sat-dim-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #7fb8a8, #2e7d6b);
}

.sat-dim strong {
  color: #33484f;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  text-align: right;
}

.sat-chart {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.sat-chart header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  color: #6a7d83;
  font-size: 12px;
}

.sat-chart header em {
  font-style: normal;
  font-weight: 700;
}

.sat-chart header em.up {
  color: #b4761c;
}

.sat-chart header em.down {
  color: #2e7d6b;
}

.sat-bars {
  display: flex;
  align-items: flex-end;
  gap: 3px;
  height: 82px;
  border-bottom: 1px solid #e6ecf1;
  padding-bottom: 2px;
}

.sat-bar {
  position: relative;
  flex: 1;
  height: 100%;
  display: flex;
  align-items: flex-end;
}

.sat-bar-fill {
  width: 100%;
  border-radius: 3px 3px 0 0;
  background: #b9c6cf;
}

.sat-bar.high .sat-bar-fill {
  background: linear-gradient(180deg, #e0b56a, #c08a2c);
}

.sat-bar.mid .sat-bar-fill {
  background: linear-gradient(180deg, #7fb8a8, #3f8b78);
}

.sat-bar.low .sat-bar-fill {
  background: #aebbc4;
}

.sat-bar.pain .sat-bar-fill {
  background: #c99b95;
}

.sat-bar.combo .sat-bar-fill {
  box-shadow: 0 0 0 1.5px #c08a2c;
}

.sat-bar-axis {
  display: flex;
  justify-content: space-between;
  color: #9aa9b0;
  font-size: 11px;
}

.sat-games header,
.sat-board-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.sat-games header {
  color: #4a5f66;
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 8px;
}

.sat-games header em {
  color: #9aa9b0;
  font-size: 11.5px;
  font-style: normal;
  font-weight: 500;
}

.sat-games table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.sat-games th {
  color: #7c8d94;
  font-size: 11.5px;
  font-weight: 600;
  padding: 6px 8px;
  text-align: left;
  border-bottom: 1px solid #e6ecf1;
  white-space: nowrap;
}

.sat-games td {
  padding: 6px 8px;
  border-bottom: 1px solid #f1f5f7;
  white-space: nowrap;
}

.sat-games tr.combo td {
  background: #fdf8ec;
}

.sat-games .dim {
  color: #8a9aa0;
}

.sat-games .champ {
  font-weight: 600;
}

.sat-games .win {
  color: #b4761c;
  font-weight: 700;
}

.sat-games .lose {
  color: #2e7d6b;
  font-weight: 700;
}

.sat-games .num {
  text-align: right;
}

.sat-games .combo-cell {
  max-width: 240px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.combo-pill {
  display: inline-block;
  border-radius: 999px;
  background: #f6e7c4;
  color: #8a6a20;
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
}

.combo-pill.siege {
  background: #e2eef8;
  color: #2f5c86;
}

.combo-pill.tank,
.combo-pill.utility {
  background: #e8f2ee;
  color: #3c6f60;
}

.score {
  font-variant-numeric: tabular-nums;
  font-weight: 800;
}

.score.high {
  color: #b4761c;
}

.score.mid {
  color: #2e7d6b;
}

.score.low {
  color: #6a7d83;
}

.score.pain {
  color: #a4544a;
}

.sat-board {
  border-top: 1px solid #eef2f5;
  padding-top: 12px;
}

.sat-board-modes {
  display: flex;
  gap: 4px;
  border-radius: 999px;
  background: #f1f5f7;
  padding: 3px;
}

.sat-board-modes button,
.sat-role-filter button {
  border: 0;
  background: transparent;
  border-radius: 999px;
  color: #6a7d83;
  cursor: pointer;
  font-size: 12px;
  font-weight: 600;
  padding: 4px 12px;
}

.sat-board-modes button.active {
  background: #fff;
  color: #1d3b34;
  box-shadow: 0 1px 3px rgb(30 45 70 / 12%);
}

.sat-role-filter {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  margin: 10px 0 6px;
}

.sat-role-filter button {
  padding: 3px 10px;
  font-size: 11.5px;
  font-weight: 500;
}

.sat-role-filter button.active {
  background: #e8f2ee;
  color: #2e7d6b;
  font-weight: 700;
}

.sat-rank-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.sat-rank-list li {
  display: grid;
  grid-template-columns: 26px 28px minmax(0, 1fr) 80px;
  align-items: center;
  gap: 10px;
  padding: 7px 0;
  border-bottom: 1px solid #f4f7f9;
}

.sat-rank-index {
  color: #9aa9b0;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.sat-rank-main {
  min-width: 0;
}

.sat-rank-name {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}

.sat-rank-name em {
  color: #8a9aa0;
  font-size: 11px;
  font-style: normal;
}

.sat-arch {
  border-radius: 4px;
  background: #f6e7c4;
  color: #8a6a20;
  font-size: 10.5px;
  font-weight: 600;
  padding: 1px 6px;
}

.sat-arch.siege {
  background: #e2eef8;
  color: #2f5c86;
}

.sat-arch.tank,
.sat-arch.utility {
  background: #e8f2ee;
  color: #3c6f60;
}

.sat-rank-combo {
  display: flex;
  align-items: baseline;
  gap: 8px;
  color: #5b6f76;
  font-size: 11.5px;
  margin-top: 2px;
  overflow: hidden;
  white-space: nowrap;
}

.sat-rank-combo em {
  color: #9aa9b0;
  font-style: normal;
  flex-shrink: 0;
}

.sat-rank-combo .dim {
  color: #a6b3b9;
}

.sat-rank-score {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 1px;
}

.sat-rank-score strong {
  font-size: 16px;
}

.sat-rank-score span {
  color: #9aa9b0;
  font-size: 10.5px;
}

.sat-board-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 10px;
  flex-wrap: wrap;
}

.sat-board-foot button {
  border: 1px solid #d8dee8;
  border-radius: 999px;
  background: #fff;
  color: #4a5f66;
  cursor: pointer;
  font-size: 11.5px;
  font-weight: 600;
  padding: 4px 12px;
}

.sat-board-foot button:hover {
  border-color: #9db4ae;
  color: #2e7d6b;
}

.sat-bottom {
  color: #9aa9b0;
  font-size: 11.5px;
}

.sat-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  border-top: 1px dashed #e6ecf1;
  color: #7c8d94;
  font-size: 11.5px;
  line-height: 1.65;
  padding-top: 10px;
}

.sat-note b {
  color: #8a6a20;
}
</style>
