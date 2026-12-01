<script setup lang="ts">
import { computed, ref, watch } from "vue"
import { Flame, Info, Sparkles, Trophy } from "lucide-vue-next"
import {
  augmentLabel,
  augmentRarityOf,
  buildAugmentRarityMap,
  buildSatisfactionProfile,
  explainGame,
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
/** 统计范围：0 表示全部可选对局。 */
const sampleLimit = ref(50)
const SAMPLE_PRESETS = [20, 50, 100, 0]
const PAGE_SIZE = 8
const page = ref(1)
const expandedId = ref<number | null>(null)

const rarityMap = computed(() => buildAugmentRarityMap(props.augments || []))

const profile = computed(() =>
  buildSatisfactionProfile(props.games, {
    augmentRarity: rarityMap.value.size ? rarityMap.value : undefined,
    championNameOf: (championId) => championLabel(championId),
    limit: sampleLimit.value || 999,
  }),
)

const totalPages = computed(() =>
  Math.max(1, Math.ceil(profile.value.games.length / PAGE_SIZE)),
)
/** 可参与统计的局数（已按模式与时长过滤），用来禁用超出范围的档位。 */
const aramCount = computed(
  () =>
    props.games.filter(
      (game) => game.queueId === dataset.queueId && (game.gameDuration || 0) >= dataset.minDuration,
    ).length,
)
const pagedGames = computed(() => {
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

// 本地缓存里可能不足 50 局，档位要自动降到能覆盖的最近一档，避免高亮着一个禁用项。
watch(
  aramCount,
  (count) => {
    if (sampleLimit.value && sampleLimit.value > count) {
      sampleLimit.value = [20, 50, 100].filter((preset) => preset <= count).pop() ?? 0
    }
  },
  { immediate: true },
)

function toggleGame(game: GameSatisfaction) {
  expandedId.value = expandedId.value === game.gameId ? null : game.gameId
}

const assetName = computed(() => {
  const map = new Map<number, string>()
  for (const entry of props.augments || []) {
    if (entry?.id) map.set(entry.id, entry.name)
  }
  return map
})

function augName(id: number) {
  return assetName.value.get(id) || augmentLabel(id)
}

function augTone(id: number) {
  const raw = (props.augments || []).find((entry) => entry.id === id)?.rarity
  const rarity = raw ? raw.replace(/^k/, "").toLowerCase() : augmentRarityOf(id)
  if (rarity === "prismatic") return "prismatic"
  if (rarity === "silver" || rarity === "bronze") return "silver"
  return "gold"
}

function goPage(next: number) {
  page.value = Math.min(totalPages.value, Math.max(1, next))
  expandedId.value = null
}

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
  { key: "perf", label: "L1 表现", value: profile.value.dims.perf ?? 0, hint: "爆杀 / 臭肉 / 丢子 / 数值，只是这局打得好" },
  { key: "universal", label: "L2 通用", value: profile.value.dims.universal ?? 0, hint: "双爆、叠层、高 CD、全增伤、左脚踩右脚" },
  { key: "signature", label: "L3 独特", value: profile.value.dims.signature ?? 0, hint: "英雄专属爽法（大法师寒冰、暴击卢锡安…）" },
])

const chartGames = computed(() => profile.value.games.slice(0, 20).reverse())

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
  if (game.combo) return `${game.combo.label} · ${game.combo.archCn}`
  const tier = game.tiers
  if (!tier) return "—"
  if (tier.l3 > 0) return `${tier.perfCn} + 独特爽`
  if (tier.l2 > 0) return `${tier.perfCn} + 通用爽`
  return `${tier.perfCn}局`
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

      <div class="sat-sample">
        <span class="sat-sample-label">统计范围</span>
        <button
          v-for="preset in SAMPLE_PRESETS"
          :key="preset"
          type="button"
          :disabled="preset > aramCount"
          :class="{ active: sampleLimit === preset }"
          @click="sampleLimit = preset"
        >
          {{ preset ? `近 ${preset} 局` : "全部" }}
        </button>
        <em>只统计海克斯大乱斗，取最近 {{ profile.sampleGames }} 局</em>
      </div>

      <section class="sat-games">
        <header>
          <span>逐局明细 · 第 {{ page }} / {{ totalPages }} 页</span>
          <em>点一行展开：海克斯选择 + 为什么爽 / 怎么胡的 / 为什么不爽 / 烂在哪</em>
        </header>
        <table>
          <thead>
            <tr>
              <th>时间</th>
              <th>英雄</th>
              <th>结果</th>
              <th>K / D / A</th>
              <th>伤害占比</th>
              <th>爽感层级</th>
              <th class="num">爽感</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="game in pagedGames" :key="game.gameId">
              <tr
                :class="{ combo: Boolean(game.combo), open: expandedId === game.gameId }"
                @click="toggleGame(game)"
              >
                <td class="dim">{{ gameTime(game.gameCreation) }}</td>
                <td class="champ">{{ championLabel(game.championId) }}</td>
                <td :class="game.win ? 'win' : 'lose'">{{ game.win ? "胜" : "负" }}</td>
                <td>{{ game.kills }} / {{ game.deaths }} / {{ game.assists }}</td>
                <td>{{ percent(game.dmgShare) }}</td>
                <td class="combo-cell">
                  <span v-if="game.combo" class="combo-pill" :class="game.combo.arch">
                    {{ comboText(game) }}
                  </span>
                  <span v-else class="dim">{{ game.tiers?.label || "—" }}</span>
                </td>
                <td class="num">
                  <strong :class="['score', scoreTone(game.score)]">{{ fixed(game.score) }}</strong>
                  <span class="expand-hint">{{ expandedId === game.gameId ? "收起" : "详情" }}</span>
                </td>
              </tr>
              <tr v-if="expandedId === game.gameId" class="detail-row">
                <td colspan="7">
                  <div class="detail">
                    <div class="detail-augs">
                      <span class="detail-label">海克斯</span>
                      <span
                        v-for="aid in game.augmentIds"
                        :key="aid"
                        class="aug-chip"
                        :class="augTone(aid)"
                      >
                        {{ augName(aid) }}
                      </span>
                      <span v-if="!game.augmentIds.length" class="dim">这局没记录到海克斯</span>
                    </div>
                    <div class="detail-grid">
                      <div class="explain why">
                        <h4>为什么爽</h4>
                        <ul>
                          <li v-for="line in explainMap.get(game.gameId)?.why || []" :key="line">
                            {{ line }}
                          </li>
                        </ul>
                      </div>
                      <div class="explain how">
                        <h4>怎么胡的</h4>
                        <ul>
                          <li v-for="line in explainMap.get(game.gameId)?.how || []" :key="line">
                            {{ line }}
                          </li>
                        </ul>
                      </div>
                      <div class="explain not">
                        <h4>为什么不爽</h4>
                        <ul>
                          <li v-for="line in explainMap.get(game.gameId)?.whyNot || []" :key="line">
                            {{ line }}
                          </li>
                        </ul>
                      </div>
                      <div class="explain weak">
                        <h4>烂在哪</h4>
                        <ul>
                          <li v-for="line in explainMap.get(game.gameId)?.weak || []" :key="line">
                            {{ line }}
                          </li>
                        </ul>
                      </div>
                    </div>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
        <div class="sat-pager">
          <button type="button" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
          <span>{{ page }} / {{ totalPages }}</span>
          <button type="button" :disabled="page >= totalPages" @click="goPage(page + 1)">
            下一页
          </button>
        </div>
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

/* 统计范围选择 */
.sat-sample {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  padding: 8px 10px;
  border: 1px solid #e6ecf1;
  border-radius: 6px;
  background: #f8fafb;
}

.sat-sample-label {
  color: #4a5f66;
  font-size: 12px;
  font-weight: 700;
}

.sat-sample button {
  border: 1px solid #dfe6ec;
  border-radius: 999px;
  background: #fff;
  color: #6a7d83;
  cursor: pointer;
  font-size: 11.5px;
  font-weight: 600;
  padding: 3px 11px;
}

.sat-sample button.active {
  background: #2e7d6b;
  border-color: #2e7d6b;
  color: #fff;
}

.sat-sample button:disabled {
  cursor: default;
  opacity: 0.4;
}

.sat-sample em {
  margin-left: auto;
  color: #9aa9b0;
  font-size: 11px;
  font-style: normal;
}

/* 逐局明细：可展开 */
.sat-games tbody tr {
  cursor: pointer;
}

.sat-games tbody tr:hover td {
  background: #f7fafb;
}

.sat-games tr.open td {
  background: #f2f7f5;
}

.expand-hint {
  display: block;
  color: #9aa9b0;
  font-size: 10px;
  font-weight: 500;
}

tr.detail-row td {
  background: #f8fafb;
  padding: 0 8px 10px;
  white-space: normal;
  cursor: default;
}

.detail {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  border: 1px dashed #dbe4eb;
  border-radius: 6px;
  background: #fff;
}

.detail-augs {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.detail-label {
  color: #7c8d94;
  font-size: 11px;
  font-weight: 700;
  margin-right: 2px;
}

.aug-chip {
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 600;
}

.aug-chip.gold {
  background: #f6e7c4;
  color: #8a6a20;
}

.aug-chip.prismatic {
  background: #e7e2f6;
  color: #59459b;
}

.aug-chip.silver {
  background: #eef2f5;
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
  gap: 2px;
}

.explain li {
  color: #54686f;
  font-size: 11.5px;
  line-height: 1.65;
}

.explain.why h4 {
  color: #2e7d6b;
}

.explain.how h4 {
  color: #8a6a20;
}

.explain.not h4 {
  color: #a4761c;
}

.explain.weak h4 {
  color: #a4544a;
}

.sat-pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  margin-top: 10px;
  color: #6a7d83;
  font-size: 12px;
}

.sat-pager button {
  border: 1px solid #d8dee8;
  border-radius: 999px;
  background: #fff;
  color: #4a5f66;
  cursor: pointer;
  font-size: 11.5px;
  font-weight: 600;
  padding: 4px 14px;
}

.sat-pager button:disabled {
  cursor: default;
  opacity: 0.45;
}

@media (max-width: 720px) {
  .detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }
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
