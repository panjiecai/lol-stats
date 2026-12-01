# -*- coding: utf-8 -*-
"""把 summary.json 渲染成一份自包含的 HTML 报告。"""
from __future__ import annotations

import html
import json
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

ROLE_CN = {"Marksman": "射手", "Assassin": "刺客", "Mage": "法师",
           "Tank": "坦克", "Support": "辅助", "Fighter": "战士"}
ARCH_COLOR = {"burst": "#dc2626", "siege": "#2563eb", "tank": "#0f766e",
              "utility": "#7c3aed", "generic": "#94a3b8"}
NOTES = {
    "卢锡安": "圣枪洗礼可暴击，R 扫射吃暴击收益",
    "艾希": "大招全球流，高急速下可远程办公",
    "提莫": "蘑菇阵 + 高急速，守家消耗",
    "阿克尚": "E 钩索接平A，连拨击锤放大爆发",
    "德莱文": "旋转飞斧 + 暴击装，双爆乘算",
    "库奇": "技能与暴击混伤，双爆装收益极高",
}


def esc(s):
    return html.escape(str(s))


def pct(x, d=1):
    return f"{x*100:.{d}f}%"


def main():
    s = json.load(open(os.path.join(OUT, "summary.json"), encoding="utf-8"))
    heroes = s["heroes"]
    by_name = {h["name"]: h for h in heroes}
    p = s.get("personal")
    top = heroes[:20]
    bottom = heroes[-5:]
    roles = defaultdict(list)
    for h in heroes:
        roles[h["role"]].append(h)

    css = """
    :root{
      --bg:#f4f5f7;--card:#ffffff;--ink:#12161f;--muted:#68707d;--line:#e4e7ec;
      --gold:#b07d1a;--gold-soft:#fbf3e2;--red:#d94a3d;--blue:#2563eb;
      --green:#0f766e;--purple:#7c3aed;--slate:#94a3b8;
    }
    *{box-sizing:border-box}
    body{margin:0;background:var(--bg);color:var(--ink);
      font-family:"PingFang SC","Microsoft YaHei","Hiragino Sans GB","Source Han Sans SC",system-ui,sans-serif;
      -webkit-font-smoothing:antialiased;line-height:1.6}
    .wrap{max-width:1180px;margin:0 auto;padding:40px 24px 72px}
    .eyebrow{font-size:12px;letter-spacing:.14em;color:var(--gold);font-weight:700;text-transform:uppercase}
    h1{font-size:40px;line-height:1.15;margin:10px 0 12px;letter-spacing:-.02em}
    h2{font-size:24px;margin:0 0 6px;letter-spacing:-.01em}
    h3{font-size:16px;margin:0 0 6px}
    .lead{font-size:16px;color:#3f4652;max-width:880px;margin:0 0 22px}
    .muted{color:var(--muted)}
    .small{font-size:12px}
    .card{background:var(--card);border:1px solid var(--line);border-radius:18px;
      box-shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px rgba(16,24,40,.04)}
    .pad{padding:24px}
    .statgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:8px 0 28px}
    .stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
    .stat .n{font-size:28px;font-weight:800;letter-spacing:-.02em}
    .stat .l{font-size:12px;color:var(--muted);margin-top:2px}
    .section{margin:42px 0 0}
    .sec-head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:14px}
    .tag{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;
      background:#f3f4f6;color:#4b5563;font-size:12px;font-weight:600;border:1px solid #e5e7eb}
    .tag.gold{background:var(--gold-soft);color:var(--gold);border-color:#f1dfb8}
    .tag.burst{background:#fdf0ee;color:#b93b30;border-color:#f6d4cf}
    .tag.siege{background:#eef4ff;color:#1d4ed8;border-color:#d7e3ff}
    .tag.tank{background:#ecfdf5;color:#0f766e;border-color:#c9f0e1}
    .tag.utility{background:#f5f0ff;color:#6d28d9;border-color:#e4d8ff}
    .tag.generic{background:#f3f4f6;color:#64748b;border-color:#e5e7eb}
    .two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
    .tier{padding:22px;border-radius:16px;border:1px solid var(--line);background:#fff}
    .tier .k{font-size:12px;font-weight:800;letter-spacing:.08em;color:var(--muted)}
    .tier .v{font-size:22px;font-weight:800;margin:4px 0 8px}
    .tier.low{background:#fafafa}
    .tier.high{background:linear-gradient(180deg,#fffdf7,#fff);border-color:#efdfbd}
    .formula{margin-top:14px;padding:16px 18px;border-radius:14px;background:#0f172a;color:#e5e7eb;
      font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12.5px;line-height:1.9;overflow:auto}
    .formula b{color:#fbbf24;font-weight:700}
    .person{display:grid;grid-template-columns:290px 1fr;gap:16px}
    .scorebox{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:26px 20px;text-align:center}
    .scorebox .big{font-size:64px;font-weight:900;letter-spacing:-.04em;line-height:1}
    .scorebox .unit{font-size:14px;color:var(--muted);margin-top:4px}
    .scorebox .pct{margin-top:12px;font-size:13px;color:#374151}
    .tags{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin-top:14px}
    .concl{margin-top:12px;font-size:13px;color:#4b5563;text-align:left;background:#fafafa;border-radius:10px;padding:12px}
    .dims{display:flex;flex-direction:column;gap:10px}
    .dim{display:grid;grid-template-columns:64px 1fr 44px;gap:10px;align-items:center;font-size:13px}
    .track{height:9px;border-radius:99px;background:#eef0f3;overflow:hidden}
    .fill{height:100%;border-radius:99px}
    .recent{display:flex;align-items:flex-end;gap:8px;height:150px;padding:8px 2px 0;overflow:auto}
    .bar{flex:0 0 26px;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;position:relative}
    .bar .b{width:100%;border-radius:5px 5px 2px 2px;background:#c7ccd4}
    .bar .v{position:absolute;bottom:-18px;font-size:9px;color:#8b93a1;white-space:nowrap}
    .bar.combo .b{outline:2px solid #b07d1a;outline-offset:1px}
    .legend{display:flex;gap:16px;font-size:12px;color:var(--muted);margin-top:24px}
    .dot{width:8px;height:8px;border-radius:99px;display:inline-block;margin-right:5px}
    table{width:100%;border-collapse:collapse;font-size:13px}
    th{font-size:11px;color:#7a8290;text-align:left;font-weight:700;letter-spacing:.04em;
      padding:10px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
    td{padding:9px 8px;border-bottom:1px solid #f0f1f4;vertical-align:middle}
    tr:last-child td{border-bottom:none}
    .hero{display:flex;flex-direction:column;line-height:1.25}
    .hero b{font-size:13px}
    .hero span{font-size:10.5px;color:#98a0ad}
    .minibar{height:6px;border-radius:99px;background:#eef0f3;overflow:hidden;min-width:70px}
    .minibar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#d8b25a,#b07d1a)}
    .num{font-variant-numeric:tabular-nums;font-weight:700}
    .cases{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}
    .case{padding:16px;border-radius:14px;border:1px solid var(--line);background:#fff;display:flex;flex-direction:column;gap:8px}
    .case .name{font-size:15px;font-weight:800}
    .case .combo{font-size:12px;color:#4b5563;min-height:34px}
    .case .why{font-size:11.5px;color:#8a5a12;background:#fdf8ec;border-radius:8px;padding:8px}
    .case .kv{display:flex;justify-content:space-between;font-size:11.5px;color:#6b7280}
    .case .kv b{color:#111827;font-variant-numeric:tabular-nums}
    .rolecols{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}
    .rolecol{border:1px solid var(--line);border-radius:12px;padding:12px;background:#fff}
    .rolecol .rt{font-size:11px;color:#7a8290;font-weight:700;margin-bottom:8px}
    .rolecol .r{display:flex;justify-content:space-between;font-size:12px;padding:3px 0;border-bottom:1px dashed #f1f2f5}
    .rolecol .r:last-child{border-bottom:none}
    .note{font-size:12px;color:#6b7280;background:#fafbfc;border:1px dashed #dfe3e8;border-radius:12px;padding:14px 16px}
    code{background:#f1f3f6;border:1px solid #e5e7eb;border-radius:5px;padding:1px 5px;font-size:11.5px;color:#374151}
    .footer{margin-top:36px;font-size:12px;color:#98a0ad;text-align:center}
    @media (max-width:980px){
      .statgrid{grid-template-columns:repeat(2,1fr)}
      .person{grid-template-columns:1fr}
      .cases{grid-template-columns:repeat(2,1fr)}
      .rolecols{grid-template-columns:repeat(3,1fr)}
      h1{font-size:30px}
    }
    """

    # ---------- 头图数据 ----------
    def stat(n, l):
        return f'<div class="stat"><div class="n">{n}</div><div class="l">{l}</div></div>'

    stats_html = "".join([
        stat(f'{s["matches"]:,}', "海克斯大乱斗对局"),
        stat(f'{s["playerGames"]:,}', "玩家×对局样本"),
        stat(f'{s["champions"]}', "纳入排行的英雄"),
        stat(f'{s["spearmanWinFun"]:.3f}', "胜率与爽度秩相关"),
    ])

    # 胜率/爽度对比数字
    z = by_name.get("卢锡安")
    ivern = by_name.get("艾翁")
    ashe = by_name.get("艾希")

    # ---------- 个人 ----------
    personal_html = ""
    if p:
        dims = [
            ("击杀爽", p["dims"]["kill"], "#d94a3d"),
            ("输出爽", p["dims"]["damage"], "#ea580c"),
            ("成型爽", p["dims"]["build"], "#b07d1a"),
            ("主宰爽", p["dims"]["domination"], "#2563eb"),
            ("高光爽", p["dims"]["highlight"], "#7c3aed"),
            ("胡法强度", p["dims"]["combo"], "#0f766e"),
        ]
        dim_html = "".join(
            f'<div class="dim"><span>{k}</span><div class="track"><div class="fill" '
            f'style="width:{max(1.5, v):.1f}%;background:{c}"></div></div><b class="num">{v:.0f}</b></div>'
            for k, v, c in dims
        )
        games = p["games"][:20]
        games = list(reversed(games))
        bars = []
        for g in games:
            h = max(3, g["score"])
            combo = " combo" if g.get("combo") else ""
            tip = f'{g["championName"]} · {"胜" if g["win"] else "负"} · {g["score"]}分'
            bars.append(
                f'<div class="bar{combo}" title="{esc(tip)}"><div class="b" style="height:{h}%"></div></div>'
            )
        bars_html = "".join(bars)
        tags_html = "".join(f'<span class="tag gold">{esc(t)}</span>' for t in p["tags"])
        recent = p["games"][:10]
        recent_html = "".join(
            f'<tr><td><b>{esc(g["championName"])}</b></td><td class="muted">{esc(g["championTitle"])}</td>'
            f'<td>{"胜" if g["win"] else "负"}</td>'
            f'<td class="num">{g["kills"]}/{g["deaths"]}/{g["assists"]}</td>'
            f'<td class="num">{pct(g["dmgShare"])}</td>'
            f'<td class="small">{esc(g["combo"]["label"] + " · " + g["combo"]["archCn"]) if g.get("combo") else "—"}</td>'
            f'<td class="num" style="color:{"#b07d1a" if g["score"] >= 75 else "#374151"}">{g["score"]}</td></tr>'
            for g in recent
        )
        combo_games = [g for g in p["games"] if g.get("combo")]
        combo_line = "、".join(
            f'{g["championName"]} · {g["combo"]["label"]}（{g["combo"]["archCn"]}） · {g["score"]} 分'
            for g in combo_games[:3]
        ) if combo_games else "近 50 局没有凑出可识别的英雄专属胡法"
        personal_html = f"""
        <section class="section">
          <div class="sec-head">
            <div><div class="eyebrow">01 · 个人近期战绩</div><h2>爽感值不是评分，是“这局值不值”</h2></div>
            <span class="tag">{esc(s["owner"]["name"])} · 近 {len(p["games"])} 局</span>
          </div>
          <div class="person">
            <div class="card scorebox">
              <div class="big">{p["avg"]:.1f}</div>
              <div class="unit">平均爽感 / 100</div>
              <div class="pct">超过全服 <b>{p["percentile"]:.0f}%</b> 的玩家</div>
              <div class="tags">{tags_html}</div>
              <div class="concl">{esc(p["conclusion"])}</div>
            </div>
            <div class="card pad">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
                <div><h3>爽感构成</h3><div class="small muted">廉价爽决定下限，专属胡法决定上限</div></div>
                <div class="small muted">50 局中 {p["comboGames"]} 局凑出胡法</div>
              </div>
              <div class="dims" style="margin-top:16px">{dim_html}</div>
              <div class="legend">
                <span><i class="dot" style="background:#b07d1a"></i>金框 = 凑出英雄专属胡法</span>
                <span><i class="dot" style="background:#c7ccd4"></i>灰柱 = 普通对局</span>
              </div>
            </div>
          </div>
          <div class="card pad" style="margin-top:14px">
            <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:10px">
              <div><h3>近 20 局走势</h3><div class="small muted">按时间从左到右；最高 {p["max"]:.1f}，最低 {p["min"]:.1f}</div></div>
              <div class="small muted">近 10 局趋势 {p["trend"]:+.1f}</div>
            </div>
            <div class="recent">{bars_html}</div>
            <div class="small muted" style="display:flex;justify-content:space-between;margin-top:6px">
              <span>← 更早</span><span>最近 →</span>
            </div>
            <div style="height:12px"></div>
            <div style="overflow:auto">
              <table>
                <thead><tr><th>英雄</th><th>称号</th><th>胜负</th><th>K/D/A</th><th>伤害占比</th><th>本局胡法</th><th>爽感</th></tr></thead>
                <tbody>{recent_html}</tbody>
              </table>
            </div>
            <div class="note" style="margin-top:12px">
              本周期唯一一局胡法：{combo_line}
            </div>
          </div>
        </section>
        """

    # ---------- 英雄榜 ----------
    def hero_cell(h):
        return f'<div class="hero"><b>{esc(h["name"])}</b><span>{esc(h["title"])}</span></div>'

    def arch_tag(h):
        b = h.get("bestCombo")
        if not b:
            return '<span class="tag generic">无</span>'
        return f'<span class="tag {b["arch"]}">{esc(b["archCn"])}</span>'

    rows = []
    for h in top:
        b = h.get("bestCombo")
        combo = b["label"] if b else "—"
        rows.append(
            f'<tr><td class="num" style="color:#b07d1a">{h["rank"]}</td>'
            f'<td>{hero_cell(h)}</td>'
            f'<td><div style="display:flex;align-items:center;gap:8px"><b class="num">{h["fun"]:.1f}</b>'
            f'<div class="minibar" style="flex:1"><i style="width:{h["fun"]}%"></i></div></div></td>'
            f'<td class="num">{h["unique"]:.1f}</td>'
            f'<td class="small">{esc(combo)}</td>'
            f'<td>{arch_tag(h)}</td>'
            f'<td class="num">{h["basic"]:.0f}</td>'
            f'<td class="num">{h["p90"]:.0f}</td></tr>'
        )
    top_rows = "".join(rows)

    bottom_rows = "".join(
        f'<tr><td class="num" style="color:#9aa2ae">{h["rank"]}</td><td>{hero_cell(h)}</td>'
        f'<td class="num">{h["fun"]:.1f}</td><td class="num">{h["basic"]:.0f}</td>'
        f'<td class="num">{pct(h["lowRate"])}</td><td class="num">{pct(h["winRate"])}</td></tr>'
        for h in bottom
    )

    # 散点图
    W, H = 1080, 430
    pad_l, pad_r, pad_t, pad_b = 58, 20, 22, 42
    xmin, xmax = 42.0, 60.0
    ymin, ymax = 0.0, 100.0

    def px(v):
        return pad_l + (v - xmin) / (xmax - xmin) * (W - pad_l - pad_r)

    def py(v):
        return H - pad_b - (v - ymin) / (ymax - ymin) * (H - pad_t - pad_b)

    dots = []
    for h in heroes:
        b = h.get("bestCombo")
        color = ARCH_COLOR.get(b["arch"], "#cbd5e1") if b else "#cbd5e1"
        dots.append(
            f'<circle cx="{px(h["winRate"]*100):.1f}" cy="{py(h["fun"]):.1f}" r="3.6" '
            f'fill="{color}" fill-opacity=".72" stroke="#fff" stroke-width=".7"><title>'
            f'{esc(h["name"])} · 胜率 {h["winRate"]*100:.1f}% · 爽度 {h["fun"]:.1f} · '
            f'{(b["label"] + " " + b["archCn"]) if b else "无胡法"}</title></circle>'
        )
    label_offsets = {
        "卢锡安": (-46, -16), "艾希": (8, -12), "提莫": (-42, -6), "阿克尚": (8, -8),
    }
    labels = []
    for h in heroes:
        if h["name"] not in label_offsets:
            continue
        dx, dy = label_offsets[h["name"]]
        labels.append(
            f'<text x="{px(h["winRate"]*100)+dx:.1f}" y="{py(h["fun"])+dy:.1f}" font-size="11.5" '
            f'font-weight="700" fill="#1f2937" paint-order="stroke" stroke="#fff" stroke-width="3.2" '
            f'stroke-linejoin="round">{esc(h["name"])}</text>'
        )
    grid = []
    for y in [0, 20, 40, 60, 80, 100]:
        grid.append(f'<line x1="{pad_l}" x2="{W-pad_r}" y1="{py(y):.1f}" y2="{py(y):.1f}" stroke="#eef0f3" stroke-width="1"/>')
        grid.append(f'<text x="{pad_l-10}" y="{py(y)+4:.1f}" font-size="10.5" fill="#98a0ad" text-anchor="end">{y}</text>')
    for x in [42, 46, 50, 54, 58, 60]:
        grid.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{pad_t}" y2="{H-pad_b}" stroke="#f4f5f7" stroke-width="1"/>')
        grid.append(f'<text x="{px(x):.1f}" y="{H-pad_b+22}" font-size="10.5" fill="#98a0ad" text-anchor="middle">{x}%</text>')
    grid.append(f'<line x1="{pad_l}" x2="{W-pad_r}" y1="{py(50):.1f}" y2="{py(50):.1f}" stroke="#d9dde4" stroke-dasharray="4 4"/>')
    grid.append(f'<line x1="{px(50):.1f}" x2="{px(50):.1f}" y1="{pad_t}" y2="{H-pad_b}" stroke="#d9dde4" stroke-dasharray="4 4"/>')
    grid.append(f'<text x="{px(59.6):.1f}" y="{py(8):.1f}" font-size="11" fill="#9aa2ae" text-anchor="end">胜率高、爽度低 → 赢但坐牢</text>')
    grid.append(f'<text x="{px(42.4):.1f}" y="{py(96):.1f}" font-size="11" fill="#9aa2ae">胜率低、爽度高 → 输也值</text>')
    scatter = f"""
    <svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="胜率与爽度散点图">
      {''.join(grid)}
      {''.join(dots)}
      {''.join(labels)}
      <text x="{px(51):.1f}" y="{H-8}" font-size="11" fill="#6b7280" text-anchor="middle">英雄胜率</text>
      <text x="14" y="{py(50):.1f}" font-size="11" fill="#6b7280" transform="rotate(-90 14 {py(50):.1f})" text-anchor="middle">爽度</text>
    </svg>
    """

    # 案例卡
    case_defs = [
        ("卢锡安", "珠光护手 + 易损"),
        ("德莱文", "旋转至胜 + 珠光手镯"),
        ("艾希", "纯粹主义者 - 术师 + 大法师"),
        ("提莫", "虚幻武器 + 循环往复"),
        ("阿克尚", "连拨击锤 + 暴击飞弹"),
    ]
    case_html = []
    for name, label in case_defs:
        h = by_name.get(name)
        if not h:
            continue
        combo = next((c for c in h["combos"] if c["label"] == label), h.get("bestCombo"))
        if not combo:
            continue
        win = h["winRate"] + combo["liftWin"]
        dmg = h["avgDmgShare"] + combo["liftDmg"]
        kills = h["avgKills"] + combo["liftKills"]
        case_html.append(f"""
        <div class="case">
          <div class="name">{esc(name)} <span class="small muted">#{h["rank"]}</span></div>
          <div class="combo">{esc(combo["label"])}</div>
          <div><span class="tag {combo["arch"]}">{esc(combo["archCn"])}</span></div>
          <div class="kv"><span>样本</span><b>{combo["n"]} 局</b></div>
          <div class="kv"><span>胜率</span><b>{win*100:.1f}% <span style="color:#0f766e">({combo["liftWin"]*100:+.1f}pp)</span></b></div>
          <div class="kv"><span>伤害占比</span><b>{dmg*100:.1f}%</b></div>
          <div class="kv"><span>场均击杀</span><b>{kills:.1f}</b></div>
          <div class="why">{esc(NOTES.get(name, ""))}</div>
        </div>
        """)
    cases_html = "".join(case_html)

    role_html = []
    for role in ["Marksman", "Assassin", "Mage", "Fighter", "Tank", "Support"]:
        lst = sorted(roles.get(role, []), key=lambda x: x["fun"], reverse=True)[:3]
        if not lst:
            continue
        items = "".join(
            f'<div class="r"><span>{esc(h["name"])}</span><b>{h["fun"]:.0f}</b></div>' for h in lst
        )
        role_html.append(f'<div class="rolecol"><div class="rt">{ROLE_CN[role]} · 同定位前 3</div>{items}</div>')
    roles_html = "".join(role_html)

    # 对比数字
    win_top = sorted(heroes, key=lambda x: x["winRate"], reverse=True)[:20]
    overlap = sum(1 for h in win_top if h["rank"] <= 20)

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>爽感值 · 需求验证报告</title>
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <div class="eyebrow">LOL Stats · 需求验证 · {esc(s["generatedAt"])}</div>
  <h1>胜率榜之外，<br/>还需要一张「爽度榜」</h1>
  <p class="lead">
    用 {s["matches"]:,} 局国服海克斯大乱斗的十人全量数据，把“爽”拆成两层：
    <b>击杀、爆发、主宰</b>是通用廉价爽；<b>英雄专属强化组合</b>才是独特爽法。
    前者决定下限，后者决定这局值不值得截图。
  </p>
  <div class="statgrid">{stats_html}</div>

  <section class="section">
    <div class="sec-head">
      <div><div class="eyebrow">00 · 观点</div><h2>胜率是结果，爽感是体验</h2></div>
      <span class="tag">Spearman ρ = {s["spearmanWinFun"]:.3f}</span>
    </div>
    <div class="two">
      <div class="tier low">
        <div class="k">L1 · 廉价爽（低价值）</div>
        <div class="v">击杀 · 爆发 · 主宰</div>
        <p class="small muted" style="margin:0">
          最容易从数据网站拿到的指标：场均伤害占比、击杀、KDA、胜负。
          通用、稳定、但谁都能有，边际价值最低。
        </p>
      </div>
      <div class="tier high">
        <div class="k">L2 · 独特爽法（高价值）</div>
        <div class="v">英雄 × 强化组合</div>
        <p class="small muted" style="margin:0">
          双爆乘算、易损暴击大招、大法师高 CD 居家办公……
          只有在特定英雄身上才成立的“胡法”，才是稀缺体验。
        </p>
      </div>
    </div>
    <div class="formula">
      <b>L1</b> generic = 0.44·击杀爽 + 0.34·输出爽 + 0.22·主宰爽 − 0.10·憋屈<br/>
      <b>L2</b> combo_power = 0.45·强度 + 0.20·组合增益 + 0.20·独特性 + 0.15·易凑齐<br/>
      <b>爽感值</b> = min(100, min(72, L1) × (1 + 0.45·combo/100) + 成型加成 + 高光加成)
    </div>
    <div class="note" style="margin-top:14px">
      数据侧的两个反直觉结果：胜率前 20 只有 <b>{overlap}</b> 个进入爽度前 20；
      胜率第 <b>{ivern["winRank"]}</b> 的艾翁，爽度排 <b>{ivern["rank"]}</b>；
      胜率第 <b>{z["winRank"]}</b> 的卢锡安，爽度排 <b>{z["rank"]}</b>。
      胜率和爽感，确实不是同一件事。
    </div>
  </section>

  {personal_html}

  <section class="section">
    <div class="sec-head">
      <div><div class="eyebrow">02 · 全英雄</div><h2>爽度排行：先把“胡法”算出来</h2></div>
      <span class="tag">Top 20 / {s["champions"]} 英雄</span>
    </div>
    <div class="card pad" style="overflow:auto">
      <table>
        <thead><tr><th>#</th><th>英雄</th><th>爽度</th><th>独特爽法</th><th>代表胡法</th><th>类型</th><th>基础</th><th>上限</th></tr></thead>
        <tbody>{top_rows}</tbody>
      </table>
      <div class="small muted" style="margin-top:10px">基础 = 同榜百分位综合（中位 60% + 上限 20% + 高爽率 20%）；上限 = 该英雄前 10% 对局的爽感。</div>
    </div>

    <div class="card pad" style="margin-top:14px">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:6px">
        <div><h3>胜率 vs 爽度</h3><div class="small muted">每个点是一位英雄；颜色 = 该英雄最强胡法的类型</div></div>
        <div class="small muted">右上：又赢又爽 · 右下：赢了但坐牢 · 左上：输了也值</div>
      </div>
      {scatter}
      <div class="legend">
        <span><i class="dot" style="background:#dc2626"></i>双爆/爆发</span>
        <span><i class="dot" style="background:#2563eb"></i>居家办公</span>
        <span><i class="dot" style="background:#0f766e"></i>不死战神</span>
        <span><i class="dot" style="background:#7c3aed"></i>团队发动机</span>
        <span><i class="dot" style="background:#cbd5e1"></i>无明确胡法</span>
      </div>
    </div>

    <div style="margin-top:18px">
      <h3>五个可复现的“高级爽法”</h3>
      <div class="small muted" style="margin-bottom:10px">样本、胜率、伤害占比均来自本地缓存；提升是相对该英雄自身基线</div>
      <div class="cases">{cases_html}</div>
    </div>

    <div class="card pad" style="margin-top:14px">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:10px">
        <div><h3>同定位前 3</h3><div class="small muted">绝对榜被射手/刺客统治；同定位榜回答“我这个位置玩谁最爽”</div></div>
      </div>
      <div class="rolecols">{roles_html}</div>
    </div>

    <div class="card pad" style="margin-top:14px;overflow:auto">
      <h3 style="margin-bottom:8px">榜单末尾：赢也不爽的典型</h3>
      <table>
        <thead><tr><th>#</th><th>英雄</th><th>爽度</th><th>基础</th><th>坐牢率</th><th>胜率</th></tr></thead>
        <tbody>{bottom_rows}</tbody>
      </table>
      <div class="note" style="margin-top:12px">
        末尾不是“弱”，而是“爽感结构单一”：基础击杀/伤害低，且没有可识别的专属胡法。
        艾翁胜率第 {ivern["winRank"]}，但 {pct(ivern["lowRate"])} 的对局落在坐牢区；
        这正是“赢和爽不是一回事”的极端样本。
      </div>
    </div>
  </section>

  <section class="section">
    <div class="sec-head"><div><div class="eyebrow">03 · 口径</div><h2>怎么算，以及哪里会算错</h2></div></div>
    <div class="two">
      <div class="card pad">
        <h3>数据源</h3>
        <ul class="small" style="margin:8px 0 0;padding-left:18px;color:#4b5563;line-height:2">
          <li>本地 SGP 缓存：{s["matches"]:,} 局、{s["playerGames"]:,} 人次，2026-09-01 起，队列 2400，≥8 分钟，10 人完整对局。</li>
          <li>hexdata 公共数据：英雄/强化/装备元数据，`bands.json`、`destiny.json` 可直接拉取；英雄详情接口需登录。</li>
          <li>强化名称与稀有度：CommunityDragon `cherry-augments.json`（zh_CN）。</li>
          <li>英雄名称/定位：Data Dragon 16.23.1（zh_CN）。</li>
        </ul>
      </div>
      <div class="card pad">
        <h3>边界</h3>
        <ul class="small" style="margin:8px 0 0;padding-left:18px;color:#4b5563;line-height:2">
          <li>组合增益是相关性，不是因果；玩家会主动选择强化，存在选择偏差。</li>
          <li>样本集中在国服、当前账号 MMR 附近，不代表全分段。</li>
          <li>“爽”有主观成分；模型只覆盖可观测的行为与结果。</li>
          <li>特殊/无名强化（如乐队卡）已排除；版本更新后需重跑锚点。</li>
        </ul>
      </div>
    </div>
    <div class="note" style="margin-top:14px">
      复现：<code>python analysis/satisfaction/analyze.py</code> → <code>out/summary.json</code>；
      本页由 <code>render_report.py</code> 生成，无外部依赖。
    </div>
  </section>

  <div class="footer">
    LOL Stats · 娱乐性数据分析，不代表 Riot 官方评价 · {esc(s["generatedAt"])}
  </div>
</div>
</body>
</html>
"""

    path = os.path.join(OUT, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_doc)
    print("written", path, len(html_doc))


if __name__ == "__main__":
    main()
