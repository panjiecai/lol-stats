"""把 173 位英雄头像拼成一张雪碧图，供公开页面离线使用。

为什么要自己拼：公开页面不能依赖任何外部 CDN —— 国内访问 ddragon 慢，
腾讯的资源路径又经常变。拼成一张 webp 后页面完全自包含。

产物：
  site/assets/champions.webp        13 列网格，每格 80px
  site/assets/champion-index.json   { 英雄数字 id: 格子序号 }

用法：py -3 build_sprite.py
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ASSETS = ROOT / "site" / "assets"
VERSION = "16.23.1"
CELL = 80
COLS = 13


def load_meta() -> dict[str, str]:
    raw = json.loads((HERE / "data" / "champion.json").read_text(encoding="utf-8"))["data"]
    return {entry["key"]: entry["id"] for entry in raw.values()}


def fetch(alias: str) -> Image.Image | None:
    url = f"https://ddragon.leagueoflegends.com/cdn/{VERSION}/img/champion/{alias}.png"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lol-stats-sprite/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return Image.open(io.BytesIO(resp.read())).convert("RGBA")
        except Exception as error:  # noqa: BLE001
            if attempt == 2:
                print(f"  跳过 {alias}: {error}", file=sys.stderr)
                return None
    return None


def main() -> None:
    meta = load_meta()
    dataset = json.loads((ROOT / "src" / "assets" / "satisfaction" / "satisfaction-data.json").read_text(encoding="utf-8"))
    ids = sorted({hero["id"] for hero in dataset["heroes"]})
    missing = [cid for cid in ids if str(cid) not in meta]
    if missing:
        print(f"警告：{len(missing)} 个 id 在 champion.json 里没有对应英文名：{missing[:5]}")

    targets = [(cid, meta[str(cid)]) for cid in ids if str(cid) in meta]
    print(f"下载 {len(targets)} 张头像（{VERSION}）…")

    with ThreadPoolExecutor(max_workers=12) as pool:
        images = list(pool.map(lambda item: (item[0], fetch(item[1])), targets))

    rows = (len(images) + COLS - 1) // COLS
    sheet = Image.new("RGBA", (COLS * CELL, rows * CELL), (0, 0, 0, 0))
    index: dict[str, int] = {}

    for position, (cid, image) in enumerate(images):
        if image is None:
            index[str(cid)] = -1
            continue
        thumb = image.resize((CELL, CELL), Image.LANCZOS)
        sheet.paste(thumb, ((position % COLS) * CELL, (position // COLS) * CELL))
        index[str(cid)] = position

    ASSETS.mkdir(parents=True, exist_ok=True)
    sheet.save(ASSETS / "champions.webp", "WEBP", quality=84, method=6)
    (ASSETS / "champion-index.json").write_text(
        json.dumps({"cell": CELL, "cols": COLS, "index": index}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    size = (ASSETS / "champions.webp").stat().st_size
    failed = sum(1 for value in index.values() if value < 0)
    print(f"完成：{COLS}x{rows} 网格 {size / 1024:.0f} KB，失败 {failed} 张")


if __name__ == "__main__":
    main()
