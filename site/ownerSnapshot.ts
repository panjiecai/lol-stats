import raw from "./assets/owner.json"
import type { RecentGame } from "../src/types"

export interface OwnerSnapshot {
  name: string
  /** 导出时间（ISO）。页面上显示成「截至 12:01」。 */
  capturedAt: string
  games: RecentGame[]
}

/**
 * 机主快照：`npm run export:owner` 从本机只读接口导出，打包进页面。
 * 作用是「别人打开链接、不装客户端也能看到机主的数据」，
 * 只有 satisfaction.ts 会用到的字段，队友名单之类不会出现在里面。
 */
export const ownerSnapshot = raw as unknown as OwnerSnapshot
