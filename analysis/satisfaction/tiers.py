# -*- coding: utf-8 -*-
"""三层爽感模型的分类层。

L1 表现爽：这一局打得爽，但和强化胡没胡无关（爆杀 / 臭肉 / 丢子 / 数值）。
L2 通用爽：跨英雄普遍成立的强化组合（双爆、叠层、高 CD、全增伤、左脚踩右脚……）。
L3 独特爽：只有特定英雄才成立的协同（英雄 × 通用的放大，或英雄专属组合）。

这里只负责「认出这局命中了哪些家族」，强度由 analyze.py 用真实对局拟合。
"""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

# 家族定义：members 是强化中文名（同名多 id 会自动展开），items 是装备 id。
# need：至少命中几个才算触发；单卡就很强的家族用 1。
FAMILIES = [
    {
        "id": "crit", "name": "双爆", "need": 2,
        "desc": "暴击率 + 暴击伤害乘算，普攻/技能一起放大",
        "members": ["珠光护手", "珠光手镯", "易损", "关键暴击", "暴击律动", "暴击飞弹",
                    "升级：无尽之刃", "无尽之刃"],
        "items": [3031, 6676, 3036],
    },
    {
        "id": "stack", "name": "无限叠层", "need": 2,
        "desc": "物法皆修 / 踢踏舞 / 热舞怪兽 / 泰坦的坚决一类，越打越强",
        "members": ["物法皆修", "踢踏舞", "热舞怪兽", "泰坦的坚决", "无限循环往复", "循环往复"],
    },
    {
        "id": "cd_single", "name": "高 CD 单曲循环", "need": 2,
        "desc": "大法师 / 尤里卡把技能急速堆满，配单曲红人滚键盘",
        "members": ["大法师", "尤里卡", "急速之追求", "单曲红人"],
        "requireAny": ["大法师", "尤里卡", "急速之追求"],
    },
    {
        "id": "amp", "name": "全增伤", "need": 2,
        "desc": "牙仙子 / 有始有终 / 回归基本功 / 亮出你的剑，纯粹加伤害",
        "members": ["牙仙子", "有始有终", "回归基本功", "亮出你的剑", "巨人杀手",
                    "无尽大杀四方"],
    },
    {
        "id": "loop_mage", "name": "法系左脚踩右脚", "need": 2,
        "desc": "尤里卡 + 扇巴掌 + 巫师帽，法强/急速互相喂",
        "members": ["尤里卡", "扇巴掌", "沃格勒特的巫师帽", "任务：沃格勒特的巫师帽"],
    },
    {
        "id": "loop_tank", "name": "坦克左脚踩右脚", "need": 2,
        "desc": "钢化你心 + 坦克引擎 + 歌利亚巨人，血量转战力",
        "members": ["钢化你心", "任务：钢化你心", "坦克引擎", "歌利亚巨人"],
    },
    {
        "id": "convert", "name": "属性互换", "need": 1,
        "desc": "物理转魔法 / 魔法转物理，把一边的面板喂给另一边",
        "members": ["物理转魔法", "魔法转物理"],
    },
    {
        "id": "deathring", "name": "死亡之环秒人", "need": 1,
        "desc": "死亡之环按最大生命结算，一套技能直接消失",
        "members": ["死亡之环"],
    },
    {
        "id": "onhit_burst", "name": "小蜜蜂电刀", "need": 2,
        "desc": "小蜜蜂 + 电刀/纳什一类，一次雪球或一个技能直接带走",
        "members": ["小蜜蜂！！！", "弹跳蜜蜂"],
        "items": [3087, 3115, 3153, 3091],
    },
]

# 机制明确、但数据样本未必凑得够的英雄专属协同（写死兜底，避免被样本量淹没）。
KNOWN_SIGNATURES = {
    22: ["cd_single"],   # 艾希：大法师 / 高急速，全图大招「居家办公」
    17: ["cd_single"],   # 提莫：蘑菇铺满
    12: ["cd_single"],   # 阿利斯塔：无限 WQ
    30: ["cd_single"],   # 卡尔萨斯
    236: ["crit"],       # 卢锡安：圣枪洗礼吃暴击
    104: ["crit"],       # 格雷福斯
    360: ["crit"],       # 莎弥拉
    106: ["onhit_burst"],  # 沃利贝尔：小蜜蜂 + 电刀，雪球/E 秒人
    19: ["deathring"],   # 沃里克：1Q 秒人
    122: ["deathring"],  # 德莱厄斯
    8: ["convert"],      # 弗拉基米尔：属性互换
    13: ["convert"],     # 瑞兹
}

CRIT_WORDS = ("珠光", "暴击", "易损", "无尽", "收集者", "关键暴击")

# 装备面板：AD / AP / 技能急速倾向 / 移速倾向，用于 L1 的「数值爽」「丢子爽」。
ITEM_META: dict[int, dict] = {}


def load_items(path: str | None = None) -> dict[int, dict]:
    global ITEM_META
    if ITEM_META:
        return ITEM_META
    target = path or os.path.join(DATA, "item.json")
    try:
        raw = json.load(open(target, encoding="utf-8"))["data"]
    except Exception:
        return ITEM_META
    for key, item in raw.items():
        stats = item.get("stats") or {}
        tags = set(item.get("tags") or [])
        ITEM_META[int(key)] = {
            "name": item.get("name") or "",
            "ad": stats.get("FlatPhysicalDamageMod", 0) or 0,
            "ap": stats.get("FlatMagicDamageMod", 0) or 0,
            "hp": stats.get("FlatHPPoolMod", 0) or 0,
            "crit": stats.get("FlatCritChanceMod", 0) or 0,
            "ms": (stats.get("FlatMovementSpeedMod", 0) or 0)
                  + 200 * (stats.get("PercentMovementSpeedMod", 0) or 0),
            "haste": 1 if tags & {"AbilityHaste", "CooldownReduction"} else 0,
            "mobility": 1 if tags & {"NonbootsMovement", "Boots"} else 0,
            "gold": (item.get("gold") or {}).get("total", 0) or 0,
        }
    return ITEM_META


def build_name_index(aug_meta: dict[int, dict]) -> dict[str, list[int]]:
    index: dict[str, list[int]] = defaultdict(list)
    for aid, meta in aug_meta.items():
        name = (meta.get("name") or "").strip()
        if name:
            index[name].append(aid)
    return index


def resolve_families(aug_meta: dict[int, dict]) -> list[dict]:
    """把家族定义里的中文名展开成强化 id 集合。"""
    index = build_name_index(aug_meta)
    resolved = []
    for family in FAMILIES:
        ids: set[int] = set()
        missing = []
        for name in family["members"]:
            hits = index.get(name) or []
            if hits:
                ids.update(hits)
            else:
                missing.append(name)
        required = set()
        for name in family.get("requireAny") or []:
            required.update(index.get(name) or [])
        resolved.append({
            **family,
            "augIds": ids,
            "requireIds": required,
            "missing": missing,
        })
    return resolved


def detect_families(augments: list[int], items: list[int], families: list[dict]) -> list[dict]:
    """返回本局命中的家族，strength 先给结构分，后面再用真实数据校准。"""
    aug_set = set(augments)
    item_set = set(i for i in items if i)
    hits = []
    for family in families:
        ids = family["augIds"]
        matched = aug_set & ids
        count = len(matched)
        if family.get("items"):
            count += len(item_set & set(family["items"]))
        if count < family["need"]:
            continue
        required = family["requireIds"]
        if required and not (aug_set & required):
            continue
        # 结构强度：命中越多、越稀缺越强；2 个刚好触发 = 0.55，4 个拉满。
        strength = min(1.0, 0.45 + 0.18 * count)
        hits.append({
            "id": family["id"],
            "name": family["name"],
            "count": count,
            "strength": strength,
            "desc": family["desc"],
        })
    return hits


def item_panel(items: list[int]) -> dict:
    """从装备倒推面板：AD、AP、技能急速/移速倾向、装备价值。"""
    meta = load_items()
    ad = ap = hp = crit = ms = 0.0
    haste = mobility = 0
    gold = 0
    for iid in items:
        info = meta.get(iid)
        if not info:
            continue
        ad += info["ad"]
        ap += info["ap"]
        hp += info["hp"]
        crit += info["crit"]
        ms += info["ms"]
        haste += info["haste"]
        mobility += info["mobility"]
        gold += info["gold"]
    return {
        "ad": ad, "ap": ap, "hp": hp, "crit": crit, "ms": ms,
        "haste": haste, "mobility": mobility, "gold": gold,
    }


def is_crit_pair(a: str, b: str) -> bool:
    return any(w in a for w in CRIT_WORDS) and any(w in b for w in CRIT_WORDS)


def parse_crit_words(name: str) -> bool:
    return any(w in (name or "") for w in CRIT_WORDS)


_ = re  # 保留 re 供后续按描述匹配
