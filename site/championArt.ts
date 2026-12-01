// 英雄头像：一张 13 列的雪碧图，完全离线。
// 之所以不用外链 CDN：国内访问 ddragon 慢，腾讯的资源路径又变过（现在 404）。
import spriteUrl from "./assets/champions.webp"
import spriteMeta from "./assets/champion-index.json"

interface SpriteMeta {
  cell: number
  cols: number
  index: Record<string, number>
}

const meta = spriteMeta as SpriteMeta
const rows = Math.ceil(Object.keys(meta.index).length / meta.cols)

/** 返回可以直接绑到 style 上的头像背景。size 是显示边长（px）。 */
export function avatarStyle(id: number, size: number): Record<string, string> {
  const position = meta.index[String(id)]
  if (position === undefined || position < 0) {
    return { background: "linear-gradient(140deg,#dbe7e3,#c7d8d3)" }
  }
  const col = position % meta.cols
  const row = Math.floor(position / meta.cols)
  return {
    backgroundImage: `url("${spriteUrl}")`,
    backgroundSize: `${meta.cols * size}px ${rows * size}px`,
    backgroundPosition: `${-col * size}px ${-row * size}px`,
  }
}

export const avatarCell = meta.cell
