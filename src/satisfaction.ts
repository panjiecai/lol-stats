// 爽感值（satisfaction）—— 两层模型
//
// L1 廉价爽：击杀 / 输出 / 主宰。通用、易得，单局有封顶（base_cap = 72）。
// L2 独特爽：英雄 × 强化组合（“胡法”）。权重高，决定上限。
//
// 数据侧由 analysis/satisfaction/analyze.py 离线算好，打包进
// src/assets/satisfaction/satisfaction-data.json；前端只做单局打分与聚合，
// 不发起任何运行时网络请求。
import type { GameAssetEntry, RecentGame } from "./types"
import rawDataset from "./assets/satisfaction/satisfaction-data.json"

export type SatisfactionArch = "burst" | "siege" | "tank" | "utility" | "generic"

export interface SatisfactionAnchors {
  q: number[]
  /** 原始分位点（generic_raw 的分布） */
  raw: number[]
  /** 对应的百分制刻度 */
  score: number[]
}

export interface SatisfactionCombo {
  a: number
  b: number
  label: string
  arch: SatisfactionArch
  archCn: string
  power: number
  n: number
  liftWin: number
  liftDmg: number
  liftKills: number
  cooccur: number
  specificity: number
}

export interface HeroFunRow {
  id: number
  name: string
  role: string
  roleCn: string
  fun: number
  unique: number
  basic: number
  stability: number
  rank: number
  winRank: number
  roleRank: number
  roleSize: number
  winRate: number
  n: number
  median: number
  p90: number
  highRate: number
  lowRate: number
  comboCount: number
  universal?: number
  sigFamilies?: { id: string; name: string; power: number; lift: number; n: number; curated?: boolean }[]
  best: Omit<SatisfactionCombo, "a" | "b" | "specificity"> | null
}

export interface SatisfactionDataset {
  generatedAt: string
  since: string
  matches: number
  playerGames: number
  queueId: number
  minDuration: number
  samplePlayers: number
  spearmanWinFun: number
  anchors: SatisfactionAnchors
  /** [分位, 该分位对应的玩家平均分]，共 201 点 */
  populationCurve: [number, number][]
  combos: Record<string, SatisfactionCombo[]>
  heroes: HeroFunRow[]
  familyDefs?: FamilyDef[]
  familyFit?: Record<string, FamilyFit>
  knownSignatures?: Record<string, string[]>
  /** 装备 id → [AD, AP, HP, 急速倾向, 移速倾向, 暴击率] */
  itemStats?: Record<string, number[]>
  /** 强化 id → 中文名（逐局展示海克斯选择用） */
  augmentNames?: Record<string, string>
  /** 强化 id → 稀有度：silver / gold / prismatic */
  augmentRarity?: Record<string, string>
}

export interface FamilyDef {
  id: string
  name: string
  need: number
  desc: string
  augIds: number[]
  requireIds: number[]
  items?: number[]
}

export interface FamilyFit {
  id: string
  name: string
  desc: string
  members: string[]
  breadth: number
  medianLift: number
  universal: boolean
}

export interface FamilyHit {
  id: string
  name: string
  count: number
  strength: number
  desc: string
}

export type PerfType = "burst" | "tank" | "kite" | "stat"

export interface SatisfactionTiers {
  l1: number
  l2: number
  l3: number
  perfType: PerfType
  perfCn: string
  families: string[]
  l2Families: string[]
  l3Families: string[]
  label: string
}

export interface SatisfactionDimensions {
  kill: number
  damage: number
  build: number
  domination: number
  highlight: number
  combo: number
  perf?: number
  universal?: number
  signature?: number
}

export interface GameSatisfaction {
  gameId: number
  gameCreation: number
  championId: number
  win: boolean
  kills: number
  deaths: number
  assists: number
  duration: number
  damage: number
  gold: number
  dmgShare: number
  goldShare: number
  takenShare: number
  healShare: number
  controlShare: number
  /** 这局选到的海克斯 id（最多 6 个） */
  augmentIds: number[]
  itemIds: number[]
  generic: number
  score: number
  adjustedBase: number
  combo: SatisfactionCombo | null
  arch: SatisfactionArch
  killJoy: number
  damageJoy: number
  domination: number
  buildJoy: number
  highlightJoy: number
  perfType: PerfType
  tiers: SatisfactionTiers
}

export interface SatisfactionProfile {
  games: GameSatisfaction[]
  sampleGames: number
  avg: number
  median: number
  p90: number
  max: number
  min: number
  std: number
  trend: number
  highRate: number
  lowRate: number
  winRate: number
  percentile: number
  dims: SatisfactionDimensions
  comboGames: number
  comboRate: number
  signatureGames: number
  universalGames: number
  archCount: Record<string, number>
  persona: string
  constitution: string
  tags: string[]
  conclusion: string
  best: GameSatisfaction | null
  worst: GameSatisfaction | null
  bestCombo: SatisfactionCombo | null
  dataReady: boolean
}

export const satisfactionData = rawDataset as unknown as SatisfactionDataset

/** 无数据时的空画像：UI 用它做降级，不抛错。 */
export function emptyProfile(): SatisfactionProfile {
  return {
    games: [],
    sampleGames: 0,
    avg: 0,
    median: 0,
    p90: 0,
    max: 0,
    min: 0,
    std: 0,
    trend: 0,
    highRate: 0,
    lowRate: 0,
    winRate: 0,
    percentile: 0,
    dims: { kill: 0, damage: 0, build: 0, domination: 0, highlight: 0, combo: 0 },
    comboGames: 0,
    comboRate: 0,
    signatureGames: 0,
    universalGames: 0,
    archCount: {},
    persona: "",
    constitution: "",
    tags: [],
    conclusion: "",
    best: null,
    worst: null,
    bestCombo: null,
    dataReady: false,
  }
}

function clamp01(value: number) {
  return value < 0 ? 0 : value > 1 ? 1 : value
}

function round1(value: number) {
  return Math.round(value * 10) / 10
}

function quantile(sortedAsc: number[], q: number) {
  if (!sortedAsc.length) return 0
  const index = Math.min(
    sortedAsc.length - 1,
    Math.max(0, Math.round(q * (sortedAsc.length - 1))),
  )
  return sortedAsc[index]
}

function interpolate(x: number, xs: number[], ys: number[]) {
  if (!xs.length || !ys.length) return 0
  if (x <= xs[0]) return ys[0]
  if (x >= xs[xs.length - 1]) return ys[ys.length - 1]
  for (let index = 1; index < xs.length; index += 1) {
    if (x <= xs[index]) {
      const span = xs[index] - xs[index - 1]
      const t = span <= 0 ? 0 : (x - xs[index - 1]) / span
      return ys[index - 1] + (ys[index] - ys[index - 1]) * t
    }
  }
  return ys[ys.length - 1]
}

const PERF_CN: Record<PerfType, string> = {
  burst: "爆杀",
  tank: "臭肉",
  kite: "丢子",
  stat: "数值",
}

/** 装备面板：AD / AP / 生命 / 急速倾向 / 移速倾向 / 暴击。 */
function itemPanel(ids: number[], dataset: SatisfactionDataset) {
  const table = dataset.itemStats || {}
  let ad = 0
  let ap = 0
  let hp = 0
  let haste = 0
  let mobility = 0
  for (const id of ids) {
    const row = table[String(id)]
    if (!row) continue
    ad += row[0] || 0
    ap += row[1] || 0
    hp += row[2] || 0
    haste += row[3] || 0
    mobility += row[4] || 0
  }
  return { ad, ap, hp, haste, mobility }
}

function detectFamilies(
  augmentIds: number[],
  itemIds: number[],
  dataset: SatisfactionDataset,
): FamilyHit[] {
  const defs = dataset.familyDefs || []
  const aug = new Set(augmentIds.filter((id) => id > 0))
  const items = new Set(itemIds.filter((id) => id > 0))
  const hits: FamilyHit[] = []
  for (const def of defs) {
    let count = 0
    for (const id of def.augIds) if (aug.has(id)) count += 1
    for (const id of def.items || []) if (items.has(id)) count += 1
    if (count < def.need) continue
    if (def.requireIds.length && !def.requireIds.some((id) => aug.has(id))) continue
    hits.push({
      id: def.id,
      name: def.name,
      count,
      strength: Math.min(1, 0.45 + 0.18 * count),
      desc: def.desc,
    })
  }
  return hits
}

function familyScore(hit: FamilyHit, dataset: SatisfactionDataset) {
  const fit = dataset.familyFit?.[hit.id]
  const lift = Math.max(0, fit?.medianLift ?? 0)
  return 100 * (0.6 * hit.strength + 0.4 * clamp01((lift + 2) / 14))
}

/** 该英雄的专属家族：数据拟合 + 机制兜底。 */
function signatureFamilyIds(championId: number, dataset: SatisfactionDataset) {
  const ids = new Set(dataset.knownSignatures?.[String(championId)] || [])
  const hero = dataset.heroes.find((row) => row.id === championId)
  for (const family of hero?.sigFamilies || []) ids.add(family.id)
  return ids
}

/** 把 generic_raw 按全服分位锚点校准成百分制（50 ≈ 中位对局）。 */
export function calibrateGeneric(rawValue: number, anchors: SatisfactionAnchors) {
  return round1(interpolate(rawValue, anchors.raw, anchors.score))
}

/** 玩家平均分在样本玩家中的分位（0–100）。 */
export function satisfactionPercentile(average: number, curve: [number, number][]) {
  if (!curve.length) return 0
  if (average <= curve[0][1]) return 0
  const last = curve[curve.length - 1]
  if (average >= last[1]) return 100
  for (let index = 1; index < curve.length; index += 1) {
    const [prevQ, prevV] = curve[index - 1]
    const [currQ, currV] = curve[index]
    if (average <= currV) {
      const span = currV - prevV
      const t = span <= 0 ? 0 : (average - prevV) / span
      return round1((prevQ + (currQ - prevQ) * t) * 100)
    }
  }
  return 100
}

const RARITY_WEIGHT: Record<string, number> = {
  gold: 0.9,
  prismatic: 1.3,
  silver: 0.4,
  bronze: 0.4,
}

export interface ScoreGameOptions {
  dataset?: SatisfactionDataset
  /** 强化 id → 稀有度；缺省时按金色（0.9）估算，只影响 4% 权重的成型分。 */
  augmentRarity?: Map<number, string>
}

function augmentWeights(ids: number[], rarity?: Map<number, string>) {
  let gold = 0
  let prism = 0
  let silver = 0
  for (const id of ids) {
    const rarityKey = rarity?.get(id)
    if (rarity && !rarityKey) continue
    if (rarityKey === "gold") gold += 1
    else if (rarityKey === "prismatic") prism += 1
    else if (rarityKey === "silver" || rarityKey === "bronze") silver += 1
    else gold += 1
  }
  return { count: rarity ? ids.filter((id) => rarity.has(id)).length : ids.length, gold, prism, silver }
}

function executionScore(game: GameSatisfaction, arch: SatisfactionArch) {
  const win = game.win ? 100 : 0
  const lowDeath = 100 * clamp01((12 - game.deaths) / 8)
  const assist = 100 * clamp01(game.assists / 25)
  const taken = 100 * clamp01(game.takenShare / 0.3)
  const heal = 100 * clamp01(game.healShare / 0.25)
  const control = 100 * clamp01(game.controlShare / 0.3)
  if (arch === "burst") return 0.45 * game.damageJoy + 0.35 * game.killJoy + 0.2 * win
  if (arch === "siege") return 0.35 * win + 0.25 * lowDeath + 0.25 * assist + 0.15 * game.damageJoy
  if (arch === "tank") return 0.35 * taken + 0.25 * lowDeath + 0.2 * assist + 0.2 * win
  if (arch === "utility") {
    return 0.35 * Math.max(heal, control) + 0.25 * assist + 0.2 * win + 0.2 * lowDeath
  }
  return game.generic
}

/** 单局爽感。不满足模式/时长条件时返回 null，由调用方过滤。 */
export function scoreGame(
  game: RecentGame,
  options: ScoreGameOptions = {},
): GameSatisfaction | null {
  const dataset = options.dataset ?? satisfactionData
  if (game.queueId !== dataset.queueId) return null
  const duration = game.gameDuration || 0
  if (duration < dataset.minDuration) return null

  const kills = game.kills || 0
  const deaths = game.deaths || 0
  const assists = game.assists || 0
  const minutes = Math.max(duration / 60, 1)
  const damage = game.damageToChampions || 0
  const gold = game.goldEarned || 0
  const teamDamage = Math.max(game.teamDamageToChampions || 0, 1)
  const teamGold = Math.max(game.teamGoldEarned || 0, 1)
  const teamKills = game.teamKills || 0
  const enemyKills = game.teamDeaths || 0

  const dmgShare = damage / teamDamage
  const goldShare = gold / teamGold
  const taken =
    (game.totalDamageTaken || 0) + (game.damageSelfMitigated || 0)
  const teamTaken =
    (game.teamTotalDamageTaken || 0) + (game.teamDamageSelfMitigated || 0)
  const takenShare = taken / Math.max(teamTaken, 1)
  const healShare = (game.totalHeal || 0) / Math.max(game.teamTotalHeal || 0, 1)
  const controlShare =
    (game.enemyChampionImmobilizations || 0) /
    Math.max(game.teamEnemyChampionImmobilizations || 0, 1)

  const kpm = kills / minutes
  const killShare = kills / Math.max(teamKills, 1)
  const participation = (kills + assists) / Math.max(teamKills, 1)
  const killJoy =
    100 *
    (0.38 * clamp01(kpm / 1.2) +
      0.27 * clamp01(killShare / 0.36) +
      0.2 * clamp01(participation / 0.78) +
      0.15 * clamp01(kills / 22))

  const dpm = damage / minutes
  const damagePerGold = damage / Math.max(gold, 1)
  const damageJoy =
    100 *
    (0.5 * clamp01(dmgShare / 0.4) +
      0.3 * clamp01(dpm / 3600) +
      0.2 * clamp01(damagePerGold / 3.2))

  const margin = (teamKills - enemyKills) / Math.max(teamKills + enemyKills, 1)
  const winValue = game.win ? 1 : 0
  const domination =
    100 *
    (0.5 * winValue +
      0.3 * clamp01((margin + 0.15) / 0.6) +
      0.2 * winValue * clamp01((20 - minutes) / 8))

  const augmentIds = (game.augmentIds || []).filter((id) => id > 0)
  const itemIds = (game.itemIds || []).filter((id) => id > 0)
  const panel = itemPanel(itemIds, dataset)

  // —— L1 表现爽：四种「这局打得爽」的样子，和胡没胡无关 ——
  const takenPerMin = taken / minutes
  const mitigatedShare = (game.damageSelfMitigated || 0) / Math.max(taken, 1)
  const cdMove = panel.haste + panel.mobility
  const burst =
    100 *
    (0.3 * clamp01(kpm / 1.1) +
      0.25 * clamp01(killShare / 0.36) +
      0.25 * clamp01(dmgShare / 0.38) +
      0.2 * clamp01(dpm / 3400))
  const tankJoy =
    100 *
    (0.4 * clamp01(takenShare / 0.3) +
      0.25 * clamp01(takenPerMin / 3000) +
      0.2 * clamp01((15 - deaths) / 12) +
      0.15 * clamp01(mitigatedShare / 0.45))
  const kite =
    100 *
    (0.3 * clamp01(damageJoy / 85) +
      0.25 * clamp01((15 - deaths) / 12) +
      0.2 * clamp01(cdMove / 5) +
      0.25 * clamp01(Math.max(healShare, controlShare) / 0.28))
  const statJoy =
    100 *
    (0.5 * clamp01((panel.ad + 0.7 * panel.ap + 0.01 * panel.hp) / 300) +
      0.3 * clamp01(goldShare / 0.3) +
      0.2 * clamp01(itemIds.length / 7))
  const perfParts: Record<PerfType, number> = {
    burst,
    tank: tankJoy,
    kite,
    stat: statJoy,
  }
  const perfType = (Object.keys(perfParts) as PerfType[]).reduce(
    (best, key) => (perfParts[key] > perfParts[best] ? key : best),
    "burst" as PerfType,
  )
  const perfRaw =
    0.65 * perfParts[perfType] +
    0.35 * ((burst + tankJoy + kite + statJoy) / 4)
  const families = detectFamilies(augmentIds, itemIds, dataset)
  const weights = augmentWeights(augmentIds, options.augmentRarity)
  const itemCount = (game.itemIds || []).filter((id) => id > 0).length
  const buildJoy =
    (100 *
      (0.3 * clamp01((weights.count - 3) / 3) +
        0.25 * clamp01((weights.gold * 0.9 + weights.prism * 1.3 + weights.silver * 0.4) / 6) +
        0.18 * clamp01(itemCount / 7) +
        0.15 * clamp01(goldShare / 0.28))) /
    0.88

  let highlight = 0
  if (deaths === 0 && kills >= 8) highlight = 1
  if (kills >= 20) highlight = 1
  if (game.win && dmgShare >= 0.4) highlight = 1
  if (deaths <= 1 && kills >= 12) highlight = Math.max(highlight, 0.9)
  if (kills >= 15 && dmgShare >= 0.35) highlight = Math.max(highlight, 0.75)
  if (!game.win && kills >= 15 && dmgShare >= 0.35) highlight = Math.max(highlight, 0.6)

  const combo =
    (dataset.combos[String(game.championId)] || []).find(
      (entry) => entry.power >= 55 && augmentIds.includes(entry.a) && augmentIds.includes(entry.b),
    ) || null

  const l1 = calibrateGeneric(perfRaw, dataset.anchors)
  const partial: GameSatisfaction = {
    gameId: game.gameId,
    gameCreation: game.gameCreation,
    championId: game.championId,
    win: Boolean(game.win),
    kills,
    deaths,
    assists,
    duration,
    damage,
    gold,
    dmgShare,
    goldShare,
    takenShare,
    healShare,
    controlShare,
    augmentIds,
    itemIds,
    generic: l1,
    score: 0,
    adjustedBase: 0,
    combo,
    arch: combo?.arch ?? "generic",
    killJoy,
    damageJoy,
    domination,
    buildJoy,
    highlightJoy: 100 * highlight,
    perfType,
    tiers: {
      l1,
      l2: 0,
      l3: 0,
      perfType,
      perfCn: PERF_CN[perfType],
      families: families.map((hit) => hit.name),
      l2Families: [],
      l3Families: [],
      label: PERF_CN[perfType],
    },
  }

  const executed = executionScore(partial, partial.arch)
  const sigIds = signatureFamilyIds(game.championId, dataset)
  const l2Hits = families.filter(
    (hit) => dataset.familyFit?.[hit.id]?.universal && !sigIds.has(hit.id),
  )
  const l3Hits = families.filter(
    (hit) => !(dataset.familyFit?.[hit.id]?.universal && !sigIds.has(hit.id)),
  )
  const l2 = Math.max(0, ...l2Hits.map((hit) => familyScore(hit, dataset)))
  const l3 = Math.max(combo?.power ?? 0, ...l3Hits.map((hit) => familyScore(hit, dataset)))
  const baseScore = Math.min(70, 0.78 * l1 + 0.22 * executed)
  partial.adjustedBase = round1(baseScore)
  partial.tiers = {
    l1,
    l2: round1(l2),
    l3: round1(l3),
    perfType,
    perfCn: PERF_CN[perfType],
    families: families.map((hit) => hit.name),
    l2Families: l2Hits.map((hit) => hit.name),
    l3Families: l3Hits.map((hit) => hit.name),
    label: l3 > 0 ? "独特爽" : l2 > 0 ? "通用爽" : PERF_CN[perfType],
  }
  partial.score = round1(
    Math.min(100, baseScore + 0.14 * l2 + 0.3 * l3 + 0.02 * partial.highlightJoy),
  )
  return partial
}

/** 从装备/强化资产表构建「强化 id → 稀有度」映射。 */
export function buildAugmentRarityMap(augments: GameAssetEntry[]) {
  const map = new Map<number, string>()
  for (const augment of augments) {
    if (!augment?.id) continue
    const rarity = (augment.rarity || "").replace(/^k/, "").toLowerCase()
    if (RARITY_WEIGHT[rarity]) map.set(augment.id, rarity)
  }
  return map
}

function archCnOf(arch: SatisfactionArch) {
  const map: Record<SatisfactionArch, string> = {
    burst: "爆发秒人",
    siege: "居家办公",
    tank: "不死战神",
    utility: "团队发动机",
    generic: "通用强化",
  }
  return map[arch]
}

function buildConclusion(
  profile: Omit<SatisfactionProfile, "conclusion">,
  championNameOf: (championId: number) => string,
) {
  const best = profile.best
  const worst = profile.worst
  const parts = [
    `近 ${profile.sampleGames} 局平均 ${profile.avg.toFixed(1)} 分，超过全服 ${Math.round(profile.percentile)}% 的玩家`,
  ]
  if (best) {
    parts.push(`最爽 ${best.score.toFixed(1)} 分（${championNameOf(best.championId)}）`)
  }
  if (worst) {
    parts.push(`最憋屈 ${worst.score.toFixed(1)} 分（${championNameOf(worst.championId)}）`)
  }
  let text = `${parts.join("；")}。`
  text += `其中 ${profile.signatureGames} 局打出英雄专属爽法，${profile.universalGames} 局吃到通用爽。`
  if (profile.bestCombo) {
    text += `最强的是「${profile.bestCombo.label}」（${profile.bestCombo.archCn}）。`
  } else if (profile.signatureGames === 0) {
    text += `近 ${profile.sampleGames} 局还没凑出英雄专属爽法，爽感主要来自表现层。`
  }
  return text
}

export interface BuildProfileOptions extends ScoreGameOptions {
  limit?: number
  championNameOf?: (championId: number) => string
}

/** 聚合近 N 局（默认 50）为画像。输入顺序按时间倒序，与战绩列表一致。 */
export function buildSatisfactionProfile(
  games: RecentGame[],
  options: BuildProfileOptions = {},
): SatisfactionProfile {
  const scored: GameSatisfaction[] = []
  for (const game of games) {
    const result = scoreGame(game, options)
    if (result) scored.push(result)
  }
  scored.sort((left, right) => right.gameCreation - left.gameCreation)
  const limit = options.limit ?? 50
  const sample = scored.slice(0, limit)
  if (!sample.length) return emptyProfile()

  const dataset = options.dataset ?? satisfactionData
  const scores = sample.map((game) => game.score)
  const sorted = [...scores].sort((left, right) => left - right)
  const avg = scores.reduce((sum, value) => sum + value, 0) / scores.length
  const std = Math.sqrt(
    scores.reduce((sum, value) => sum + (value - avg) ** 2, 0) / scores.length,
  )
  const median = quantile(sorted, 0.5)
  const p90 = quantile(sorted, 0.9)
  const highRate = scores.filter((value) => value >= 75).length / scores.length
  const lowRate = scores.filter((value) => value < 40).length / scores.length
  const winRate = sample.filter((game) => game.win).length / sample.length

  const recent = sample.slice(0, 10)
  const previous = sample.slice(10, 20)
  const mean = (list: GameSatisfaction[]) =>
    list.length ? list.reduce((sum, game) => sum + game.score, 0) / list.length : 0
  const trend = previous.length >= 5 ? mean(recent) - mean(previous) : 0

  const dims: SatisfactionDimensions = {
    kill: sample.reduce((sum, game) => sum + game.killJoy, 0) / sample.length,
    damage: sample.reduce((sum, game) => sum + game.damageJoy, 0) / sample.length,
    build: sample.reduce((sum, game) => sum + game.buildJoy, 0) / sample.length,
    domination: sample.reduce((sum, game) => sum + game.domination, 0) / sample.length,
    highlight: sample.reduce((sum, game) => sum + game.highlightJoy, 0) / sample.length,
    combo: sample.reduce((sum, game) => sum + (game.combo?.power ?? 0), 0) / sample.length,
    perf: sample.reduce((sum, game) => sum + game.tiers.l1, 0) / sample.length,
    universal: sample.reduce((sum, game) => sum + game.tiers.l2, 0) / sample.length,
    signature: sample.reduce((sum, game) => sum + game.tiers.l3, 0) / sample.length,
  }

  const comboGames = sample.filter((game) => game.combo).length
  const comboRate = comboGames / sample.length
  const signatureGames = sample.filter((game) => game.tiers.l3 > 0).length
  const universalGames = sample.filter((game) => game.tiers.l2 > 0).length
  const signatureRate = signatureGames / sample.length
  const universalRate = universalGames / sample.length
  const archCount: Record<string, number> = {}
  for (const game of sample) {
    if (!game.combo) continue
    archCount[game.combo.arch] = (archCount[game.combo.arch] || 0) + 1
  }
  const percentile = satisfactionPercentile(avg, dataset.populationCurve)

  let persona = "炮台型"
  if (signatureRate >= 0.2) persona = "胡法玩家"
  else if (universalRate >= 0.5) persona = "通用爽玩家"
  else if (dims.kill >= dims.damage) persona = "收割型"

  let constitution = "难爽体质"
  if (percentile >= 90) constitution = "天选爽人"
  else if (percentile >= 70) constitution = "易爽体质"
  else if (percentile >= 30) constitution = "普通体质"

  const tags = [persona, constitution]
  if (signatureRate >= 0.15) tags.push("独特爽常客")
  if (universalRate >= 0.4) tags.push("通用爽常客")
  if (comboRate >= 0.2) tags.push("胡法大成")
  if (highRate >= 0.3) tags.push("常爽")
  if (lowRate >= 0.3) tags.push("常坐牢")
  if (std >= 18) tags.push("大起大落")
  else if (std <= 9) tags.push("稳定发挥")
  if (trend >= 6) tags.push("最近回暖")
  else if (trend <= -6) tags.push("最近降温")
  if ((archCount.burst || 0) >= 2) tags.push("双爆信徒")
  if ((archCount.siege || 0) >= 2) tags.push("居家办公")
  if (dims.kill >= 72) tags.push("杀神")
  if (dims.damage >= 72) tags.push("炮台")
  if (winRate >= 0.6 && avg < 55) tags.push("躺赢型")
  if (winRate <= 0.4 && avg >= 58) tags.push("悲壮型")

  const best = sample.reduce((left, right) => (right.score > left.score ? right : left))
  const worst = sample.reduce((left, right) => (right.score < left.score ? right : left))
  const bestCombo = sample
    .map((game) => game.combo)
    .filter((combo): combo is SatisfactionCombo => Boolean(combo))
    .reduce<SatisfactionCombo | null>(
      (best, current) => (!best || current.power > best.power ? current : best),
      null,
    )

  const championNameOf =
    options.championNameOf ??
    ((championId: number) =>
      dataset.heroes.find((hero) => hero.id === championId)?.name ?? String(championId))

  const profile: SatisfactionProfile = {
    games: sample,
    sampleGames: sample.length,
    avg: round1(avg),
    median: round1(median),
    p90: round1(p90),
    max: round1(sorted[sorted.length - 1]),
    min: round1(sorted[0]),
    std: round1(std),
    trend: round1(trend),
    highRate,
    lowRate,
    winRate,
    percentile,
    dims,
    comboGames,
    comboRate,
    signatureGames,
    universalGames,
    archCount,
    persona,
    constitution,
    tags,
    conclusion: "",
    best,
    worst,
    bestCombo,
    dataReady: true,
  }
  profile.conclusion = buildConclusion(profile, championNameOf)
  return profile
}

/** 该英雄的胡法列表（已按强度排序）；无数据返回空数组。 */
export function heroCombos(championId: number, dataset = satisfactionData) {
  return dataset.combos[String(championId)] || []
}

export function archLabel(arch: SatisfactionArch | string) {
  if (arch === "burst" || arch === "siege" || arch === "tank" || arch === "utility" || arch === "generic") {
    return archCnOf(arch)
  }
  return String(arch)
}

/** 榜单：默认按爽度，可切换独特爽法或同定位。 */
export type FunRankMode = "fun" | "unique" | "role"

export function rankHeroes(
  dataset: SatisfactionDataset,
  mode: FunRankMode,
  role?: string,
): HeroFunRow[] {
  const rows = dataset.heroes.filter((hero) => !role || hero.role === role)
  const sorted = [...rows]
  if (mode === "unique") sorted.sort((left, right) => right.unique - left.unique)
  else if (mode === "role") sorted.sort((left, right) => right.fun - left.fun)
  else sorted.sort((left, right) => right.fun - left.fun)
  return sorted
}

/** 强化中文名：优先用数据包里的表，网页端没有游戏资产也能显示。 */
export function augmentLabel(id: number, dataset: SatisfactionDataset = satisfactionData) {
  return dataset.augmentNames?.[String(id)] || `强化 #${id}`
}

/** 强化稀有度：silver / gold / prismatic，用于染色。 */
export function augmentRarityOf(id: number, dataset: SatisfactionDataset = satisfactionData) {
  return dataset.augmentRarity?.[String(id)] || "gold"
}

/** 单局「为什么爽 / 怎么胡的 / 为什么不爽 / 烂在哪」的逐条解释。 */
export interface GameExplain {
  /** 为什么爽：这一局的正向来源 */
  why: string[]
  /** 怎么胡的：组合是怎么成立的 */
  how: string[]
  /** 为什么不爽：全局层面的缺爽原因 */
  whyNot: string[]
  /** 烂在哪：个人数据上的短板 */
  weak: string[]
}

const PERF_HINT: Record<PerfType, string> = {
  burst: "爆杀局：人头多、伤害占比高",
  tank: "臭肉局：扛得多、死得少",
  kite: "丢子局：站得远、CD 与移速堆得高",
  stat: "数值局：面板和经济碾压",
}

function pctText(value: number) {
  return `${Math.round(value * 100)}%`
}

export function explainGame(
  game: GameSatisfaction,
  dataset: SatisfactionDataset = satisfactionData,
): GameExplain {
  const minutes = Math.max(game.duration / 60, 1)
  const killsPerMin = game.kills / minutes
  const damagePerMin = game.damage / minutes
  const why: string[] = []
  const how: string[] = []
  const whyNot: string[] = []
  const weak: string[] = []

  // —— 为什么爽：胡法 → 通用 → 表现 → 高光 ——
  if (game.combo) {
    why.push(
      `凑出「${game.combo.label}」，${game.combo.archCn}型胡法，组合强度 ${game.combo.power.toFixed(0)}`,
    )
  } else if (game.tiers.l3 > 0 && game.tiers.l3Families.length) {
    why.push(`英雄专属放大：「${game.tiers.l3Families[0]}」在这个英雄身上比别的英雄更值钱`)
  }
  if (game.tiers.l2 > 0 && game.tiers.l2Families.length) {
    why.push(`吃到通用爽：${game.tiers.l2Families.join("、")}`)
  }
  if (game.perfType === "burst") {
    if (killsPerMin >= 0.7) why.push(`分均 ${killsPerMin.toFixed(2)} 杀，${game.kills} 个人头，节奏滚起来了`)
    if (game.dmgShare >= 0.3) why.push(`伤害占全队 ${pctText(game.dmgShare)}，是主要输出点`)
  } else if (game.perfType === "tank") {
    if (game.takenShare >= 0.26) why.push(`承伤占全队 ${pctText(game.takenShare)}，一直顶在最前面`)
    if (game.deaths <= 4) why.push(`只死 ${game.deaths} 次，对面打不动`)
  } else if (game.perfType === "kite") {
    const utility = Math.max(game.healShare, game.controlShare)
    if (utility >= 0.28) why.push(`治疗 / 控制占全队 ${pctText(utility)}，持续恶心人`)
    if (game.deaths <= 4) why.push(`只死 ${game.deaths} 次，站得远还打得到`)
  } else {
    if (game.goldShare >= 0.26) why.push(`经济占全队 ${pctText(game.goldShare)}，装备碾压`)
    if (damagePerMin >= 2800) why.push(`分均伤害 ${Math.round(damagePerMin)}，纯数值压制`)
  }
  if (game.highlightJoy >= 75) {
    if (game.deaths === 0) why.push(`整局零死，${game.kills} 杀`)
    else if (game.kills >= 20) why.push(`${game.kills} 杀的屠杀局`)
    else why.push(`高光局：${pctText(game.dmgShare)} 伤害占比还赢了`)
  }
  if (!why.length) why.push(`主要是${PERF_HINT[game.perfType]}，没有额外加成`)

  // —— 怎么胡的 ——
  if (game.combo) {
    how.push(`两个核心：${augmentLabel(game.combo.a, dataset)} + ${augmentLabel(game.combo.b, dataset)}`)
    how.push(
      `历史 ${game.combo.n} 局这套打法：胜率比该英雄平时 +${(game.combo.liftWin * 100).toFixed(1)}pp、分均伤害 +${(game.combo.liftDmg * 100).toFixed(1)}pp`,
    )
    if (game.tiers.l3Families.length) {
      how.push(`同时还叠了：${game.tiers.l3Families.join("、")}`)
    } else if (game.tiers.l2Families.length) {
      how.push(`另外叠了通用爽：${game.tiers.l2Families.join("、")}`)
    }
  } else if (game.tiers.l3 > 0 && game.tiers.l3Families.length) {
    how.push(`没有固定两张卡的组合，但「${game.tiers.l3Families[0]}」在这英雄身上被放大，属于机制型胡法`)
    how.push(`这类胡法不靠特定配对，拿到关键海克斯就算成，稳定性比纯配对高`)
  } else if (game.tiers.l2 > 0 && game.tiers.l2Families.length) {
    how.push(`通用组合：${game.tiers.l2Families.join("、")}，任何英雄拿到都强，但没有英雄专属加成`)
  } else {
    const picks = game.augmentIds.length
    how.push(`这局没胡：${picks} 个海克斯没连成组合，上限被压到 ${game.adjustedBase.toFixed(1)} 分`)
  }

  // —— 为什么不爽 ——
  if (!game.win) whyNot.push("这局输了，主宰分直接归零")
  if (!game.combo && game.tiers.l3 === 0) {
    whyNot.push("整局没有英雄专属爽法，只能吃表现分")
  }
  if (game.tiers.l2 === 0 && game.tiers.l3 === 0) whyNot.push("连通用爽都没吃到，全场没有爆发点")
  if (minutes < 12) whyNot.push(`只打了 ${Math.round(minutes)} 分钟，装备和强化都没成型就结束了`)
  if (game.highlightJoy === 0) whyNot.push("没有高光：没有零死多杀、20 杀或 40% 伤占")
  if (!whyNot.length) whyNot.push("整体没有明显缺爽的地方，属于顺风爽局")

  // —— 烂在哪 ——
  if (game.deaths >= 10) {
    weak.push(`死了 ${game.deaths} 次，等于每 10 分钟送 ${((game.deaths / minutes) * 10).toFixed(1)} 个`)
  }
  if (game.dmgShare < 0.2) weak.push(`伤害占比只有 ${pctText(game.dmgShare)}，低于队伍平均线 20%`)
  if (game.goldShare < 0.22) weak.push(`经济占比 ${pctText(game.goldShare)}，装备起得慢`)
  if (game.perfType === "burst" && killsPerMin < 0.35) {
    weak.push(`分均击杀 ${killsPerMin.toFixed(2)}，人头少，没滚起来`)
  }
  if (game.perfType !== "burst" && game.assists < 10) {
    weak.push(`只有 ${game.assists} 个助攻，参团偏低`)
  }
  if (game.score < 45) weak.push(`综合 ${game.score.toFixed(1)} 分，属于坐牢局`)
  if (!weak.length) {
    weak.push("数据上没有明显短板 —— 打得不算差，纯粹是没胡，爽点被上限卡住了")
  }

  return { why: why.slice(0, 5), how: how.slice(0, 3), whyNot: whyNot.slice(0, 4), weak: weak.slice(0, 4) }
}
