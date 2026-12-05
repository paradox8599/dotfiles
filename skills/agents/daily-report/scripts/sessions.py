#!/usr/bin/env python3
"""收集日报素材：agy 与 opencode session 的用户/助手正文。

数据源（--source all|agy|opencode，默认 all）：
- opencode：只读打开本地数据库（默认 ~/.local/share/opencode/opencode.db）。user 读
  session_message.data.text；assistant 自 v2.4.2 起正文存于 session_part
  （type='text' 的 data.text，按 seq/ordinal 排序），旧消息无 part 记录时回退
  session_message.data.content。
- agy：只读打开 ~/.gemini/antigravity-cli/conversation_summaries.db，正文读
  brain/<id>/.system_generated/logs/transcript_full.jsonl（缺失回退 transcript.jsonl），
  USER_INPUT 提取 <USER_REQUEST>，PLANNER_RESPONSE 提取 content。

时间范围：--date YYYY-MM-DD（当天 [00:00, 次日00:00)），或 --since / --until。
--since / --until 支持纯日期（--since 取当天 00:00:00，--until 次日 00:00:00 排他）
或精确本地时间 YYYY-MM-DD[ T]HH:MM[:SS]（--until 精确到分 +60s 排他、到秒 +1s 排他；
即 [start, end) 半开区间）。只传 --since 时默认截止到今天结束。
"""

import argparse
import datetime
import json
import os
import re
import sqlite3
import sys
import urllib.parse

DEFAULT_EXCLUDE = r"日报|daily report"

SES_ID_RE = re.compile(r"ses_[0-9a-f]+")
USER_REQUEST_RE = re.compile(r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.DOTALL)
SYSTEM_TAG_RES = (
    re.compile(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.DOTALL),
    re.compile(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", re.DOTALL),
)
POINT_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?$")


def default_db_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "opencode", "opencode.db")


def default_agy_dir():
    return os.path.expanduser("~/.gemini/antigravity-cli")


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_date(raw):
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        die(f"invalid date '{raw}' — expected YYYY-MM-DD")


def day_bounds(d):
    start = datetime.datetime.combine(d, datetime.time.min).timestamp()
    end = datetime.datetime.combine(d + datetime.timedelta(days=1), datetime.time.min).timestamp()
    return int(start * 1000), int(end * 1000)


def parse_point(raw, option):
    """解析 --since/--until 的时间点，返回 (naive 本地 datetime, 粒度 day|minute|second)。"""
    m = POINT_RE.match(raw.strip())
    if not m:
        die(f"invalid {option} value '{raw}' — expected YYYY-MM-DD[ HH:MM[:SS]]")
    try:
        d = datetime.date.fromisoformat(m.group(1))
    except ValueError:
        die(f"invalid {option} value '{raw}' — expected YYYY-MM-DD[ HH:MM[:SS]]")
    if m.group(2) is None:
        return datetime.datetime.combine(d, datetime.time.min), "day"
    sec = int(m.group(4) or 0)
    dt = datetime.datetime(d.year, d.month, d.day, int(m.group(2)), int(m.group(3)), sec)
    return dt, ("second" if m.group(4) is not None else "minute")


def resolve_range(date_arg, since_arg, until_arg):
    """返回 [start_ms, end_ms) 半开区间（本地时区）。"""
    if date_arg and (since_arg or until_arg):
        die("--date 与 --since/--until 互斥，只能二选一")
    if until_arg and not since_arg:
        die("--until 需要与 --since 一起使用")
    if date_arg:
        d = parse_date(date_arg)
        return day_bounds(d)
    if not since_arg:
        return day_bounds(datetime.datetime.now().astimezone().date())

    since_dt, _ = parse_point(since_arg, "--since")
    start = int(since_dt.timestamp() * 1000)
    if until_arg:
        until_dt, granularity = parse_point(until_arg, "--until")
        if granularity == "day":
            end = day_bounds(until_dt.date())[1]
        elif granularity == "minute":
            end = int((until_dt + datetime.timedelta(seconds=60)).timestamp() * 1000)
        else:
            end = int((until_dt + datetime.timedelta(seconds=1)).timestamp() * 1000)
    else:
        today = datetime.datetime.now().astimezone().date()
        end = day_bounds(today)[1]
    if start >= end:
        die(f"时间范围无效：start ({since_arg}) >= end ({until_arg or '今天结束'})")
    return start, end


def local_dt(ms):
    return datetime.datetime.fromtimestamp(ms / 1000)


def same_local_day(a_ms, b_ms):
    return local_dt(a_ms).date() == local_dt(b_ms).date()


def range_label(start, end):
    """返回 (标题标签, 是否跨天)。标签中的终点显示排他上界本身。"""
    s = local_dt(start)
    if same_local_day(start, end - 1):
        d = s.date()
        if day_bounds(d) == (start, end):
            return f"{d.isoformat()} {d.strftime('%a')}", False
        return f"{d.isoformat()} {d.strftime('%a')} {s:%H:%M}–{local_dt(end):%H:%M}", False
    return f"{s:%Y-%m-%d %H:%M} → {local_dt(end):%Y-%m-%d %H:%M}", True


def make_fmt_time(cross_day):
    if cross_day:
        return lambda ms: local_dt(ms).strftime("%m-%d %H:%M")
    return lambda ms: local_dt(ms).strftime("%H:%M")


def normalize_dir(path):
    return os.path.realpath(os.path.expanduser(path))


def matches_dir(directory, roots):
    if not directory:
        return False
    directory = normalize_dir(directory)
    return any(os.path.commonpath((directory, root)) == root for root in roots)


# ---------- opencode ----------

def has_table(db, name):
    row = db.execute(
        "select 1 from sqlite_master where type='table' and name=?", (name,)
    ).fetchone()
    return row is not None


def load_session_parts(db, session_id):
    parts = {}
    for mid, ordinal, ptype, data in db.execute(
        "select message_id, ordinal, type, data from session_part where session_id=?",
        (session_id,),
    ):
        parts.setdefault(mid, []).append((ordinal, ptype, data))
    for messages in parts.values():
        messages.sort(key=lambda item: item[0])
    return parts


def load_entries(db, session_id, start, end, part_map, use_parts):
    """提取 [start, end) 内的 user/assistant 正文。

    返回 (entries, assistant_scanned)：entries 为 (ms, role, text) 列表，
    assistant_scanned 是该会话在范围内扫描到的 assistant 消息数（用于防静默失效告警）。
    """
    entries = []
    assistant_scanned = 0
    for mid, mtype, data, tc in db.execute(
        "select id, type, data, time_created from session_message "
        "where session_id=? and time_created>=? and time_created<? order by seq",
        (session_id, start, end),
    ):
        if mtype not in ("user", "assistant"):
            continue
        try:
            msg = json.loads(data)
        except (TypeError, ValueError):
            continue
        if msg.get("synthetic"):
            continue
        if mtype == "user":
            text = (msg.get("text") or "").strip()
            if text:
                entries.append((tc, "user", text))
            continue
        assistant_scanned += 1
        texts = []
        if use_parts and mid in part_map:
            # v2.4.2+：assistant 正文在 session_part（无 synthetic 字段）。
            for _ordinal, ptype, pdata in part_map[mid]:
                if ptype != "text":
                    continue
                try:
                    part = json.loads(pdata)
                except (TypeError, ValueError):
                    continue
                text = (part.get("text") or "").strip()
                if text:
                    texts.append(text)
        else:
            # 旧版本历史消息：正文仍在 session_message.data.content。
            for part in msg.get("content") or []:
                if part.get("type") != "text" or part.get("synthetic"):
                    continue
                text = (part.get("text") or "").strip()
                if text:
                    texts.append(text)
        for text in texts:
            entries.append((tc, "assistant", text))
    return entries, assistant_scanned


def collect_opencode(db_path, args, dirs, exclude_re, start, end):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    use_parts = has_table(db, "session_part")
    rows = db.execute(
        "select id, title, directory, parent_id "
        "from session_v2 where time_updated>=? and time_created<? order by time_created",
        (start, end),
    ).fetchall()

    kept, excluded = [], []
    for sid, title, directory, parent_id in rows:
        if not args.include_children and parent_id is not None:
            continue
        if not args.all_dirs and not matches_dir(directory, dirs):
            continue
        title = title or ""
        if exclude_re.search(title):
            excluded.append(title)
            continue
        kept.append((sid, title, directory))

    results = []
    assistant_scanned = 0
    assistant_extracted = 0
    for sid, title, directory in kept:
        part_map = load_session_parts(db, sid) if use_parts else {}
        entries, scanned = load_entries(db, sid, start, end, part_map, use_parts)
        assistant_scanned += scanned
        if entries:
            assistant_extracted += sum(1 for _t, role, _x in entries if role == "assistant")
            results.append({
                "id": sid, "title": title, "dir": directory,
                "entries": entries, "source": "opencode",
            })
    if assistant_scanned > 0 and assistant_extracted == 0:
        print(
            f"WARNING: 时间范围内扫描到 {assistant_scanned} 条 opencode assistant 消息，"
            "但未提取到任何正文 —— opencode 消息存储格式可能已再次变化，"
            "请检查 daily-report 脚本的 session_part / session_message 读取逻辑",
            file=sys.stderr,
        )
    return results, excluded


# ---------- agy ----------

def parse_utc_ms(raw):
    """解析 UTC ISO 时间（兼容 Z 与 +00:00），返回本地毫秒时间戳；失败返回 None。"""
    if not raw:
        return None
    s = str(raw).strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    # 截断超过 6 位的 fractional seconds，兼容 fromisoformat。
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.UTC)
    return int(dt.timestamp() * 1000)


def parse_workspace_uris(raw):
    """workspace_uris（JSON 数组字符串）转本地路径列表。"""
    try:
        uris = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    paths = []
    if not isinstance(uris, list):
        return paths
    for uri in uris:
        if not isinstance(uri, str):
            continue
        parsed = urllib.parse.urlparse(uri)
        if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
            continue
        paths.append(urllib.parse.unquote(parsed.path))
    return paths


def extract_user_input(content):
    """USER_INPUT 正文：优先提取 <USER_REQUEST>，否则剥离系统标签取剩余文本。"""
    if USER_REQUEST_RE.search(content):
        parts = [p.strip() for p in USER_REQUEST_RE.findall(content)]
        return "\n".join(p for p in parts if p)
    stripped = content
    for tag_re in SYSTEM_TAG_RES:
        stripped = tag_re.sub("", stripped)
    return stripped.strip()


def read_agy_transcript(agy_dir, cid, start, end):
    """按文件行顺序读取 transcript（不去重、不按 step_index 排序）。

    返回 (entries, linked_sids)：entries 为 (本地ms, role, text)，
    linked_sids 是时间范围内 step 文本中出现的 opencode session id。
    """
    base = os.path.join(agy_dir, "brain", cid, ".system_generated", "logs")
    path = os.path.join(base, "transcript_full.jsonl")
    if not os.path.isfile(path):
        path = os.path.join(base, "transcript.jsonl")
    if not os.path.isfile(path):
        return [], []
    entries = []
    linked_sids = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                step = json.loads(line)
            except ValueError:
                continue
            if not isinstance(step, dict):
                continue
            ts = parse_utc_ms(step.get("created_at"))
            if ts is None or not (start <= ts < end):
                continue
            linked_sids.update(SES_ID_RE.findall(line))
            stype = step.get("type")
            if stype == "USER_INPUT":
                text = extract_user_input(step.get("content") or "")
                if text:
                    entries.append((ts, "user", text))
            elif stype == "PLANNER_RESPONSE":
                text = (step.get("content") or "").strip()
                if text:
                    entries.append((ts, "assistant", text))
            # GENERIC / SYSTEM_MESSAGE / CHECKPOINT / ERROR_MESSAGE 不作为正文输出。
    return entries, linked_sids


def collect_agy(agy_dir, args, dirs, exclude_re, start, end):
    db = sqlite3.connect(
        f"file:{os.path.join(agy_dir, 'conversation_summaries.db')}?mode=ro", uri=True, timeout=5
    )
    rows = db.execute(
        "select conversation_id, title, workspace_uris, last_modified_time, "
        "step_count, parent_conversation_id from conversation_summaries"
    ).fetchall()

    results = []
    excluded = []
    soft_links = {}  # opencode sid -> [agy conversation_id]
    for cid, title, ws_raw, last_modified, step_count, parent in rows:
        if not args.include_children and parent:
            continue
        if not step_count:
            continue
        title = title or ""
        if exclude_re.search(title):
            excluded.append(title)
            continue
        workspaces = parse_workspace_uris(ws_raw)
        if not args.all_dirs:
            if not workspaces:
                continue
            if not any(matches_dir(w, dirs) for w in workspaces):
                continue
        # 性能优化：last_modified_time 早于范围起点时不必读 transcript。
        if last_modified and not str(last_modified).startswith("0001-01-01"):
            lmt_ms = parse_utc_ms(last_modified)
            if lmt_ms is not None and lmt_ms < start:
                continue
        entries, linked_sids = read_agy_transcript(agy_dir, cid, start, end)
        for sid in linked_sids:
            ids = soft_links.setdefault(sid, [])
            if cid not in ids:
                ids.append(cid)
        if entries:
            results.append({
                "id": cid, "title": title,
                "dir": normalize_dir(workspaces[0]) if workspaces else "(no workspace)",
                "entries": entries, "source": "agy",
            })
    return results, excluded, soft_links


# ---------- 输出 ----------

def main():
    ap = argparse.ArgumentParser(
        description="收集 agy / opencode session 正文，输出 markdown 到 stdout",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "时间语义：--since / --until 构成 [start, end) 半开区间（本地时区）。\n"
            "纯日期：--since 取当天 00:00:00，--until 为次日 00:00:00（含当天全天）；\n"
            "精确到分：--until 含该分钟（+60s 排他）；精确到秒：--until 含该秒（+1s 排他）。\n"
            "只传 --since 时默认截止到今天结束。--date 等价于 --since/--until 取当天全天。"
        ),
    )
    ap.add_argument("--source", choices=("all", "agy", "opencode"), default="all",
                    help="数据源：all（默认）/ agy / opencode")
    ap.add_argument("--date", help="日期 YYYY-MM-DD（默认今天；与 --since/--until 互斥）")
    ap.add_argument("--since", help="范围起点 YYYY-MM-DD[ HH:MM[:SS]]（本地时区，含端点）")
    ap.add_argument("--until", help="范围终点 YYYY-MM-DD[ HH:MM[:SS]]（含该日/该分钟/该秒，排他上界）")
    ap.add_argument("--dir", action="append", default=[],
                    help="目录及其子目录（可重复；默认当前目录）")
    ap.add_argument("--all-dirs", action="store_true", help="不限目录，按目录分组输出")
    ap.add_argument("--exclude", action="append", default=[],
                    help="额外排除的标题正则（可重复）")
    ap.add_argument("--include-children", action="store_true",
                    help="包含子代理 session（opencode 子会话 / agy 子对话）")
    ap.add_argument("--db", default=default_db_path(), help="opencode 数据库路径")
    ap.add_argument("--agy-dir", default=default_agy_dir(),
                    help="agy 数据目录（含 conversation_summaries.db 与 brain/）")
    args = ap.parse_args()

    start, end = resolve_range(args.date, args.since, args.until)
    label, cross_day = range_label(start, end)
    fmt_time = make_fmt_time(cross_day)

    opencode_ok = os.path.isfile(args.db)
    agy_db = os.path.join(args.agy_dir, "conversation_summaries.db")
    agy_ok = os.path.isfile(agy_db)
    sources = []
    if args.source == "all":
        if not opencode_ok and not agy_ok:
            die(f"opencode 与 agy 数据库都不存在：{args.db} / {agy_db}")
        if not opencode_ok:
            print(f"note: opencode database not found: {args.db} — 仅处理 agy 会话",
                  file=sys.stderr)
        elif not agy_ok:
            print(f"note: agy database not found: {agy_db} — 仅处理 opencode 会话",
                  file=sys.stderr)
        else:
            sources = ["agy", "opencode"]
        if not sources:
            sources = ["agy" if agy_ok else "opencode"]
    elif args.source == "opencode":
        if not opencode_ok:
            die(f"database not found: {args.db}")
        sources = ["opencode"]
    else:
        if not agy_ok:
            die(f"agy database not found: {agy_db}")
        sources = ["agy"]

    dirs = [normalize_dir(p) for p in args.dir or [os.getcwd()]]
    exclude_re = re.compile("|".join([DEFAULT_EXCLUDE] + args.exclude))

    results = []
    excluded = []
    soft_links = {}
    if "agy" in sources:
        agy_results, agy_excluded, soft_links = collect_agy(
            args.agy_dir, args, dirs, exclude_re, start, end)
        results.extend(agy_results)
        excluded.extend(agy_excluded)
    if "opencode" in sources:
        oc_results, oc_excluded = collect_opencode(
            args.db, args, dirs, exclude_re, start, end)
        results.extend(oc_results)
        excluded.extend(oc_excluded)

    results.sort(key=lambda sess: sess["entries"][0][0])
    counts = {src: sum(1 for s in results if s["source"] == src)
              for src in ("agy", "opencode") if src in sources}

    lines = [f"# sessions · {label}", ""]
    lines.append(f"目录范围：{'全部目录' if args.all_dirs else '、'.join(dirs) + '（含子目录）'}")
    lines.append(f"会话：{len(results)} 个（" + " / ".join(
        f"{src} {counts[src]}" for src in ("agy", "opencode") if src in sources) + "）")
    if excluded:
        lines.append(f"已排除标题匹配 /{exclude_re.pattern}/ 的会话：{'、'.join(excluded)}")
    lines.append("")

    if not results:
        lines.append("（时间范围内没有可用的 session 正文）")
        print("\n".join(lines))
        return

    def emit(sess, level):
        h = "#" * level
        first, last = sess["entries"][0][0], sess["entries"][-1][0]
        lines.append(f"{h} {fmt_time(first)}–{fmt_time(last)} [{sess['source']}] {sess['title']}")
        lines.append(f"`{sess['id']}`")
        lines.append(f"目录：`{sess['dir']}`")
        if sess["source"] == "opencode" and sess["id"] in soft_links:
            lines.append(f"关联 agy 会话：{'、'.join(soft_links[sess['id']])}")
        lines.append("")
        for tc, role, text in sess["entries"]:
            lines.append(f"[{fmt_time(tc)}] {'用户' if role == 'user' else '助手'}")
            lines.append(text)
            lines.append("")

    if args.all_dirs:
        by_dir = {}
        for sess in results:
            by_dir.setdefault(sess["dir"], []).append(sess)
        for directory in sorted(by_dir):
            lines.append(f"## {directory}")
            lines.append("")
            for sess in by_dir[directory]:
                emit(sess, 3)
    else:
        for sess in results:
            emit(sess, 2)

    print("\n".join(lines))


if __name__ == "__main__":
    main()
