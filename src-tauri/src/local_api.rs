//! 本地 HTTP API —— 给外部网页（含已发布的在线站点）提供本机缓存数据。
//!
//! 设计约束：
//! - **读缓存只读**：`/api/*` 里的查询接口一律以 `SQLITE_OPEN_READ_ONLY` 打开缓存库。
//!   唯一会写库的是 `/api/lookup`：它借用本机客户端去 SGP 拉别人的战绩，顺手落进缓存，
//!   这样同一个号第二次查就是秒回。
//! - **仅回环**：监听 127.0.0.1，不做端口映射、不接受外部地址。
//! - **零新依赖**：手写 HTTP/1.1，只处理 GET / OPTIONS，一个连接一个请求。
//!
//! 浏览器侧的关键点：从 https 页面请求 http://127.0.0.1 会被当作 Private
//! Network Access，预检必须拿到 `Access-Control-Allow-Private-Network: true`，
//! 否则请求在控制台里被拦掉。这里无条件返回该头。
//!
//! 关闭方式：设置环境变量 `LOL_STATS_API=0` 后启动应用。
//!
//! 另外会按需拉起 cloudflared 快速隧道，把同一批接口映射到一个
//! `https://xxx.trycloudflare.com` 地址，方便把「查我电脑里的数据」分享给朋友。
//! 隧道进程是本进程的子进程，应用退出时一并回收；设置 `LOL_STATS_TUNNEL=0` 可关闭。

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;

use rusqlite::{Connection, OpenFlags};
use serde_json::{json, Value};

use crate::services::models::{Game, SummonerInfo};
use crate::services::stats;

pub const PORT: u16 = 17890;
const API_VERSION: u32 = 1;
/// 单次请求最多返回的对局数，防止有人把 1000 局一次性拉走。
const MAX_LIMIT: usize = 200;
const DEFAULT_LIMIT: usize = 50;

/// 已发布站点。隧道地址每次启动都不同，/share 负责把两者拼成一条可发的链接。
const SITE_BASE: &str = "https://league-fun-rank.app.workbuddy.host/";
const SITE_SHARE_CODE: &str = "OM76PWU2EG";

static TUNNEL_URL: Mutex<Option<String>> = Mutex::new(None);
static TUNNEL_CHILD: Mutex<Option<Child>> = Mutex::new(None);
static TUNNEL_STARTING: OnceLock<()> = OnceLock::new();
/// 查任意玩家要借用本机客户端打 SGP，同一时刻只放一个，免得多个访客把它打满。
static LOOKUP_LOCK: Mutex<()> = Mutex::new(());
static LOOKUP_LAST: Mutex<Option<std::time::Instant>> = Mutex::new(None);

fn tunnel_url() -> Option<String> {
    TUNNEL_URL.lock().ok().and_then(|guard| guard.clone())
}

/// 找 cloudflared：优先找 exe 同目录，其次找 E:\softs\cloudflared，最后交给 PATH。
fn find_cloudflared() -> Option<PathBuf> {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let candidate = dir.join("cloudflared.exe");
            if candidate.exists() {
                return Some(candidate);
            }
        }
    }
    let fallback = PathBuf::from(r"E:\softs\cloudflared\cloudflared.exe");
    if fallback.exists() {
        return Some(fallback);
    }
    None
}

fn start_tunnel() {
    if TUNNEL_STARTING.set(()).is_err() {
        return;
    }
    if matches!(
        std::env::var("LOL_STATS_TUNNEL").as_deref(),
        Ok("0") | Ok("off") | Ok("false")
    ) {
        eprintln!("[tunnel] LOL_STATS_TUNNEL 已禁用公网隧道");
        return;
    }
    let Some(binary) = find_cloudflared() else {
        eprintln!("[tunnel] 没找到 cloudflared.exe，跳过公网隧道");
        return;
    };

    let mut command = Command::new(&binary);
    command
        .args([
            "tunnel",
            "--url",
            &format!("http://127.0.0.1:{PORT}"),
            "--no-autoupdate",
            "--loglevel",
            "info",
        ])
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .stdin(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }

    match command.spawn() {
        Ok(mut child) => {
            let stderr = child.stderr.take();
            if let Ok(mut guard) = TUNNEL_CHILD.lock() {
                *guard = Some(child);
            }
            if let Some(stderr) = stderr {
                std::thread::spawn(move || {
                    for line in BufReader::new(stderr).lines().flatten() {
                        if let Some(url) = extract_tunnel_url(&line) {
                            if let Ok(mut guard) = TUNNEL_URL.lock() {
                                if guard.is_none() {
                                    eprintln!("[tunnel] 公网地址 {url}");
                                    eprintln!("[tunnel] 分享链接 {}", share_link(&url));
                                    *guard = Some(url);
                                }
                            }
                        }
                    }
                });
            }
        }
        Err(error) => eprintln!("[tunnel] 启动 cloudflared 失败：{error}"),
    }
}

fn extract_tunnel_url(line: &str) -> Option<String> {
    let start = line.find("https://")?;
    let rest = &line[start..];
    let end = rest.find(".trycloudflare.com")?;
    let host = &rest[..end + ".trycloudflare.com".len()];
    if host.len() <= "https://".len() + ".trycloudflare.com".len() {
        return None;
    }
    Some(host.trim_end_matches('/').to_string())
}

fn share_link(tunnel: &str) -> String {
    format!("{SITE_BASE}?sharecode={SITE_SHARE_CODE}&api={tunnel}")
}

/// 应用退出时回收隧道子进程。
pub fn stop() {
    if let Ok(mut guard) = TUNNEL_CHILD.lock() {
        if let Some(mut child) = guard.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}


pub fn start() {
    if matches!(
        std::env::var("LOL_STATS_API").as_deref(),
        Ok("0") | Ok("off") | Ok("false")
    ) {
        eprintln!("[api] LOL_STATS_API 已禁用本地只读服务");
        return;
    }

    std::thread::spawn(|| {
        let addr = format!("127.0.0.1:{PORT}");
        let listener = match TcpListener::bind(&addr) {
            Ok(listener) => listener,
            Err(error) => {
                // 端口被占多半是已经有一个实例在跑，静默让位即可。
                eprintln!("[api] 绑定 {addr} 失败（可能已有实例）：{error}");
                return;
            }
        };
        eprintln!("[api] 本地只读服务已启动 http://{addr}/api/health");
        // 监听就绪后再拉隧道，免得 cloudflared 一上来就连到空端口。
        start_tunnel();
        for stream in listener.incoming() {
            match stream {
                Ok(stream) => {
                    std::thread::spawn(move || {
                        let _ = handle(stream);
                    });
                }
                Err(_) => continue,
            }
        }
    });
}

fn handle(mut stream: TcpStream) -> std::io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_secs(8)))?;
    // /api/lookup 要等 SGP 拉完一批对局，写超时留足。
    stream.set_write_timeout(Some(Duration::from_secs(180)))?;

    let mut reader = BufReader::new(stream.try_clone()?);
    let mut request_line = String::new();
    if reader.read_line(&mut request_line)? == 0 {
        return Ok(());
    }
    // 读完请求头，避免响应提前写入导致对端 RST。
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line)? == 0 {
            break;
        }
        if line.trim().is_empty() {
            break;
        }
    }

    let mut parts = request_line.split_whitespace();
    let method = parts.next().unwrap_or("");
    let target = parts.next().unwrap_or("/");
    let (path, query) = match target.split_once('?') {
        Some((path, query)) => (path, query),
        None => (target, ""),
    };
    let params = parse_query(query);

    if method == "OPTIONS" {
        return respond(&mut stream, 204, "No Content", "");
    }
    if method != "GET" {
        return respond_json(
            &mut stream,
            405,
            "Method Not Allowed",
            &json!({ "ok": false, "error": "只支持 GET" }),
        );
    }

    let result = match path {
        "/share" => {
            // 打开 http://127.0.0.1:17890/share 直接跳到「带隧道地址的分享链接」，
            // 地址栏里那条就是可以发给朋友的链接。
            return match tunnel_url() {
                Some(url) => respond_with(
                    &mut stream,
                    302,
                    "Found",
                    "text/plain; charset=utf-8",
                    &format!("Location: {}\r\n", share_link(&url)),
                    "",
                ),
                None => respond_with(
                    &mut stream,
                    200,
                    "OK",
                    "text/html; charset=utf-8",
                    "",
                    SHARE_PENDING_HTML,
                ),
            };
        }
        "/api/health" => health_payload(),
        "/api/players" => players_payload(parse_usize(&params, "limit", 40)),
        "/api/recent" => recent_payload(&params),
        "/api/lookup" => lookup_payload(&params),
        _ => {
            return respond_json(
                &mut stream,
                404,
                "Not Found",
                &json!({
                    "ok": false,
                    "error": "未知接口",
                    "endpoints": ["/api/health", "/api/players", "/api/recent", "/api/lookup", "/share"]
                }),
            )
        }
    };

    match result {
        Ok(body) => respond_json(&mut stream, 200, "OK", &body),
        Err(error) => respond_json(
            &mut stream,
            503,
            "Service Unavailable",
            &json!({ "ok": false, "error": error }),
        ),
    }
}

fn respond_json(stream: &mut TcpStream, status: u16, reason: &str, body: &Value) -> std::io::Result<()> {
    respond(stream, status, reason, &body.to_string())
}

fn respond(stream: &mut TcpStream, status: u16, reason: &str, body: &str) -> std::io::Result<()> {
    respond_with(
        stream,
        status,
        reason,
        "application/json; charset=utf-8",
        "",
        body,
    )
}

fn respond_with(
    stream: &mut TcpStream,
    status: u16,
    reason: &str,
    content_type: &str,
    extra_headers: &str,
    body: &str,
) -> std::io::Result<()> {
    // Chrome / Edge 从 2025 起用 Local Network Access 取代旧的 Private Network
    // Access：公网页面访问 loopback 前会发预检，两代响应头都带上才都能过。
    let head = format!(
        "HTTP/1.1 {status} {reason}\r\n\
         Content-Type: {content_type}\r\n\
         Content-Length: {len}\r\n\
         Cache-Control: no-store\r\n\
         Access-Control-Allow-Origin: *\r\n\
         Access-Control-Allow-Methods: GET, OPTIONS\r\n\
         Access-Control-Allow-Headers: *\r\n\
         Access-Control-Allow-Private-Network: true\r\n\
         Access-Control-Allow-Local-Network: true\r\n\
         Access-Control-Max-Age: 600\r\n\
         {extra_headers}\
         Connection: close\r\n\
         \r\n",
        len = body.as_bytes().len()
    );
    stream.write_all(head.as_bytes())?;
    stream.write_all(body.as_bytes())?;
    stream.flush()
}

const SHARE_PENDING_HTML: &str = r#"<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>隧道还在启动</title>
<meta http-equiv="refresh" content="3">
<style>
body{margin:0;height:100vh;display:grid;place-items:center;background:#eef4f2;
     font:15px/1.7 "Microsoft YaHei",system-ui,sans-serif;color:#243b36}
.card{background:#fff;padding:28px 32px;border-radius:16px;text-align:center;
      box-shadow:0 12px 32px rgba(36,59,54,.1);max-width:420px}
h1{font-size:17px;margin:0 0 8px}
p{margin:0;color:#5c716c;font-size:13px}
</style></head><body>
<div class="card">
  <h1>隧道还在启动…</h1>
  <p>cloudflared 连上 Cloudflare 后这里会自动跳转，通常 3–8 秒。页面会自己刷新。</p>
</div>
</body></html>"#;

fn parse_query(query: &str) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for pair in query.split('&') {
        if pair.is_empty() {
            continue;
        }
        let (key, value) = match pair.split_once('=') {
            Some((key, value)) => (key, value),
            None => (pair, ""),
        };
        out.insert(percent_decode(key), percent_decode(value));
    }
    out
}

fn parse_usize(params: &HashMap<String, String>, key: &str, fallback: usize) -> usize {
    params
        .get(key)
        .and_then(|raw| raw.trim().parse::<usize>().ok())
        .filter(|value| *value > 0)
        .unwrap_or(fallback)
}

fn percent_decode(raw: &str) -> String {
    let bytes = raw.as_bytes();
    let mut out: Vec<u8> = Vec::with_capacity(bytes.len());
    let mut index = 0;
    while index < bytes.len() {
        match bytes[index] {
            b'%' if index + 2 < bytes.len() => {
                let hex = std::str::from_utf8(&bytes[index + 1..index + 3]).unwrap_or("");
                match u8::from_str_radix(hex, 16) {
                    Ok(byte) => {
                        out.push(byte);
                        index += 3;
                    }
                    Err(_) => {
                        out.push(bytes[index]);
                        index += 1;
                    }
                }
            }
            b'+' => {
                out.push(b' ');
                index += 1;
            }
            byte => {
                out.push(byte);
                index += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn db_path() -> Option<PathBuf> {
    let base = std::env::var_os("LOCALAPPDATA")?;
    let path = PathBuf::from(base).join("lol-stats").join("lol-stats.sqlite3");
    path.exists().then_some(path)
}

fn open_db() -> Result<Connection, String> {
    let path = db_path().ok_or_else(|| "没有找到本地缓存库（请先启动 lol-stats 查一次战绩）".to_string())?;
    let conn = Connection::open_with_flags(
        &path,
        OpenFlags::SQLITE_OPEN_READ_ONLY | OpenFlags::SQLITE_OPEN_NO_MUTEX,
    )
    .map_err(|error| format!("打开缓存库失败：{error}"))?;
    let _ = conn.busy_timeout(Duration::from_secs(3));
    Ok(conn)
}

fn health_payload() -> Result<Value, String> {
    let conn = open_db()?;
    let players: i64 = conn
        .query_row("SELECT COUNT(DISTINCT puuid) FROM player_match_index", [], |row| row.get(0))
        .unwrap_or(0);
    let matches: i64 = conn
        .query_row("SELECT COUNT(*) FROM match_cache", [], |row| row.get(0))
        .unwrap_or(0);
    let games: i64 = conn
        .query_row("SELECT COUNT(*) FROM player_match_index", [], |row| row.get(0))
        .unwrap_or(0);
    let tunnel = tunnel_url();
    Ok(json!({
        "ok": true,
        "app": "lol-stats",
        "version": env!("CARGO_PKG_VERSION"),
        "apiVersion": API_VERSION,
        "port": PORT,
        "players": players,
        "matches": matches,
        "playerGames": games,
        "tunnel": tunnel,
        "share": tunnel.as_deref().map(share_link),
    }))
}

/// 本地缓存里出现过的玩家，按对局数倒序。
fn players_payload(limit: usize) -> Result<Value, String> {
    let conn = open_db()?;
    let limit = limit.min(MAX_LIMIT);

    let mut stmt = conn
        .prepare(
            r#"
            SELECT puuid, COUNT(*) AS games, MAX(game_creation) AS last_played
            FROM player_match_index
            GROUP BY puuid
            ORDER BY games DESC
            LIMIT ?1
            "#,
        )
        .map_err(|error| format!("查询玩家失败：{error}"))?;

    let rows: Vec<(String, i64, i64)> = stmt
        .query_map([limit as i64], |row| {
            Ok((
                row.get::<_, String>(0)?,
                row.get::<_, i64>(1)?,
                row.get::<_, i64>(2).unwrap_or(0),
            ))
        })
        .map_err(|error| format!("查询玩家失败：{error}"))?
        .filter_map(|row| row.ok())
        .collect();

    let mut players = Vec::with_capacity(rows.len());
    for (index, (puuid, games, last_played)) in rows.iter().enumerate() {
        let name = lookup_name(&conn, puuid).unwrap_or_else(|| short_puuid(puuid));
        players.push(json!({
            "puuid": puuid,
            "name": name,
            "games": games,
            "lastPlayed": last_played,
            "isSelf": index == 0,
        }));
    }

    let total: i64 = conn
        .query_row("SELECT COUNT(DISTINCT puuid) FROM player_match_index", [], |row| row.get(0))
        .unwrap_or(0);

    Ok(json!({
        "ok": true,
        "total": total,
        "self": players.first().cloned().unwrap_or(Value::Null),
        "players": players,
    }))
}

/// 从 stats_cache 里取这个名字最近一次查询的结果。
fn lookup_name(conn: &Connection, puuid: &str) -> Option<String> {
    let mut stmt = conn
        .prepare(
            r#"
            SELECT json_extract(response_json, '$.summoner.gameName'),
                   json_extract(response_json, '$.summoner.displayName'),
                   json_extract(response_json, '$.summoner.tagLine')
            FROM stats_cache
            WHERE puuid = ?1
            ORDER BY stored_at_ms DESC
            LIMIT 1
            "#,
        )
        .ok()?;
    let (game_name, display_name, tag_line): (Option<String>, Option<String>, Option<String>) = stmt
        .query_row([puuid], |row| {
            Ok((
                row.get::<_, Option<String>>(0)?,
                row.get::<_, Option<String>>(1)?,
                row.get::<_, Option<String>>(2)?,
            ))
        })
        .ok()?;

    let base = game_name
        .filter(|value| !value.trim().is_empty())
        .or_else(|| display_name.filter(|value| !value.trim().is_empty()))?;
    match tag_line.filter(|value| !value.trim().is_empty()) {
        Some(tag) => Some(format!("{base}#{tag}")),
        None => Some(base),
    }
}

fn short_puuid(puuid: &str) -> String {
    puuid.chars().take(8).collect()
}

fn recent_payload(params: &HashMap<String, String>) -> Result<Value, String> {
    let puuid = params
        .get("puuid")
        .map(|value| value.trim().to_string())
        .filter(|value| !value.is_empty())
        .ok_or_else(|| "缺少 puuid 参数".to_string())?;
    let limit = parse_usize(params, "limit", DEFAULT_LIMIT).min(MAX_LIMIT);
    let queue = params
        .get("queue")
        .and_then(|raw| raw.trim().parse::<u32>().ok())
        .unwrap_or(0);

    let conn = open_db()?;
    let name = lookup_name(&conn, &puuid).unwrap_or_else(|| short_puuid(&puuid));

    let mut stmt = conn
        .prepare(
            r#"
            SELECT m.game_json
            FROM player_match_index i
            JOIN match_cache m
              ON m.sgp_server_id = i.sgp_server_id
             AND m.game_id = i.game_id
            WHERE i.puuid = ?1
              AND (?2 = 0 OR i.queue_id = ?2)
            ORDER BY i.game_creation DESC
            LIMIT ?3
            "#,
        )
        .map_err(|error| format!("查询对局失败：{error}"))?;

    let games_json: Vec<String> = stmt
        .query_map(rusqlite::params![&puuid, queue, limit as i64], |row| {
            row.get::<_, String>(0)
        })
        .map_err(|error| format!("查询对局失败：{error}"))?
        .filter_map(|row| row.ok())
        .collect();

    let mut games = Vec::with_capacity(games_json.len());
    let mut skipped = 0usize;
    for raw in &games_json {
        let Ok(game) = serde_json::from_str::<Game>(raw) else {
            skipped += 1;
            continue;
        };
        match recent_game_for(&game, &puuid) {
            Some(record) => games.push(record),
            None => skipped += 1,
        }
    }

    Ok(json!({
        "ok": true,
        "puuid": puuid,
        "name": name,
        "queueId": queue,
        "requested": limit,
        "returned": games.len(),
        "skipped": skipped,
        "games": games,
    }))
}

fn recent_game_for(game: &Game, puuid: &str) -> Option<crate::services::models::RecentGame> {
    let participant = game.participants.iter().find(|participant| {
        stats::identity_for_participant(game, participant.participant_id)
            .puuid
            .eq_ignore_ascii_case(puuid)
    })?;
    Some(stats::participant_to_recent_game(game, participant))
}

/// 网页真正会读的字段。同局队友名单、预组队记录一律不返回。
const GAME_FIELDS: &[&str] = &[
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
];

/// 查任意玩家：借用本机已登录的客户端解析 Riot ID，再从 SGP 拉最近若干局。
///
/// 这是访客「查自己账号」的唯一入口 —— 他不需要装客户端，只要机主这台机器开着游戏。
/// 拉到的对局会写进本机缓存，所以同一个号第二次查会命中缓存、秒回。
fn lookup_payload(params: &HashMap<String, String>) -> Result<Value, String> {
    let query = params
        .get("query")
        .map(|value| value.trim().to_string())
        .filter(|value| !value.is_empty())
        .ok_or_else(|| "缺少 query 参数，例如 ?query=名字%23TAG".to_string())?;
    if query.chars().count() > 64 {
        return Err("搜索内容太长".to_string());
    }
    let depth = parse_usize(params, "depth", 40).clamp(10, 120);

    // 串行 + 最小间隔：多人同时点，也不会把机主的客户端和 SGP 一起打满。
    let _guard = LOOKUP_LOCK.lock().unwrap_or_else(|error| error.into_inner());
    if let Ok(mut last) = LOOKUP_LAST.lock() {
        if let Some(previous) = *last {
            if previous.elapsed() < Duration::from_millis(1500) {
                return Err("查得太快了，隔两秒再试".to_string());
            }
        }
        *last = Some(std::time::Instant::now());
    }

    // 先精确检索候选：LCU 的 alias 接口对中文名会返回模糊结果，直接交给
    // resolve_summoner 会查错人，所以这里拿过滤后的候选再按 puuid 查。
    let candidates = tauri::async_runtime::block_on(
        crate::commands::search_summoner_candidates(query.clone(), Some("ALL".to_string())),
    )?;
    let candidate = candidates.into_iter().next().ok_or_else(|| {
        format!("没找到「{query}」。格式要写成 名字#TAG，跨区玩家也支持，但名字必须完全一致。")
    })?;

    let response = {
        let clients = crate::commands::create_clients().map_err(|error| error.to_string())?;
        let summoner = SummonerInfo {
            display_name: candidate.game_name.clone(),
            game_name: candidate.game_name.clone(),
            tag_line: candidate.tag_line.clone(),
            puuid: candidate.puuid.clone(),
            profile_icon_id: candidate.profile_icon_id,
            summoner_level: candidate.summoner_level,
            privacy: candidate.privacy.clone(),
            ..Default::default()
        };
        tauri::async_runtime::block_on(stats::load_player_stats_with_progress(
            &clients.lcu,
            Some(&clients.auth),
            Some(candidate.sgp_server_id.as_str()),
            summoner,
            depth,
            // 强制刷新：跳过一次整包缓存，让增量拉取把完整的召唤师资料写回库里，
            // 否则之前用 puuid 查出来的空名字会一直留在 stats_cache 里。
            true,
            true,
            |_, _| true,
        ))
        .map_err(|error| error.to_string())?
    };

    let summoner = &response.summoner;
    let name = summoner.riot_id();
    let mut games = Vec::with_capacity(response.recent_games.len());
    for game in &response.recent_games {
        let mut value =
            serde_json::to_value(game).map_err(|error| format!("序列化对局失败：{error}"))?;
        if let Value::Object(map) = &mut value {
            map.retain(|key, _| GAME_FIELDS.contains(&key.as_str()));
        }
        games.push(value);
    }

    let aram = response
        .recent_games
        .iter()
        .filter(|game| game.queue_id == 2400)
        .count();

    Ok(json!({
        "ok": true,
        "query": query,
        "puuid": summoner.puuid,
        "name": name,
        "profileIconId": summoner.profile_icon_id,
        "summonerLevel": summoner.summoner_level,
        "privacy": summoner.privacy,
        "depthRequested": response.depth_requested,
        "depthLoaded": response.depth_loaded,
        "total": games.len(),
        "aram": aram,
        "games": games,
    }))
}
