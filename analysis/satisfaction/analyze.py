# -*- coding: utf-8 -*-
"""爽感值 / 全英雄爽度排行 v3 —— 三层模型。

L1 表现爽：爆杀 / 臭肉 / 丢子 / 数值。只是这一局打得好，封顶 70。
L2 通用爽：跨英雄普遍的强化组合（双爆、叠层、高 CD、全增伤、左脚踩右脚）。
L3 独特爽：英雄 × 强化的专属协同（含通用家族被某个英雄放大）。

用法：
  python analyze.py --limit 5000
  python analyze.py

产物：
  out/summary.json
  out/hero_fun_ranking.csv
  out/personal_recent.csv
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import itertools
import json
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict

from tiers import (KNOWN_SIGNATURES, detect_families, item_panel, load_items,
                   resolve_families)

sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "out")

QUEUE_ARAM = 2400
MIN_DURATION = 8 * 60
MIN_CHAMP_GAMES = 200
TOP_SINGLE_N = 12
TOP_FREQ_N = 8
MIN_PAIR_N = 40
PERSONAL_LIMIT = 50

ANCHOR_Q = [0.01, 0.10, 0.25, 0.50, 0.75, 0.90, 0.99]
ANCHOR_S = [10, 28, 42, 56, 70, 84, 95]

ROLE_CN = {"Marksman": "射手", "Assassin": "刺客", "Mage": "法师",
           "Tank": "坦克", "Support": "辅助", "Fighter": "战士"}
ARCH_CN = {"burst": "爆发秒人", "siege": "居家办公", "tank": "不死战神",
           "utility": "团队发动机", "generic": "通用强化"}
PERF_CN = {"burst": "爆杀", "tank": "臭肉", "kite": "丢子", "stat": "数值"}
CRIT_WORDS = ("珠光", "暴击", "易损", "无尽", "收集者", "关键暴击")

# 由 main() 在启动时填好：强化家族（已展开成 id）与家族拟合结果。
FAMILIES: list[dict] = []
FAMILY_FIT: dict[str, dict] = {}
FAMILY_HERO: dict[tuple[int, str], dict] = {}
SIGNATURE_FAMILIES: dict[int, list[dict]] = {}

# 数据只能看到结果，看不到“为什么独特”；这里只给已确认机制加一点独特性权重。
MECHANIC_NOTES = {
    236: ("易损", "圣枪洗礼可暴击，R 扫射吃暴击收益"),
    22: ("大法师", "大招全球流，高急速下可远程办公"),
    17: ("大法师", "蘑菇阵 + 高急速，守家消耗"),
    119: ("珠光护手", "旋转飞斧 + 暴击装，双爆乘算"),
    221: ("暴击飞弹", "Q 可暴击，弹幕吃暴击收益"),
    166: ("连拨击锤", "E 钩索接平A，连拨击锤放大爆发"),
}


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def quantile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round(q * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def interpolate(x, xs, ys):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            span = xs[i] - xs[i - 1]
            t = 0.0 if span <= 0 else (x - xs[i - 1]) / span
            return ys[i - 1] + (ys[i] - ys[i - 1]) * t
    return ys[-1]


def load_meta():
    champ = json.load(open(os.path.join(DATA, "champion.json"), encoding="utf-8"))
    champs = {}
    for alias, item in champ["data"].items():
        # ddragon zh_CN 的 name 是称号，title 才是英雄名
        champs[int(item["key"])] = {
            "name": item["title"], "title": item["name"],
            "tags": item.get("tags") or [], "alias": alias,
            "ad": (item.get("stats") or {}).get("attackdamage", 60) or 60,
            "adlvl": (item.get("stats") or {}).get("attackdamagelvl", 3) or 3,
        }
    augs = json.load(open(os.path.join(DATA, "augments_zh_cn.json"), encoding="utf-8"))
    aug_meta = {}
    for a in augs:
        raw_name = (a.get("nameTRA") or a.get("name") or "").strip()
        aug_meta[int(a["id"])] = {
            "name": raw_name or f"强化 #{a['id']}",
            "rarity": (a.get("rarity") or "").replace("k", "").lower(),
        }
    return champs, aug_meta


def primary_role(tags):
    return (tags or ["Fighter"])[0]


def iter_games(con, since_ms, limit=0):
    sql = ("select game_id, game_creation, game_duration, game_json from match_cache "
           "where queue_id=? and game_duration>=? and game_creation>=? order by game_creation desc")
    if limit:
        sql += f" limit {int(limit)}"
    return con.execute(sql, (QUEUE_ARAM, MIN_DURATION, since_ms))


def analyze_game(game, aug_meta, champs):
    """返回每个参战者的基础数据 + 三层爽感素材。"""
    ps = game.get("participants") or []
    if len(ps) != 10:
        return None
    duration = game.get("gameDuration") or 0
    if duration < MIN_DURATION:
        return None
    teams = {}
    for q in ps:
        s = q.get("stats") or {}
        t = q.get("teamId")
        d = teams.setdefault(t, {"kills": 0, "deaths": 0, "damage": 0, "gold": 0,
                                 "taken": 0, "heal": 0, "control": 0, "towers": 0})
        d["kills"] += s.get("kills", 0) or 0
        d["deaths"] += s.get("deaths", 0) or 0
        d["damage"] += s.get("totalDamageDealtToChampions", 0) or 0
        d["gold"] += s.get("goldEarned", 0) or 0
        d["taken"] += (s.get("totalDamageTaken", 0) or 0) + (s.get("damageSelfMitigated", 0) or 0)
        d["heal"] += s.get("totalHeal", 0) or 0
        d["control"] += s.get("enemyChampionImmobilizations", 0) or 0
    for team in game.get("teams") or []:
        if team.get("teamId") in teams:
            teams[team["teamId"]]["towers"] = team.get("towerKills", 0) or 0
    if len(teams) != 2:
        return None
    tids = list(teams.keys())
    identity = {}
    for item in game.get("participantIdentities") or []:
        pid = item.get("participantId")
        if pid:
            identity[pid] = (item.get("player") or {}).get("puuid") or ""
    minutes = max(duration / 60.0, 1.0)
    rows = []
    for q in ps:
        s = q.get("stats") or {}
        team_id = q.get("teamId")
        enemy_id = tids[0] if tids[1] == team_id else tids[1]
        team, enemy = teams[team_id], teams[enemy_id]
        aug = []
        for i in range(1, 7):
            raw = s.get(f"playerAugment{i}")
            if not raw:
                continue
            name = (aug_meta.get(int(raw)) or {}).get("name", "")
            if not name or name.startswith("强化 #"):
                continue
            aug.append(int(raw))
        kills, deaths, assists = s.get("kills", 0) or 0, s.get("deaths", 0) or 0, s.get("assists", 0) or 0
        dmg = s.get("totalDamageDealtToChampions", 0) or 0
        gold = s.get("goldEarned", 0) or 0
        taken = (s.get("totalDamageTaken", 0) or 0) + (s.get("damageSelfMitigated", 0) or 0)
        heal = s.get("totalHeal", 0) or 0
        control = s.get("enemyChampionImmobilizations", 0) or 0
        win = bool(s.get("win"))
        dmg_share = dmg / max(team["damage"], 1)
        gold_share = gold / max(team["gold"], 1)
        taken_share = taken / max(team["taken"], 1)
        heal_share = heal / max(team["heal"], 1)
        control_share = control / max(team["control"], 1)

        kpm = kills / minutes
        kill_share = kills / max(team["kills"], 1)
        participation = (kills + assists) / max(team["kills"], 1)
        kill_joy = 100 * (0.38 * clamp01(kpm / 1.2) + 0.27 * clamp01(kill_share / 0.36)
                          + 0.20 * clamp01(participation / 0.78) + 0.15 * clamp01(kills / 22))
        dpm = dmg / minutes
        dpg = dmg / max(gold, 1)
        damage_joy = 100 * (0.50 * clamp01(dmg_share / 0.40) + 0.30 * clamp01(dpm / 3600)
                            + 0.20 * clamp01(dpg / 3.2))
        margin = (team["kills"] - enemy["kills"]) / max(team["kills"] + enemy["kills"], 1)
        win_v = 1.0 if win else 0.0
        domination = 100 * (0.50 * win_v + 0.30 * clamp01((margin + 0.15) / 0.60)
                            + 0.20 * win_v * clamp01((20.0 - minutes) / 8.0))
        frustration = 100 * (0.45 * clamp01((deaths - 13) / 9)
                             + 0.30 * clamp01((0.14 - dmg_share) / 0.10)
                             + 0.25 * (1.0 if (not win and margin < -0.25) else 0.0))
        generic = 0.44 * kill_joy + 0.34 * damage_joy + 0.22 * domination - 0.10 * frustration

        gold_n, prism, silver = 0, 0, 0
        for a in aug:
            r = (aug_meta.get(a) or {}).get("rarity")
            gold_n += r == "gold"
            prism += r == "prismatic"
            silver += r == "silver"
        count_score = clamp01((len(aug) - 3) / 3)
        rarity_score = clamp01((gold_n * 0.9 + prism * 1.3 + silver * 0.4) / 6)
        item_score = clamp01((sum(1 for i in range(7) if s.get(f"item{i}") not in (None, 0))) / 7)
        level_score = clamp01(((s.get("champLevel", 0) or 0) - 14) / 4)
        build_joy = 100 * (0.30 * count_score + 0.25 * rarity_score + 0.18 * item_score
                           + 0.12 * level_score + 0.15 * clamp01(gold_share / 0.28))

        highlight = 0.0
        if deaths == 0 and kills >= 8:
            highlight = 1.0
        if kills >= 20:
            highlight = 1.0
        if win and dmg_share >= 0.40:
            highlight = 1.0
        if deaths <= 1 and kills >= 12:
            highlight = max(highlight, 0.9)
        if kills >= 15 and dmg_share >= 0.35:
            highlight = max(highlight, 0.75)
        if (not win) and kills >= 15 and dmg_share >= 0.35:
            highlight = max(highlight, 0.6)
        highlight_joy = 100 * highlight

        cid = q.get("championId") or 0
        item_ids = [s.get(f"item{i}") or 0 for i in range(7)]
        panel = item_panel(item_ids)
        level = s.get("champLevel", 0) or 0
        meta_champ = champs.get(cid) or {}
        ad_est = (meta_champ.get("ad", 60)
                  + meta_champ.get("adlvl", 3) * max(0, level - 1) * 0.72
                  + panel["ad"])
        panel_power = ad_est + 0.7 * panel["ap"] + 0.01 * panel["hp"]

        # —— L1 表现爽：四种「这局打得爽」的样子，和胡没胡无关 ——
        taken_per_min = taken / minutes
        mitigated_share = (s.get("damageSelfMitigated", 0) or 0) / max(taken, 1)
        cd_move = panel["haste"] + panel["mobility"]
        burst = 100 * (0.30 * clamp01(kpm / 1.1) + 0.25 * clamp01(kill_share / 0.36)
                       + 0.25 * clamp01(dmg_share / 0.38) + 0.20 * clamp01(dpm / 3400))
        tank = 100 * (0.40 * clamp01(taken_share / 0.30) + 0.25 * clamp01(taken_per_min / 3000)
                      + 0.20 * clamp01((15 - deaths) / 12) + 0.15 * clamp01(mitigated_share / 0.45))
        kite = 100 * (0.30 * clamp01(damage_joy / 85) + 0.25 * clamp01((15 - deaths) / 12)
                      + 0.20 * clamp01(cd_move / 5)
                      + 0.25 * clamp01(max(heal_share, control_share) / 0.28))
        stat = 100 * (0.50 * clamp01((panel["ad"] + 0.7 * panel["ap"]
                                      + 0.01 * panel["hp"]) / 300)
                      + 0.30 * clamp01(gold_share / 0.30)
                      + 0.20 * clamp01(len([i for i in item_ids if i]) / 7))
        parts = {"burst": burst, "tank": tank, "kite": kite, "stat": stat}
        perf_type = max(parts, key=parts.get)
        # 只用最高项会让每局都接近满分；留一点「偏科」的权重，分布才拉得开。
        perf = 0.65 * parts[perf_type] + 0.35 * (sum(parts.values()) / 4)

        families = detect_families(aug, item_ids, FAMILIES)
        combo_power_raw = 100 * max([f["strength"] for f in families], default=0.0)

        rows.append({
            "championId": cid,
            "puuid": identity.get(q.get("participantId")) or q.get("puuid") or "",
            "kills": kills, "deaths": deaths, "assists": assists,
            "damage": dmg, "gold": gold, "taken": taken, "heal": heal, "control": control,
            "level": s.get("champLevel", 0) or 0,
            "items": sum(1 for i in range(7) if s.get(f"item{i}") not in (None, 0)),
            "win": win, "augments": aug, "teamId": team_id,
            "dmgShare": dmg_share, "goldShare": gold_share, "takenShare": taken_share,
            "healShare": heal_share, "controlShare": control_share,
            "teamKills": team["kills"], "enemyKills": enemy["kills"],
            "duration": duration, "gameId": game.get("gameId"),
            "gameCreation": game.get("gameCreation"),
            "killJoy": kill_joy, "damageJoy": damage_joy, "domination": domination,
            "buildJoy": build_joy, "highlightJoy": highlight_joy,
            "genericRaw": max(0.0, min(100.0, generic)),
            "perfRaw": round(perf, 2),
            "perfType": perf_type,
            "perfParts": {k: round(v, 1) for k, v in parts.items()},
            "families": families,
            "familyPower": round(combo_power_raw, 1),
            "panel": {"ad": round(ad_est, 1), "ap": panel["ap"],
                      "haste": panel["haste"], "mobility": panel["mobility"]},
        })
    return rows


def execution_score(p, archetype):
    win = 100.0 if p["win"] else 0.0
    low_death = 100 * clamp01((12 - p["deaths"]) / 8)
    assist = 100 * clamp01(p["assists"] / 25)
    taken = 100 * clamp01(p["takenShare"] / 0.30)
    heal = 100 * clamp01(p["healShare"] / 0.25)
    control = 100 * clamp01(p["controlShare"] / 0.30)
    if archetype == "burst":
        return 0.45 * p["damageJoy"] + 0.35 * p["killJoy"] + 0.20 * win
    if archetype == "siege":
        return 0.35 * win + 0.25 * low_death + 0.25 * assist + 0.15 * p["damageJoy"]
    if archetype == "tank":
        return 0.35 * taken + 0.25 * low_death + 0.20 * assist + 0.20 * win
    if archetype == "utility":
        return 0.35 * max(heal, control) + 0.25 * assist + 0.20 * win + 0.20 * low_death
    return p["genericRaw"]


def export_frontend_asset(summary, heroes, combos_by_hero, aug_meta, pop_avgs):
    """导出前端可直接 import 的静态资源（打包进 src/assets/satisfaction/）。"""
    asset_dir = os.path.abspath(os.path.join(HERE, "..", "..", "src", "assets", "satisfaction"))
    os.makedirs(asset_dir, exist_ok=True)

    def aug_name(aid):
        return (aug_meta.get(aid) or {}).get("name") or f"强化 #{aid}"

    combos = {}
    for cid, lst in combos_by_hero.items():
        combos[str(cid)] = [{
            "a": c["a"], "b": c["b"],
            "label": f"{aug_name(c['a'])} + {aug_name(c['b'])}",
            "arch": c["arch"], "archCn": c.get("archCn") or ARCH_CN[c["arch"]],
            "power": c["power"], "n": c["n"],
            "liftWin": round(c["liftWin"], 4),
            "liftDmg": round(c["liftDmg"], 4),
            "liftKills": round(c["liftKills"], 2),
            "cooccur": round(c["cooccur"], 4),
            "specificity": round(c["specificity"], 3),
        } for c in lst]

    rows = []
    for h in heroes:
        bc = h["bestCombo"]
        rows.append({
            "id": h["championId"], "name": h["name"], "role": h["role"],
            "roleCn": ROLE_CN.get(h["role"], h["role"]),
            "fun": h["fun"], "unique": h["unique"], "basic": h["basic"],
            "stability": h["stability"], "rank": h["rank"], "winRank": h["winRank"],
            "universal": h.get("universal", 0.0),
            "sigFamilies": h.get("signatureFamilies", []),
            "roleRank": h.get("roleRank"), "roleSize": h.get("roleSize"),
            "winRate": round(h["winRate"], 4), "n": h["n"],
            "median": round(h["median"], 1), "p90": round(h["p90"], 1),
            "highRate": round(h["highRate"], 4), "lowRate": round(h["lowRate"], 4),
            "comboCount": h["comboCount"],
            "best": None if not bc else {
                "label": bc["label"], "arch": bc["arch"], "archCn": bc["archCn"],
                "power": bc["power"], "n": bc["n"],
                "liftWin": round(bc["liftWin"], 4), "liftDmg": round(bc["liftDmg"], 4),
                "liftKills": round(bc["liftKills"], 2), "cooccur": round(bc["cooccur"], 4),
            },
        })

    curve = []
    if pop_avgs:
        curve = [[i / 200.0, round(quantile(pop_avgs, i / 200.0), 2)] for i in range(201)]

    payload = {
        "generatedAt": summary["generatedAt"],
        "since": summary["since"],
        "matches": summary["matches"],
        "playerGames": summary["playerGames"],
        "queueId": QUEUE_ARAM,
        "minDuration": MIN_DURATION,
        "samplePlayers": len(pop_avgs),
        "spearmanWinFun": summary["spearmanWinFun"],
        "anchors": summary["anchors"],
        "populationCurve": curve,
        "combos": combos,
        "heroes": rows,
        "familyDefs": [{
            "id": f["id"], "name": f["name"], "need": f["need"], "desc": f["desc"],
            "augIds": sorted(f["augIds"]), "requireIds": sorted(f["requireIds"]),
            "items": f.get("items") or [],
        } for f in FAMILIES],
        "familyFit": FAMILY_FIT,
        "knownSignatures": {str(k): v for k, v in KNOWN_SIGNATURES.items()},
        # 强化 id → 中文名 / 稀有度：前端要逐局展示「这局选了哪几个海克斯」，
        # 不能依赖运行时的游戏资产表（网页端没有那份数据）。
        "augmentNames": {str(k): v["name"] for k, v in aug_meta.items()},
        "augmentRarity": {str(k): v["rarity"] for k, v in aug_meta.items()},
        "itemStats": {
            str(iid): [round(info["ad"], 1), round(info["ap"], 1), info["hp"],
                       info["haste"], info["mobility"], round(info["crit"], 3)]
            for iid, info in load_items().items()
            if info["ad"] or info["ap"] or info["hp"] or info["haste"]
            or info["mobility"] or info["crit"]
        },
    }
    path = os.path.join(asset_dir, "satisfaction-data.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"asset -> {path} ({os.path.getsize(path) / 1024:.0f} KB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--since", default="2026-09-01")
    ap.add_argument("--db", default=os.path.expandvars(r"%LOCALAPPDATA%\lol-stats\lol-stats.sqlite3"))
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    champs, aug_meta = load_meta()
    load_items()
    FAMILIES.extend(resolve_families(aug_meta))
    since_ms = int(dt.datetime.strptime(args.since, "%Y-%m-%d").timestamp() * 1000)
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)

    owner = con.execute("select puuid, count(*) c from player_match_index group by puuid order by c desc limit 1").fetchone()
    owner_puuid = owner[0] if owner else ""
    owner_name = ""
    if owner_puuid:
        r = con.execute("select response_json from stats_cache where puuid=? order by stored_at_ms desc limit 1",
                        (owner_puuid,)).fetchone()
        if r:
            try:
                sm = json.loads(r[0]).get("summoner") or {}
                owner_name = sm.get("displayName") or sm.get("gameName") or ""
                if owner_name and sm.get("tagLine"):
                    owner_name = f"{owner_name}#{sm['tagLine']}"
            except Exception:
                pass

    champ_stats = defaultdict(lambda: {"n": 0, "wins": 0, "kills": 0, "deaths": 0, "assists": 0,
                                       "dmg": 0.0, "taken": 0.0, "heal": 0.0, "control": 0.0,
                                       "generic": 0.0, "aug": 0})
    champ_scores = defaultdict(list)
    single = defaultdict(lambda: {"n": 0, "wins": 0, "generic": 0.0, "dmg": 0.0,
                                  "kills": 0.0, "deaths": 0.0, "assists": 0.0,
                                  "taken": 0.0, "heal": 0.0, "control": 0.0})
    player_avg = defaultdict(lambda: {"n": 0, "sum": 0.0})
    personal = []
    all_raw = []
    total_games = 0

    print("pass1: generic satisfaction & single augments ...")
    for gid, creation, duration, gj in iter_games(con, since_ms, args.limit):
        try:
            game = json.loads(gj)
        except Exception:
            continue
        rows = analyze_game(game, aug_meta, champs)
        if not rows:
            continue
        total_games += 1
        for p in rows:
            all_raw.append(p["perfRaw"])
            cid = p["championId"]
            champ_scores[cid].append(p["perfRaw"])
            st = champ_stats[cid]
            st["n"] += 1
            st["wins"] += 1 if p["win"] else 0
            st["kills"] += p["kills"]; st["deaths"] += p["deaths"]; st["assists"] += p["assists"]
            st["dmg"] += p["dmgShare"]; st["taken"] += p["takenShare"]
            st["heal"] += p["healShare"]; st["control"] += p["controlShare"]
            st["generic"] += p["perfRaw"]; st["aug"] += len(p["augments"])
            for fam in p["families"]:
                bucket = FAMILY_HERO.setdefault((cid, fam["id"]),
                                                {"n": 0, "wins": 0, "generic": 0.0, "dmg": 0.0})
                bucket["n"] += 1
                bucket["wins"] += 1 if p["win"] else 0
                bucket["generic"] += p["perfRaw"]
                bucket["dmg"] += p["dmgShare"]
            for a in p["augments"]:
                s = single[(cid, a)]
                s["n"] += 1
                s["wins"] += 1 if p["win"] else 0
                s["generic"] += p["perfRaw"]
                s["dmg"] += p["dmgShare"]; s["kills"] += p["kills"]
                s["deaths"] += p["deaths"]; s["assists"] += p["assists"]
                s["taken"] += p["takenShare"]; s["heal"] += p["healShare"]
                s["control"] += p["controlShare"]
            pa = player_avg[p["puuid"]]
            pa["n"] += 1; pa["sum"] += p["perfRaw"]
            if p["puuid"] == owner_puuid:
                personal.append({
                    "gameId": p["gameId"], "gameCreation": p["gameCreation"],
                    "championId": cid, "win": p["win"],
                    "kills": p["kills"], "deaths": p["deaths"], "assists": p["assists"],
                    "damage": p["damage"], "gold": p["gold"], "level": p["level"],
                    "items": p["items"], "augments": p["augments"], "duration": duration,
                    "teamKills": p["teamKills"], "enemyKills": p["enemyKills"],
                    "dmgShare": round(p["dmgShare"], 4), "goldShare": round(p["goldShare"], 4),
                    "takenShare": round(p["takenShare"], 4), "healShare": round(p["healShare"], 4),
                    "controlShare": round(p["controlShare"], 4),
                    "killJoy": round(p["killJoy"], 1), "damageJoy": round(p["damageJoy"], 1),
                    "domination": round(p["domination"], 1), "buildJoy": round(p["buildJoy"], 1),
                    "highlightJoy": round(p["highlightJoy"], 1), "genericRaw": p["genericRaw"],
                    "perfRaw": p["perfRaw"], "perfType": p["perfType"],
                    "perfParts": p["perfParts"], "families": p["families"],
                    "panel": p["panel"],
                })

    all_sorted = sorted(all_raw)
    anchor_raw = [quantile(all_sorted, q) for q in ANCHOR_Q]
    print("anchors", [round(x, 1) for x in anchor_raw], "matches", total_games)

    def gen(raw):
        return round(interpolate(raw, anchor_raw, ANCHOR_S), 1)

    base = {}
    for cid, st in champ_stats.items():
        if st["n"] < 20:
            continue
        base[cid] = {
            "win": st["wins"] / st["n"], "dmg": st["dmg"] / st["n"],
            "kills": st["kills"] / st["n"], "deaths": st["deaths"] / st["n"],
            "assists": st["assists"] / st["n"], "taken": st["taken"] / st["n"],
            "heal": st["heal"] / st["n"], "control": st["control"] / st["n"],
            "generic": gen(st["generic"] / st["n"]),
        }

    # —— 家族拟合：同样一套组合，在很多英雄身上都成立 = 通用爽；
    #    只在少数英雄身上有额外收益 = 英雄专属（L3）。
    for family in FAMILIES:
        fitted = []
        for (cid, fid), bucket in FAMILY_HERO.items():
            if fid != family["id"] or cid not in base or bucket["n"] < 25:
                continue
            fitted.append({
                "cid": cid, "n": bucket["n"],
                "lift": gen(bucket["generic"] / bucket["n"]) - base[cid]["generic"],
                "win": bucket["wins"] / bucket["n"] - base[cid]["win"],
            })
        lifts = sorted(x["lift"] for x in fitted)
        median = quantile(lifts, 0.5) if lifts else 0.0
        universal = len(fitted) >= 20
        FAMILY_FIT[family["id"]] = {
            "id": family["id"], "name": family["name"], "desc": family["desc"],
            "members": family["members"],
            "breadth": len(fitted),
            "medianLift": round(median, 2),
            "universal": universal,
        }
        if not universal:
            continue
        for row in fitted:
            if row["n"] < 40 or row["lift"] < median + 4:
                continue
            SIGNATURE_FAMILIES.setdefault(row["cid"], []).append({
                "id": family["id"], "name": family["name"],
                "power": round(100 * (0.6 * clamp01(row["lift"] / 18)
                                      + 0.4 * clamp01(row["win"] / 0.08)), 1),
                "lift": round(row["lift"], 1), "n": row["n"],
            })

    def family_score(hit, fit=None):
        info = fit or FAMILY_FIT.get(hit["id"]) or {}
        lift01 = clamp01((max(0.0, info.get("medianLift", 0)) + 2) / 14)
        return round(100 * (0.60 * hit["strength"] + 0.40 * lift01), 1)

    print("families:", [(k, v["breadth"], v["medianLift"], "通用" if v["universal"] else "专属")
                        for k, v in FAMILY_FIT.items()])

    # 机制写在脸上的英雄专属协同：样本不够也认，强度按「明确机制」给。
    for cid, fam_ids in KNOWN_SIGNATURES.items():
        if cid not in base:
            continue
        existing = {x["id"] for x in SIGNATURE_FAMILIES.get(cid, [])}
        for fid in fam_ids:
            fit = FAMILY_FIT.get(fid)
            bucket = FAMILY_HERO.get((cid, fid))
            if not fit or not bucket or fid in existing or bucket["n"] < 10:
                continue
            SIGNATURE_FAMILIES.setdefault(cid, []).append({
                "id": fid, "name": fit["name"], "power": 85.0,
                "lift": round(gen(bucket["generic"] / bucket["n"]) - base[cid]["generic"], 1),
                "n": bucket["n"], "curated": True,
            })

    single_lift = {}
    for (cid, aid), s in single.items():
        b = base.get(cid)
        if not b or s["n"] < 50:
            continue
        lift_win = s["wins"] / s["n"] - b["win"]
        lift_dmg = s["dmg"] / s["n"] - b["dmg"]
        lift_generic = gen(s["generic"] / s["n"]) - b["generic"]
        single_lift[(cid, aid)] = {
            "n": s["n"], "liftWin": lift_win, "liftDmg": lift_dmg, "liftGeneric": lift_generic,
            "power": 0.5 * clamp01(lift_win / 0.08) + 0.3 * clamp01(lift_dmg / 0.04)
                     + 0.2 * clamp01(lift_generic / 10),
        }

    top_singles = {}
    for cid in base:
        lst = [(aid, v) for (c, aid), v in single_lift.items() if c == cid]
        by_power = sorted(lst, key=lambda x: (x[1]["power"], x[1]["liftWin"]), reverse=True)
        by_freq = sorted(lst, key=lambda x: x[1]["n"], reverse=True)
        ids = []
        for aid, _ in by_power[:TOP_SINGLE_N]:
            if aid not in ids:
                ids.append(aid)
        for aid, _ in by_freq[:TOP_FREQ_N]:
            if aid not in ids:
                ids.append(aid)
        top_singles[cid] = ids

    aug_hero_count = Counter()
    for cid, aids in top_singles.items():
        for aid in aids[:TOP_SINGLE_N]:
            aug_hero_count[aid] += 1

    print("pass2: signature pairs ...")
    pair = defaultdict(lambda: {"n": 0, "wins": 0, "generic": 0.0, "dmg": 0.0,
                                "kills": 0.0, "deaths": 0.0, "assists": 0.0,
                                "taken": 0.0, "heal": 0.0, "control": 0.0})
    for gid, creation, duration, gj in iter_games(con, since_ms, args.limit):
        try:
            game = json.loads(gj)
        except Exception:
            continue
        rows = analyze_game(game, aug_meta, champs)
        if not rows:
            continue
        for p in rows:
            cid = p["championId"]
            allowed = set(top_singles.get(cid) or [])
            cands = sorted(set(a for a in p["augments"] if a in allowed))
            if len(cands) < 2:
                continue
            g = p["perfRaw"]
            for a, b in itertools.combinations(cands, 2):
                r = pair[(cid, a, b)]
                r["n"] += 1
                r["wins"] += 1 if p["win"] else 0
                r["generic"] += g
                r["dmg"] += p["dmgShare"]; r["kills"] += p["kills"]
                r["deaths"] += p["deaths"]; r["assists"] += p["assists"]
                r["taken"] += p["takenShare"]; r["heal"] += p["healShare"]
                r["control"] += p["controlShare"]

    combos_by_hero = defaultdict(list)
    for (cid, a, b), r in pair.items():
        bst = base.get(cid)
        if not bst:
            continue
        min_n = max(MIN_PAIR_N, min(80, champ_stats[cid]["n"] // 25))
        if r["n"] < min_n:
            continue

        def lift(key, val):
            return val / r["n"] - bst[key]

        lift_win = lift("win", r["wins"])
        lift_dmg = lift("dmg", r["dmg"])
        lift_generic = gen(r["generic"] / r["n"]) - bst["generic"]
        lift_kills = lift("kills", r["kills"])
        lift_deaths = lift("deaths", r["deaths"])
        lift_assists = lift("assists", r["assists"])
        lift_taken = lift("taken", r["taken"])
        lift_heal = lift("heal", r["heal"])
        lift_control = lift("control", r["control"])
        single_best = max(single_lift.get((cid, a), {}).get("liftGeneric", 0),
                          single_lift.get((cid, b), {}).get("liftGeneric", 0))
        interaction = max(0.0, lift_generic - single_best)
        cooccur = r["n"] / max(1, champ_stats[cid]["n"])
        if lift_win < 0.008 and lift_generic < 2:
            continue

        role = primary_role(champs.get(cid, {}).get("tags"))
        if (lift_dmg >= 0.02 and lift_kills >= 1.0 and (r["dmg"] / r["n"]) >= 0.22
                and role in {"Marksman", "Assassin", "Fighter", "Mage"}):
            arch = "burst"
        elif (role in {"Mage", "Support", "Marksman"} and bst["dmg"] < 0.22
              and (r["dmg"] / r["n"]) < 0.215
              and lift_win >= 0.03
              and (lift_deaths <= -0.4 or lift_assists >= 1)):
            arch = "siege"
        elif (lift_taken >= 0.02 and lift_deaths <= 0
              and (role in {"Tank", "Fighter"} or bst["taken"] >= 0.28)):
            arch = "tank"
        elif ((lift_heal >= 0.02 or lift_control >= 0.02) and lift_assists >= 0.8
              and role in {"Support", "Mage", "Tank"} and bst["dmg"] < 0.22):
            arch = "utility"
        else:
            arch = "generic"

        spec = 1 - min(1.0, (aug_hero_count.get(a, 1) - 1) / 20)
        spec2 = 1 - min(1.0, (aug_hero_count.get(b, 1) - 1) / 20)
        specificity = (spec + spec2) / 2
        if cid in MECHANIC_NOTES:
            kw = MECHANIC_NOTES[cid][0]
            if kw in ((aug_meta.get(a) or {}).get("name"), (aug_meta.get(b) or {}).get("name")):
                specificity = min(1.0, specificity + 0.2)

        strength = (0.40 * clamp01(lift_win / 0.12) + 0.30 * clamp01(lift_generic / 15)
                    + 0.20 * clamp01(lift_dmg / 0.05) + 0.10 * clamp01(lift_kills / 4))
        power = 100 * (0.45 * strength + 0.20 * clamp01(interaction / 10)
                       + 0.20 * specificity + 0.15 * clamp01(cooccur / 0.25))
        if power < 45:
            continue
        name_a = (aug_meta.get(a) or {}).get("name", "")
        name_b = (aug_meta.get(b) or {}).get("name", "")
        crit = any(w in name_a for w in CRIT_WORDS) and any(w in name_b for w in CRIT_WORDS)
        arch_cn = "双爆秒人" if (arch == "burst" and crit) else ARCH_CN[arch]
        combos_by_hero[cid].append({
            "a": a, "b": b, "n": r["n"], "arch": arch, "archCn": arch_cn,
            "liftWin": lift_win, "liftDmg": lift_dmg, "liftGeneric": lift_generic,
            "liftKills": lift_kills, "liftDeaths": lift_deaths, "liftAssists": lift_assists,
            "interaction": interaction, "cooccur": cooccur, "specificity": specificity,
            "power": round(power, 1),
        })

    for cid in combos_by_hero:
        combos_by_hero[cid].sort(key=lambda x: x["power"], reverse=True)
        combos_by_hero[cid] = combos_by_hero[cid][:8]

    heroes = []
    for cid, scores in champ_scores.items():
        st = champ_stats[cid]
        if st["n"] < MIN_CHAMP_GAMES or cid not in champs or cid not in base:
            continue
        meta = champs[cid]
        scores_cal = sorted(gen(x) for x in scores)
        n = len(scores_cal)
        median = quantile(scores_cal, 0.5)
        p90 = quantile(scores_cal, 0.9)
        high = sum(1 for x in scores_cal if x >= 75) / n
        low = sum(1 for x in scores_cal if x < 40) / n
        combos = combos_by_hero.get(cid, [])
        sigs = [c for c in combos if c["power"] >= 55]
        best = sigs[0] if sigs else None
        sig_count = len(sigs)
        heroes.append({
            "championId": cid, "name": meta["name"], "title": meta["title"],
            "role": primary_role(meta["tags"]), "n": n,
            "winRate": st["wins"] / st["n"],
            "avgKills": st["kills"] / st["n"], "avgDeaths": st["deaths"] / st["n"],
            "avgAssists": st["assists"] / st["n"],
            "avgDmgShare": st["dmg"] / st["n"], "avgTakenShare": st["taken"] / st["n"],
            "median": median, "p90": p90, "highRate": high, "lowRate": low,
            "comboCount": sig_count,
            "bestCombo": ({
                "label": f"{aug_meta.get(best['a'], {}).get('name', best['a'])} + {aug_meta.get(best['b'], {}).get('name', best['b'])}",
                "arch": best["arch"], "archCn": best.get("archCn", ARCH_CN[best["arch"]]),
                "power": best["power"], "n": best["n"],
                "liftWin": best["liftWin"], "liftDmg": best["liftDmg"],
                "liftKills": best["liftKills"], "liftDeaths": best["liftDeaths"],
                "liftAssists": best["liftAssists"], "liftGeneric": best["liftGeneric"],
                "cooccur": best["cooccur"], "specificity": best["specificity"],
            } if best else None),
            "combos": [{
                "a": c["a"], "b": c["b"],
                "label": f"{aug_meta.get(c['a'], {}).get('name', c['a'])} + {aug_meta.get(c['b'], {}).get('name', c['b'])}",
                "arch": c["arch"], "archCn": c.get("archCn", ARCH_CN[c["arch"]]), "power": c["power"],
                "n": c["n"], "liftWin": c["liftWin"], "liftDmg": c["liftDmg"],
                "liftKills": c["liftKills"], "liftDeaths": c["liftDeaths"],
                "liftAssists": c["liftAssists"], "liftGeneric": c["liftGeneric"],
                "cooccur": c["cooccur"],
            } for c in combos],
        })

    def pct_rank(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        ranks = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            avg_pos = (i + j) / 2.0
            for k in range(i, j + 1):
                ranks[order[k]] = 100.0 * avg_pos / max(1, len(values) - 1)
            i = j + 1
        return ranks

    for key in ["median", "p90", "highRate", "comboCount", "lowRate"]:
        vals = [h[key] for h in heroes]
        for h, r in zip(heroes, pct_rank(vals)):
            h[key + "Pct"] = r

    lift_vals = [h["bestCombo"]["liftGeneric"] if h["bestCombo"] else 0 for h in heroes]
    co_vals = [h["bestCombo"]["cooccur"] if h["bestCombo"] else 0 for h in heroes]
    lift_pct = pct_rank(lift_vals)
    co_pct = pct_rank(co_vals)
    for h, lp, cp in zip(heroes, lift_pct, co_pct):
        best_power = h["bestCombo"]["power"] if h["bestCombo"] else 0.0
        count_score = min(1.0, h["comboCount"] / 3.0) * 100
        if not h["bestCombo"]:
            h["unique"] = 0.0
        else:
            h["unique"] = round(0.65 * best_power + 0.15 * count_score
                                + 0.10 * lp + 0.10 * cp, 1)
        sig_power = max([x["power"] for x in SIGNATURE_FAMILIES.get(h["championId"], [])],
                        default=0.0)
        if sig_power:
            h["unique"] = max(h["unique"], round(0.80 * sig_power, 1))
        h["basic"] = round(0.60 * h["medianPct"] + 0.20 * h["p90Pct"] + 0.20 * h["highRatePct"], 1)
        h["stability"] = round(100 - h["lowRatePct"], 1)

    # 通用爽的可达性：这个英雄有多容易吃到「跨英雄都成立」的强化组合。
    for h in heroes:
        cid = h["championId"]
        hit_games = 0
        strengths = []
        for fam_id, fit in FAMILY_FIT.items():
            if not fit["universal"]:
                continue
            bucket = FAMILY_HERO.get((cid, fam_id))
            if not bucket:
                continue
            hit_games += bucket["n"]
            strengths.append(100 * (0.6 * 0.55 + 0.4 * clamp01((fit["medianLift"] + 2) / 14)))
        hit_rate = min(1.0, hit_games / max(1, h["n"]))
        strength = sum(strengths) / len(strengths) if strengths else 0.0
        h["universal"] = round(100 * (0.55 * clamp01(hit_rate / 0.55) + 0.45 * strength / 100), 1)
        h["signatureFamilies"] = sorted(SIGNATURE_FAMILIES.get(cid, []),
                                        key=lambda x: x["power"], reverse=True)[:3]
        h["fun"] = round(0.50 * h["unique"] + 0.30 * h["universal"]
                         + 0.12 * h["basic"] + 0.08 * h["stability"], 1)

    heroes.sort(key=lambda x: x["fun"], reverse=True)
    for i, h in enumerate(heroes, 1):
        h["rank"] = i
    for i, h in enumerate(sorted(heroes, key=lambda x: x["winRate"], reverse=True), 1):
        h["winRank"] = i
    by_role = defaultdict(list)
    for h in heroes:
        by_role[h["role"]].append(h)
    for role, lst in by_role.items():
        lst.sort(key=lambda x: x["fun"], reverse=True)
        for i, h in enumerate(lst, 1):
            h["roleRank"] = i
            h["roleSize"] = len(lst)
            h["rolePct"] = round(100.0 * (len(lst) - i) / max(1, len(lst) - 1), 1)

    def spearman(a, b):
        def ranks(v):
            order = sorted(range(len(v)), key=lambda i: v[i])
            r = [0.0] * len(v)
            i = 0
            while i < len(order):
                j = i
                while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                    j += 1
                avg = (i + j) / 2.0 + 1
                for k in range(i, j + 1):
                    r[order[k]] = avg
                i = j + 1
            return r
        ra, rb = ranks(a), ranks(b)
        ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
        num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
        den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
        return num / den if den else 0.0

    rho = spearman([h["fun"] for h in heroes], [h["winRate"] for h in heroes])

    # ---------- 个人 ----------
    personal.sort(key=lambda x: x["gameCreation"], reverse=True)
    personal = personal[:PERSONAL_LIMIT]
    for g in personal:
        meta = champs.get(g["championId"]) or {"name": str(g["championId"]), "title": ""}
        g["championName"] = meta["name"]
        g["championTitle"] = meta.get("title", "")
        g["generic"] = gen(g["perfRaw"])
        combo = None
        for c in combos_by_hero.get(g["championId"], []):
            if c["power"] >= 55 and c["a"] in g["augments"] and c["b"] in g["augments"]:
                combo = c
                break
        g["combo"] = None
        if combo:
            g["combo"] = {
                "label": f"{aug_meta.get(combo['a'], {}).get('name', combo['a'])} + {aug_meta.get(combo['b'], {}).get('name', combo['b'])}",
                "arch": combo["arch"], "archCn": combo.get("archCn", ARCH_CN[combo["arch"]]),
                "power": combo["power"], "n": combo["n"],
            }
        exec_score = execution_score({
            "win": g["win"], "deaths": g["deaths"], "assists": g["assists"],
            "takenShare": g["takenShare"], "healShare": g["healShare"],
            "controlShare": g["controlShare"], "damageJoy": g["damageJoy"],
            "killJoy": g["killJoy"], "genericRaw": g["genericRaw"],
        }, combo["arch"] if combo else "generic")
        g["execution"] = round(exec_score, 1)
        l1 = gen(g["perfRaw"])
        hero_sig_ids = {x["id"] for x in SIGNATURE_FAMILIES.get(g["championId"], [])}
        l2_hits, l3_hits = [], []
        for fam in g["families"]:
            fit = FAMILY_FIT.get(fam["id"]) or {}
            if fit.get("universal") and fam["id"] not in hero_sig_ids:
                l2_hits.append(fam)
            else:
                l3_hits.append(fam)
        l2 = max([family_score(f) for f in l2_hits], default=0.0)
        l3 = max([combo["power"] if combo else 0.0] + [family_score(f) for f in l3_hits],
                 default=0.0)
        base_score = min(70.0, 0.78 * l1 + 0.22 * exec_score)
        g["score"] = round(min(100.0, base_score + 0.14 * l2 + 0.30 * l3
                               + 0.02 * g["highlightJoy"]), 1)
        g["adjustedBase"] = round(base_score, 1)
        g["buildBonus"] = 0.0
        g["highlightBonus"] = round(0.02 * g["highlightJoy"], 1)
        g["tiers"] = {
            "l1": round(l1, 1), "l2": round(l2, 1), "l3": round(l3, 1),
            "perfType": g["perfType"], "perfCn": PERF_CN.get(g["perfType"], g["perfType"]),
            "families": [f["name"] for f in g["families"]],
            "l2Families": [f["name"] for f in l2_hits],
            "l3Families": [f["name"] for f in l3_hits],
            "label": ("独特爽" if l3 > 0 else
                      ("通用爽" if l2 > 0 else PERF_CN.get(g["perfType"], "表现爽"))),
        }
        g["augmentNames"] = [(aug_meta.get(a) or {}).get("name", str(a)) for a in g["augments"]]

    pop_avgs = sorted(gen(pa["sum"] / pa["n"]) for pa in player_avg.values() if pa["n"] >= 20)
    personal_summary = None
    if personal:
        sc = [g["score"] for g in personal]
        avg = sum(sc) / len(sc)
        med = quantile(sorted(sc), 0.5)
        std = (sum((x - avg) ** 2 for x in sc) / len(sc)) ** 0.5
        recent10 = personal[:10]
        prev10 = personal[10:20]
        trend = (sum(g["score"] for g in recent10) / len(recent10)
                 - sum(g["score"] for g in prev10) / len(prev10)) if len(prev10) >= 5 else 0.0
        dims = {
            "perf": sum(g["tiers"]["l1"] for g in personal) / len(personal),
            "universal": sum(g["tiers"]["l2"] for g in personal) / len(personal),
            "signature": sum(g["tiers"]["l3"] for g in personal) / len(personal),
            "kill": sum(g["killJoy"] for g in personal) / len(personal),
            "damage": sum(g["damageJoy"] for g in personal) / len(personal),
            "build": sum(g["buildJoy"] for g in personal) / len(personal),
            "domination": sum(g["domination"] for g in personal) / len(personal),
            "highlight": sum(g["highlightJoy"] for g in personal) / len(personal),
            "combo": sum(g["combo"]["power"] if g["combo"] else 0 for g in personal) / len(personal),
        }
        combo_games = sum(1 for g in personal if g["combo"])
        arch_count = Counter(g["combo"]["arch"] for g in personal if g["combo"])
        win_rate = sum(1 for g in personal if g["win"]) / len(personal)
        high_rate = sum(1 for x in sc if x >= 75) / len(sc)
        low_rate = sum(1 for x in sc if x < 40) / len(sc)
        pct = 100.0 * sum(1 for x in pop_avgs if x <= avg) / max(1, len(pop_avgs))
        best = max(personal, key=lambda g: g["score"])
        worst = min(personal, key=lambda g: g["score"])
        if combo_games / len(personal) >= 0.25:
            persona = "胡法玩家"
        elif dims["kill"] >= dims["damage"]:
            persona = "收割型"
        else:
            persona = "炮台型"
        if pct >= 90:
            constitution = "天选爽人"
        elif pct >= 70:
            constitution = "易爽体质"
        elif pct >= 30:
            constitution = "普通体质"
        else:
            constitution = "难爽体质"
        tags = [persona, constitution]
        if combo_games / len(personal) >= 0.2:
            tags.append("胡法大成")
        if high_rate >= 0.3:
            tags.append("常爽")
        if low_rate >= 0.3:
            tags.append("常坐牢")
        if std >= 18:
            tags.append("大起大落")
        elif std <= 9:
            tags.append("稳定发挥")
        if trend >= 6:
            tags.append("最近回暖")
        elif trend <= -6:
            tags.append("最近降温")
        if arch_count.get("burst", 0) >= 2:
            tags.append("双爆信徒")
        if arch_count.get("siege", 0) >= 2:
            tags.append("居家办公")
        if dims["kill"] >= 72:
            tags.append("杀神")
        if dims["damage"] >= 72:
            tags.append("炮台")
        if win_rate >= 0.6 and avg < 55:
            tags.append("躺赢型")
        if win_rate <= 0.4 and avg >= 58:
            tags.append("悲壮型")

        combo_best = max((g["combo"] for g in personal if g["combo"]), key=lambda c: c["power"], default=None)
        conclusion = (
            f"近 {len(personal)} 局平均 {avg:.1f} 分，超过全服 {pct:.0f}% 的玩家；"
            f"最爽 {best['score']:.1f} 分（{best['championName']}），最憋屈 {worst['score']:.1f} 分。"
            + (f"其中 {combo_games} 局凑出了英雄专属胡法，"
               f"最强的是「{combo_best['label']}」（{combo_best['archCn']}）。"
               if combo_best else "近 50 局还没凑出英雄专属胡法，爽感主要靠基础击杀。")
        )
        personal_summary = {
            "games": personal, "avg": avg, "median": med, "p90": quantile(sorted(sc), 0.9),
            "max": max(sc), "min": min(sc), "std": std, "trend": trend,
            "highRate": high_rate, "lowRate": low_rate, "winRate": win_rate,
            "dims": dims, "comboGames": combo_games, "archCount": dict(arch_count),
            "persona": persona, "constitution": constitution, "tags": tags,
            "percentile": pct, "conclusion": conclusion,
            "best": {"championName": best["championName"], "score": best["score"]},
            "worst": {"championName": worst["championName"], "score": worst["score"]},
        }

    summary = {
        "generatedAt": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "since": args.since, "matches": total_games, "playerGames": len(all_raw),
        "champions": len(heroes),
        "anchors": {"q": ANCHOR_Q, "raw": [round(x, 2) for x in anchor_raw], "score": ANCHOR_S},
        "spearmanWinFun": round(rho, 3),
        "owner": {"puuid": owner_puuid, "name": owner_name},
        "heroes": heroes,
        "personal": personal_summary,
        "populationAvg": {
            "p10": quantile(pop_avgs, 0.1), "p25": quantile(pop_avgs, 0.25),
            "p50": quantile(pop_avgs, 0.5), "p75": quantile(pop_avgs, 0.75),
            "p90": quantile(pop_avgs, 0.9), "n": len(pop_avgs),
        },
    }

    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    with open(os.path.join(OUT, "hero_fun_ranking.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["排名", "英雄", "定位", "爽度", "独特爽法", "代表胡法", "类型", "组合强度",
                    "基础爽感", "上限", "坐牢率", "胡法数量", "易凑齐", "胜率", "胜率排名", "样本"])
        for h in heroes:
            bc = h["bestCombo"]
            w.writerow([h["rank"], h["name"], ROLE_CN.get(h["role"], h["role"]), h["fun"],
                        h["unique"], bc["label"] if bc else "", bc["archCn"] if bc else "",
                        bc["power"] if bc else 0, h["basic"], round(h["p90"], 1),
                        f'{h["lowRate"]*100:.1f}%', h["comboCount"],
                        f'{bc["cooccur"]*100:.1f}%' if bc else "0%",
                        f'{h["winRate"]*100:.1f}%', h["winRank"], h["n"]])

    with open(os.path.join(OUT, "personal_recent.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["时间", "英雄", "胜负", "K/D/A", "伤害占比", "胡法", "爽感值"])
        for g in personal:
            w.writerow([
                dt.datetime.fromtimestamp(g["gameCreation"] / 1000).strftime("%m-%d %H:%M"),
                g["championName"], "胜" if g["win"] else "负",
                f'{g["kills"]}/{g["deaths"]}/{g["assists"]}',
                f'{g["dmgShare"]*100:.1f}%',
                (g["combo"]["label"] + " · " + g["combo"]["archCn"]) if g["combo"] else "",
                g["score"]])

    export_frontend_asset(summary, heroes, combos_by_hero, aug_meta, pop_avgs)

    print(f"heroes={len(heroes)} rho={rho:.3f} personal={len(personal)}")
    print("top10:", [(h["rank"], h["name"], h["fun"], h["unique"],
                      h["bestCombo"]["archCn"] if h["bestCombo"] else "-") for h in heroes[:10]])
    print("bottom5:", [(h["rank"], h["name"], h["fun"]) for h in heroes[-5:]])
    if personal_summary:
        print("personal", round(personal_summary["avg"], 1), personal_summary["persona"], personal_summary["tags"])


if __name__ == "__main__":
    main()
