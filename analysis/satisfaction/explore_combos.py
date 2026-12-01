# -*- coding: utf-8 -*-
"""临时探针：找出目标英雄的强化单卡/组合表现。"""
import sqlite3, os, json, datetime, itertools, collections, sys
sys.stdout.reconfigure(encoding="utf-8")

DB = os.path.expandvars(r"%LOCALAPPDATA%\lol-stats\lol-stats.sqlite3")
HERE = os.path.dirname(os.path.abspath(__file__))
augs = {x["id"]: x for x in json.load(open(os.path.join(HERE, "data/augments_zh_cn.json"), encoding="utf-8"))}
champs = json.load(open(os.path.join(HERE, "data/champion.json"), encoding="utf-8"))["data"]
name2id = {v["title"]: int(v["key"]) for v in champs.values()}
TARGET = {name2id[n]: n for n in ["卢锡安", "艾希", "提莫", "金克丝", "凯特琳", "千珏", "泽丽", "阿克尚", "德莱文", "图奇", "易", "劫", "格雷福斯", "莎弥拉"]}

since = int(datetime.datetime(2026, 9, 1).timestamp() * 1000)
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
rows = con.execute("select game_json from match_cache where queue_id=2400 and game_duration>=480 and game_creation>=?",
                   (since,))

single = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])  # (cid,aid) -> n,wins,dmg,kills
pair = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
hero = collections.defaultdict(lambda: [0, 0, 0.0])
global_aug = collections.Counter()
games = 0
for (gj,) in rows:
    games += 1
    try:
        g = json.loads(gj)
    except Exception:
        continue
    ps = g.get("participants") or []
    if len(ps) != 10:
        continue
    dur = g.get("gameDuration") or 0
    teams = {}
    for q in ps:
        s = q["stats"]; t = q["teamId"]
        d = teams.setdefault(t, [0, 0])
        d[0] += s.get("totalDamageDealtToChampions", 0) or 0
        d[1] += s.get("kills", 0) or 0
    for q in ps:
        cid = q.get("championId")
        if cid not in TARGET:
            continue
        s = q["stats"]
        aid = [int(s.get(f"playerAugment{i}")) for i in range(1, 7) if s.get(f"playerAugment{i}")]
        for a in aid:
            global_aug[a] += 1
        dmg_share = (s.get("totalDamageDealtToChampions", 0) or 0) / max(teams[q["teamId"]][0], 1)
        h = hero[cid]
        h[0] += 1; h[1] += 1 if s.get("win") else 0; h[2] += dmg_share
        for a in aid:
            r = single[(cid, a)]
            r[0] += 1; r[1] += 1 if s.get("win") else 0; r[2] += dmg_share; r[3] += s.get("kills", 0)
        for a, b in itertools.combinations(sorted(set(aid)), 2):
            r = pair[(cid, a, b)]
            r[0] += 1; r[1] += 1 if s.get("win") else 0; r[2] += dmg_share; r[3] += s.get("kills", 0)

print("games", games)
for cid, nm in TARGET.items():
    h = hero[cid]
    if not h[0]:
        print(nm, "no games"); continue
    print(f"\n== {nm} n={h[0]} win={h[1]/h[0]*100:.1f}% dmg={h[2]/h[0]*100:.1f}%")
    ss = sorted([(v[0], v[1]/v[0], v[2]/v[0], v[3]/v[0], a) for (c, a), v in single.items() if c == cid and v[0] >= 30], reverse=True)
    print(" singles:", [(augs.get(a, {}).get("nameTRA", a), n, f"{w*100:.0f}%", f"{d*100:.0f}%", f"k{k:.0f}") for n, w, d, k, a in ss[:8]])
    pp = sorted([(v[0], v[1]/v[0], v[2]/v[0], v[3]/v[0], a, b) for (c, a, b), v in pair.items() if c == cid and v[0] >= 30], reverse=True)
    print(" pairs:", [(augs.get(a, {}).get("nameTRA", a), augs.get(b, {}).get("nameTRA", b), n, f"{w*100:.0f}%", f"{d*100:.0f}%", f"k{k:.0f}") for n, w, d, k, a, b in pp[:8]])

print("\n3123 珠光手镯 used", global_aug.get(3123, 0), "1048 used", global_aug.get(1048, 0), "1092 used", global_aug.get(1092, 0), "2087 used", global_aug.get(2087, 0))
