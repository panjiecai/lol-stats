// 从本机只读接口导出一份「机主快照」，打包进公开网页。
// 这样别人打开链接不用装客户端也能看到你的爽感数据；实时数据仍然靠 ?api= 隧道。
//
// 用法：先启动 lol-stats，再 `npm run export:owner`，然后 `npm run build:site`。
import { writeFile } from "node:fs/promises"
import { fileURLToPath } from "node:url"
import { dirname, join } from "node:path"

const API = process.env.LOL_STATS_API_BASE || "http://127.0.0.1:17890"
const LIMIT = 60
/** 只保留 satisfaction.ts 真正会读的字段，其余（队友名单、预组队记录）一律不导出。 */
const KEEP = [
  "championId",
  "win",
  "kills",
  "deaths",
  "assists",
  "damageToChampions",
  "teamDamageToChampions",
  "damageSelfMitigated",
  "teamDamageSelfMitigated",
  "totalDamageTaken",
  "teamTotalDamageTaken",
  "totalHeal",
  "teamTotalHeal",
  "goldEarned",
  "teamGoldEarned",
  "gameKills",
  "teamKills",
  "teamDeaths",
  "enemyChampionImmobilizations",
  "teamEnemyChampionImmobilizations",
  "gameDuration",
  "gameCreation",
  "gameId",
  "queueId",
  "augmentIds",
  "itemIds",
]

const here = dirname(fileURLToPath(import.meta.url))
const outFile = join(here, "..", "site", "assets", "owner.json")

async function getJson(path) {
  const response = await fetch(`${API}${path}`, { signal: AbortSignal.timeout(20000) })
  if (!response.ok) throw new Error(`${path} → HTTP ${response.status}`)
  return response.json()
}

const players = await getJson("/api/players?limit=1")
const self = players.players?.[0]
if (!self) throw new Error("本机缓存里没有玩家，先在应用里查一次战绩")

const recent = await getJson(`/api/recent?puuid=${encodeURIComponent(self.puuid)}&limit=${LIMIT}&queue=2400`)
const games = (recent.games || []).map((game) => {
  const picked = {}
  for (const key of KEEP) {
    if (game[key] !== undefined) picked[key] = game[key]
  }
  // augmentIds 里 0 是空位，去掉省几十字节，不影响匹配
  if (Array.isArray(picked.augmentIds)) picked.augmentIds = picked.augmentIds.filter((id) => id)
  if (Array.isArray(picked.itemIds)) picked.itemIds = picked.itemIds.filter((id) => id)
  return picked
})

const payload = {
  name: recent.name || self.name,
  capturedAt: new Date().toISOString(),
  games,
}
await writeFile(outFile, `${JSON.stringify(payload)}\n`, "utf8")

const size = Buffer.byteLength(JSON.stringify(payload))
console.log(`${payload.name}: ${games.length} 局 → site/assets/owner.json（${(size / 1024).toFixed(0)} KB）`)
