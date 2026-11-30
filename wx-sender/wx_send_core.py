"""发送核心：给 CLI 和常驻服务共用的一套逻辑。

单独拆出来是为了打包成 exe 后能直接调用，不必再 spawn 一个 Python 进程。
"""
import json
import threading
from pathlib import Path

from adapter import exclusiveRun, validateConfig
from binding import WechatOffline, checkAccountProcess, findAccountProcess
from outgoing import prepareMessages
from sender import NativeSender

# 每次推送都重新定位微信进程要 2~4 秒：本机有 5 个 Weixin.exe，每个都要枚举打开的文件
# 才能认出哪个持有目标账号。而绑定只在微信重启或重新登录后才失效，所以按
# 「配置路径 + 账号」缓存住原生通道，复用它就把单次推送从 ~5s 压到 ~1s。
_CACHE = {}
_CACHE_LOCK = threading.Lock()
_BUILD_LOCK = threading.Lock()


def _cacheKey(configPath: Path, config: dict):
    return (str(configPath), config["account"], config["selfId"])


def _alive(entry: dict) -> bool:
    process = entry["process"]
    try:
        return process.is_running() and process.create_time() == entry["started"]
    except Exception:
        return False


def _dropSender(key=None) -> None:
    with _CACHE_LOCK:
        if key is None:
            entries = list(_CACHE.values())
            _CACHE.clear()
        else:
            entry = _CACHE.pop(key, None)
            entries = [entry] if entry else []
    for entry in entries:
        try:
            entry["sender"].close()
        except Exception:
            pass


def _buildSender(config: dict):
    process = findAccountProcess(config)
    started = process.create_time()
    bound = {**config, "processId": process.pid}

    def checkProcess():
        checkAccountProcess(process, bound, started)

    return NativeSender(bound, checkProcess), process, started


def _getSender(configPath: Path, config: dict) -> NativeSender:
    key = _cacheKey(configPath, config)
    entry = _CACHE.get(key)
    if entry and _alive(entry):
        return entry["sender"]
    with _BUILD_LOCK:
        entry = _CACHE.get(key)
        if entry and _alive(entry):
            return entry["sender"]
        _dropSender(key)
        sender, process, started = _buildSender(config)
        with _CACHE_LOCK:
            _CACHE[key] = {"sender": sender, "process": process, "started": started}
        return sender


def warmSender(configPath: Path) -> dict:
    """提前完成绑定与原生通道初始化，让第一次推送也不必现找进程。"""
    configPath = Path(configPath).resolve()
    config = json.loads(configPath.read_text(encoding="utf-8-sig"))
    validateConfig(config)
    config["engineDir"] = str(configPath.parent / "engine")
    _getSender(configPath, config)
    return {"account": config["account"]}


def sendNow(configPath: Path, chatId: str, texts=None, images=None) -> dict:
    """同步发送一批内容到指定聊天。调用方负责串行化。"""
    texts = list(texts or [])
    images = list(images or [])
    if not texts and not images:
        raise ValueError("至少提供 --text 或 --image")

    configPath = Path(configPath).resolve()
    config = json.loads(configPath.read_text(encoding="utf-8-sig"))
    validateConfig(config)

    chat = next((c for c in config["chats"] if c["id"] == chatId), None)
    if chat is None:
        raise ValueError(f"聊天 {chatId} 不在 config.json 的 chats 中")

    stateDir = configPath.parent / config["account"]
    stateDir.mkdir(parents=True, exist_ok=True)
    config["engineDir"] = str(configPath.parent / "engine")

    items = [dict(type="text", text=t) for t in texts]
    items += [dict(type="image", path=str(Path(p).resolve())) for p in images]
    prepared = prepareMessages(items, config, stateDir)

    sent = 0
    lastError = None
    for attempt in (1, 2):
        # 微信重启后旧通道会失效，此时重建一次再发；已发出去过就不重试，避免重复
        sender = _getSender(configPath, config)
        try:
            with exclusiveRun(stateDir):
                for item in prepared:
                    kind = {"text": 1, "image": 2, "sticker": 3}[item["type"]]
                    value = item["text"] if kind == 1 else item["path"]
                    sender.send(chat["id"], kind, value)
                    sent += 1
            return {"ok": True, "chat": chat["id"], "sent": len(prepared)}
        except WechatOffline as error:
            lastError = error
            _dropSender(_cacheKey(configPath, config))
            if sent or attempt == 2:
                raise
    raise lastError or RuntimeError("发送失败")
