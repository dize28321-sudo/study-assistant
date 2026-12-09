#!/usr/bin/env python3
"""Track review check-ins and a mistake notebook with a local JSON store.

Data file defaults to ~/.study-assistant/tracker.json, override with --data-file.
Only Python standard library is required.

Usage:
    python study_tracker.py add --topic "实变函数" --start-date 2026-12-09
    python study_tracker.py list
    python study_tracker.py today
    python study_tracker.py checkin --topic "实变函数" --quality 4
    python study_tracker.py mistake add --topic "实变函数" --question "题干" --analysis "错因"
    python study_tracker.py mistake list
    python study_tracker.py mistake resolve --id 1
"""

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

DEFAULT_INTERVALS = [1, 2, 4, 7, 15, 30]
DEFAULT_DATA_FILE = Path.home() / ".study-assistant" / "tracker.json"
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            "日期格式无效: {!r}，应为 YYYY-MM-DD".format(value)
        )


def parse_intervals(value):
    try:
        intervals = sorted({int(x.strip()) for x in value.split(",") if x.strip()})
    except ValueError:
        raise argparse.ArgumentTypeError("间隔格式无效，应为逗号分隔的整数，如 1,2,4,7,15,30")
    if not intervals or intervals[0] < 1:
        raise argparse.ArgumentTypeError("间隔必须为大于等于 1 的正整数")
    return intervals


def fmt_date(d):
    return "{}（{}）".format(d.isoformat(), WEEKDAYS[d.weekday()])


def load_data(path):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"version": 1, "topics": {}, "mistakes": []}


def save_data(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def open_mistakes(data, topic=None):
    return [
        m for m in data["mistakes"]
        if not m["resolved"] and (topic is None or m["topic"] == topic)
    ]


def next_review(topic):
    """Next pending round based on actual check-ins.
    A check-in with quality <= 2 does not advance the round and forces
    a 1-day gap so the same round is repeated the next day."""
    intervals = topic["intervals"]
    checkins = topic["checkins"]
    passed = sum(1 for c in checkins if c["quality"] >= 3)
    if passed >= len(intervals):
        return None
    if checkins:
        last = checkins[-1]
        base = datetime.strptime(last["date"], "%Y-%m-%d").date()
        gap = 1 if last["quality"] <= 2 else intervals[passed]
    else:
        base = datetime.strptime(topic["start_date"], "%Y-%m-%d").date()
        gap = intervals[0]
    return {"round": passed + 1, "due": base + timedelta(days=gap)}


def cmd_add(args, data):
    for name in args.topic:
        if name in data["topics"]:
            print("主题「{}」已存在，跳过".format(name))
            continue
        data["topics"][name] = {
            "start_date": args.start_date.isoformat(),
            "intervals": args.intervals,
            "checkins": [],
        }
        nr = next_review(data["topics"][name])
        print("已添加「{}」：首次复习 {}（第 1 次，共 {} 轮）".format(
            name, fmt_date(nr["due"]), len(args.intervals)
        ))


def cmd_list(args, data):
    if not data["topics"]:
        print("还没有跟踪任何主题，先用 add 添加。")
        return
    for name, topic in data["topics"].items():
        passed = sum(1 for c in topic["checkins"] if c["quality"] >= 3)
        total = len(topic["intervals"])
        nr = next_review(topic)
        pending = len(open_mistakes(data, name))
        progress = "{}/{} 轮".format(passed, total)
        if nr is None:
            line = "「{}」{}，计划已完成".format(name, progress)
        else:
            line = "「{}」{}，下次复习：{}（第 {} 次）".format(
                name, progress, fmt_date(nr["due"]), nr["round"]
            )
        if pending:
            line += "，未掌握错题 {} 道".format(pending)
        print(line)


def cmd_today(args, data):
    due_items = []
    upcoming = []
    for name, topic in data["topics"].items():
        nr = next_review(topic)
        if nr is None:
            continue
        entry = (nr["due"], name, nr["round"])
        if nr["due"] <= args.date:
            due_items.append(entry)
        else:
            upcoming.append(entry)
    if due_items:
        print("== {} 待复习 ==".format(fmt_date(args.date)))
        for due, name, round_no in sorted(due_items):
            overdue = (args.date - due).days
            mark = "（逾期 {} 天）".format(overdue) if overdue > 0 else ""
            pending = len(open_mistakes(data, name))
            extra = "，另有 {} 道错题待重练".format(pending) if pending else ""
            print("- {}：第 {} 次复习{}{}".format(name, round_no, mark, extra))
    else:
        print("{} 没有到期的复习任务。".format(fmt_date(args.date)))
    if upcoming:
        print("\n== 后续安排 ==")
        for due, name, round_no in sorted(upcoming):
            print("- {}：{}（第 {} 次）".format(fmt_date(due), name, round_no))


def cmd_checkin(args, data):
    topic = data["topics"].get(args.topic)
    if topic is None:
        print("主题「{}」不存在，先用 add 添加。".format(args.topic))
        sys.exit(1)
    if next_review(topic) is None:
        print("「{}」的复习计划已全部完成。".format(args.topic))
        return
    topic["checkins"].append({"date": args.date.isoformat(), "quality": args.quality})
    nr = next_review(topic)
    if args.quality <= 2:
        print("已打卡（质量 {}）：记忆不牢，本轮不通过。".format(args.quality))
    else:
        print("已打卡（质量 {}）：本轮通过。".format(args.quality))
    if nr is None:
        print("「{}」全部复习轮次已完成，恭喜！".format(args.topic))
    else:
        print("下次复习：{}（第 {} 次）".format(fmt_date(nr["due"]), nr["round"]))
    pending = len(open_mistakes(data, args.topic))
    if pending:
        print("提醒：该主题还有 {} 道错题未掌握，建议重练。".format(pending))


def cmd_mistake_add(args, data):
    new_id = max([m["id"] for m in data["mistakes"]], default=0) + 1
    data["mistakes"].append({
        "id": new_id,
        "topic": args.topic,
        "question": args.question,
        "analysis": args.analysis or "",
        "created": date.today().isoformat(),
        "resolved": False,
    })
    print("已登记错题 #{}（主题：{}）".format(new_id, args.topic))
    if args.topic not in data["topics"]:
        print("提示：主题「{}」尚未加入复习跟踪，可用 add 添加。".format(args.topic))


def cmd_mistake_list(args, data):
    mistakes = data["mistakes"]
    if args.topic:
        mistakes = [m for m in mistakes if m["topic"] == args.topic]
    if not args.all:
        mistakes = [m for m in mistakes if not m["resolved"]]
    if not mistakes:
        print("没有符合条件的错题。")
        return
    for m in mistakes:
        status = "已掌握" if m["resolved"] else "待重练"
        print("#{} [{}]（{}，{}）".format(m["id"], m["topic"], status, m["created"]))
        print("  题目：{}".format(m["question"]))
        if m["analysis"]:
            print("  错因：{}".format(m["analysis"]))


def cmd_mistake_resolve(args, data):
    for m in data["mistakes"]:
        if m["id"] == args.id:
            if m["resolved"]:
                print("错题 #{} 之前已标记为掌握。".format(args.id))
            else:
                m["resolved"] = True
                m["resolved_date"] = date.today().isoformat()
                print("错题 #{} 已标记为掌握。".format(args.id))
            return
    print("找不到错题 #{}。".format(args.id))
    sys.exit(1)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="复习打卡与错题本（本地 JSON 持久化）")
    parser.add_argument("--data-file", type=Path, default=DEFAULT_DATA_FILE,
                        help="数据文件路径，默认 ~/.study-assistant/tracker.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add", help="添加主题到复习跟踪")
    p.add_argument("--topic", action="append", required=True, help="主题名，可多次指定")
    p.add_argument("--start-date", type=parse_date, default=date.today(), help="首次学习日期")
    p.add_argument("--intervals", type=parse_intervals, default=DEFAULT_INTERVALS, help="复习间隔")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="查看所有主题进度")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("today", help="查看今日待复习任务")
    p.add_argument("--date", type=parse_date, default=date.today(), help="查询日期，默认今天")
    p.set_defaults(func=cmd_today)

    p = sub.add_parser("checkin", help="复习打卡")
    p.add_argument("--topic", required=True, help="主题名")
    p.add_argument("--quality", type=int, choices=[1, 2, 3, 4, 5], default=4,
                   help="回忆质量 1-5，默认 4；<=2 时本轮不通过，明天重复习")
    p.add_argument("--date", type=parse_date, default=date.today(), help="打卡日期，默认今天")
    p.set_defaults(func=cmd_checkin)

    p_mistake = sub.add_parser("mistake", help="错题本")
    sub_m = p_mistake.add_subparsers(dest="subcommand", required=True)

    p = sub_m.add_parser("add", help="登记错题")
    p.add_argument("--topic", required=True, help="所属主题")
    p.add_argument("--question", required=True, help="题目或题干摘要")
    p.add_argument("--analysis", help="错因与解析")
    p.set_defaults(func=cmd_mistake_add)

    p = sub_m.add_parser("list", help="列出错题")
    p.add_argument("--topic", help="按主题过滤")
    p.add_argument("--all", action="store_true", help="包含已掌握的错题")
    p.set_defaults(func=cmd_mistake_list)

    p = sub_m.add_parser("resolve", help="标记错题已掌握")
    p.add_argument("--id", type=int, required=True, help="错题编号")
    p.set_defaults(func=cmd_mistake_resolve)

    args = parser.parse_args()
    data = load_data(args.data_file)
    args.func(args, data)
    save_data(args.data_file, data)


if __name__ == "__main__":
    main()
