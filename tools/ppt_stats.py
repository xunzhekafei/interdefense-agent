# -*- coding: utf-8 -*-
"""查看 PPT 生成功能的使用记录。

    python tools/ppt_stats.py
    python tools/ppt_stats.py --since 2026-12-15
    python tools/ppt_stats.py --csv trials/ppt_events.csv

数据来自 interviews.sqlite3 里的 ppt_events 表（只记谁、何时、做了什么、
多少页，不存讲稿和大纲正文）。默认排除管理员账号 admin，避免内部测试把人头算进去；
需要看全部时加 --include-admin。
"""
import argparse
import csv
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_events(db_path: Path, since: str) -> list[dict]:
    if not db_path.is_file():
        raise SystemExit(f"找不到数据库：{db_path}")
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ppt_events'").fetchone()
    if not exists:
        db.close()
        raise SystemExit("还没有 ppt_events 表：请先把服务器更新到记录 PPT 使用的版本")
    query = ("SELECT id, owner, created_at, action, theme, pages, title, source, "
             "chars, bytes_size FROM ppt_events")
    params: list = []
    if since:
        query += " WHERE created_at >= ?"
        params.append(since)
    query += " ORDER BY id"
    rows = [dict(row) for row in db.execute(query, params)]
    db.close()
    return rows


def _channels(db_path: Path) -> dict:
    path = db_path.with_name("participants.sqlite3")
    if not path.is_file():
        return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    result = {}
    for row in db.execute("SELECT id, channel, label FROM participants"):
        if row["channel"] or row["label"]:
            result[f"guest:{row['id']}"] = row["channel"] or row["label"]
    db.close()
    return result


def _admin_users() -> set:
    raw = os.environ.get("ADMIN_USERS", "admin")
    return {item.strip() for item in raw.split(",") if item.strip()} | {"admin"}


def summarize(events: list[dict], channels: dict, include_admin: bool) -> str:
    admins = set() if include_admin else _admin_users()
    if admins:
        events = [event for event in events if event["owner"] not in admins]
    if not events:
        return "暂无 PPT 使用记录。\n"

    by_action: dict[str, list[dict]] = defaultdict(list)
    for event in events:
        by_action[event["action"]].append(event)

    def owners(action=None):
        return {event["owner"] for event in events
                if event["owner"] and (action is None or event["action"] == action)}

    builders = owners("build")
    outliners = owners("outline")
    any_users = owners()
    only_outline = outliners - builders
    lines = [
        "PPT 使用统计",
        "",
        f"- 使用过 PPT 功能的人数：{len(any_users)} 人",
        f"  - 生成过成品 PPT（build）：{len(builders)} 人 / {len(by_action['build'])} 份",
        f"  - 只生成过大纲（outline）：{len(only_outline)} 人",
        f"  - 生成过大纲的次数：{len(by_action['outline'])} 次（其中模型 "
        f"{sum(1 for e in by_action['outline'] if e['source'] == 'model')} 次 / 规则 "
        f"{sum(1 for e in by_action['outline'] if e['source'] == 'rules')} 次）",
        f"  - 预览次数：{len(by_action['preview'])} 次",
        f"  - 配图提示词：{len(by_action['image_prompt'])} 次；"
        f"AI 生成配图：{len(by_action['image'])} 张（{len(owners('image'))} 人）；"
        f"上传配图：{len(by_action['image_upload'])} 张",
    ]
    if not include_admin:
        excluded = len(_admin_users())
        lines.append(f"  （已排除管理员账号：{', '.join(sorted(_admin_users()))}；"
                     f"共 {excluded} 个）")
    lines.append("")

    daily = defaultdict(lambda: {"users": set(), "outline": 0, "preview": 0,
                                 "build": 0, "image": 0})
    for event in events:
        day = event["created_at"][:10]
        daily[day]["users"].add(event["owner"])
        key = event["action"]
        if key in ("outline", "preview", "build", "image"):
            daily[day][key] += 1
    lines += ["按天：", "日期\t使用人数\t大纲\t预览\t成品\t配图", ""]
    for day in sorted(daily):
        row = daily[day]
        lines.append(f"{day}\t{len(row['users'])}\t{row['outline']}\t"
                     f"{row['preview']}\t{row['build']}\t{row['image']}")
    lines.append("")

    channel_stats = defaultdict(lambda: {"users": set(), "build": 0})
    for event in events:
        channel = channels.get(event["owner"], "其他/账号") or "其他/账号"
        channel_stats[channel]["users"].add(event["owner"])
        if event["action"] == "build":
            channel_stats[channel]["build"] += 1
    lines += ["按渠道：", "渠道\t使用人数\t成品份数", ""]
    for channel, row in sorted(channel_stats.items()):
        lines.append(f"{channel}\t{len(row['users'])}\t{row['build']}")
    lines.append("")

    builds = [e for e in events if e["action"] == "build"]
    if builds:
        themes = Counter(e["theme"] or "未记录" for e in builds)
        pages = [e["pages"] for e in builds if e["pages"]]
        lines += ["成品概况：",
                  "- 主题：" + "、".join(f"{name} {count} 份" for name, count in themes.most_common()),
                  f"- 页数：平均 {sum(pages) / len(pages):.1f} 页"
                  if pages else "- 页数：未记录", ""]

    lines += ["最近 10 条记录："]
    for event in events[-10:][::-1]:
        channel = channels.get(event["owner"], "")
        who = event["owner"] or "（本地/未登录）"
        if channel:
            who += f"[{channel}]"
        lines.append(f"{event['created_at']}  {who}  {event['action']}  "
                     f"{event['pages']}页  {event['theme']}  {event['title'][:30]}")
    return "\n".join(lines) + "\n"


def write_csv(events: list[dict], path: Path, channels: dict, include_admin: bool) -> None:
    admins = set() if include_admin else _admin_users()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "时间", "owner", "渠道", "动作", "主题", "页数",
                         "标题", "来源", "输入字数", "文件字节"])
        for event in events:
            if event["owner"] in admins:
                continue
            writer.writerow([
                event["id"], event["created_at"], event["owner"] or "-",
                channels.get(event["owner"], ""), event["action"], event["theme"],
                event["pages"], event["title"], event["source"], event["chars"],
                event["bytes_size"],
            ])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="查看 PPT 生成使用记录")
    parser.add_argument("--db", default=str(ROOT / ".web-data" / "interviews.sqlite3"))
    parser.add_argument("--since", default="", help="只统计该日期之后，例如 2026-12-15")
    parser.add_argument("--include-admin", action="store_true",
                        help="把 admin 账号的记录也统计进去")
    parser.add_argument("--csv", default="", help="同时把明细导出为 CSV")
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    events = _load_events(db_path, args.since)
    channels = _channels(db_path)
    print(summarize(events, channels, args.include_admin))
    if args.csv:
        write_csv(events, Path(args.csv), channels, args.include_admin)
        print(f"明细已导出：{args.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
