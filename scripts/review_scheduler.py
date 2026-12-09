#!/usr/bin/env python3
"""Generate spaced-repetition review schedules (Ebbinghaus), with exam countdown mode
and Markdown / JSON / iCalendar output.

Usage:
    python review_scheduler.py --topic "实变函数" 
    python review_scheduler.py --topic "实变函数" --topic "泛函分析" --start-date 2026-12-10
    python review_scheduler.py --topic "实变函数" --exam-date 2027-01-15
    python review_scheduler.py --topics-file topics.txt --intervals 1,3,7,14,30 --format json
    python review_scheduler.py --topic "实变函数" --format ics --reminder 30 --output review.ics
"""

import argparse
import json
import sys
import uuid
from datetime import date, datetime, timedelta

DEFAULT_INTERVALS = [1, 2, 4, 7, 15, 30]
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
        raise argparse.ArgumentTypeError(
            "间隔格式无效: {!r}，应为逗号分隔的整数，如 1,2,4,7,15,30".format(value)
        )
    if not intervals or intervals[0] < 1:
        raise argparse.ArgumentTypeError("间隔必须为大于等于 1 的正整数")
    return intervals


def build_schedule(topics, start_date, intervals, exam_date=None):
    """Forward mode: one session per interval after first study.
    Exam mode: intervals mean days before the exam, scheduled back-to-front,
    sessions on or before the start date are dropped."""
    schedule = []
    for topic in topics:
        sessions = []
        if exam_date:
            for days_before in sorted(intervals, reverse=True):
                day = exam_date - timedelta(days=days_before)
                if day <= start_date or day >= exam_date:
                    continue
                sessions.append(
                    {
                        "round": len(sessions) + 1,
                        "interval_days": days_before,
                        "date": day,
                    }
                )
        else:
            for i, interval in enumerate(intervals):
                sessions.append(
                    {
                        "round": i + 1,
                        "interval_days": interval,
                        "date": start_date + timedelta(days=interval),
                    }
                )
        schedule.append({"name": topic, "first_study": start_date, "sessions": sessions})
    return schedule


def build_daily_plan(schedule):
    days = {}
    for topic in schedule:
        for session in topic["sessions"]:
            days.setdefault(session["date"], []).append(
                {"topic": topic["name"], "round": session["round"]}
            )
    return [
        {"date": day, "weekday": WEEKDAYS[day.weekday()], "tasks": tasks}
        for day, tasks in sorted(days.items())
    ]


def render_markdown(schedule, daily_plan, start_date, intervals, exam_date=None):
    lines = [
        "# 复习计划（{}）".format("考前冲刺倒排" if exam_date else "艾宾浩斯遗忘曲线"),
        "",
        "- 首次学习日期：{}（{}）".format(
            start_date.isoformat(), WEEKDAYS[start_date.weekday()]
        ),
    ]
    if exam_date:
        lines.append("- 考试日期：{}（{}）".format(
            exam_date.isoformat(), WEEKDAYS[exam_date.weekday()]
        ))
        lines.append("- 复习节点（考前天数）：{}".format(", ".join(map(str, intervals))))
    else:
        lines.append("- 复习间隔（天）：{}".format(", ".join(map(str, intervals))))
    lines += ["- 主题数：{}".format(len(schedule)), "", "## 按主题查看", ""]
    offset_header = "距考试" if exam_date else "距首次学习"
    for topic in schedule:
        if not topic["sessions"]:
            lines += ["### {}".format(topic["name"]), "", "考试日期过近，无可安排的复习节点。", ""]
            continue
        lines += [
            "### {}".format(topic["name"]),
            "",
            "| 复习轮次 | {} | 日期 | 星期 |".format(offset_header),
            "| --- | --- | --- | --- |",
        ]
        for s in topic["sessions"]:
            offset = "考前 {} 天".format(s["interval_days"]) if exam_date else "+{} 天".format(s["interval_days"])
            lines.append(
                "| 第 {} 次 | {} | {} | {} |".format(
                    s["round"],
                    offset,
                    s["date"].isoformat(),
                    WEEKDAYS[s["date"].weekday()],
                )
            )
        lines.append("")
    lines += [
        "## 按日期查看（每日打卡清单）",
        "",
        "| 日期 | 星期 | 复习任务 |",
        "| --- | --- | --- |",
    ]
    for day in daily_plan:
        tasks = "；".join(
            "{}（第 {} 次）".format(t["topic"], t["round"]) for t in day["tasks"]
        )
        lines.append(
            "| {} | {} | {} |".format(day["date"].isoformat(), day["weekday"], tasks)
        )
    lines.append("")
    return "\n".join(lines)


def render_json(schedule, daily_plan, start_date, intervals, exam_date=None):
    def default(obj):
        if isinstance(obj, date):
            return obj.isoformat()
        raise TypeError(type(obj).__name__)

    payload = {
        "mode": "exam" if exam_date else "forward",
        "start_date": start_date,
        "exam_date": exam_date,
        "intervals": intervals,
        "topics": schedule,
        "daily_plan": daily_plan,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, default=default)


def ics_escape(text):
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def render_ics(schedule, hour=9, reminder=30):
    """Floating local-time events, one hour each, optional display alarm."""
    now = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//study-assistant//review-scheduler//CN",
        "CALSCALE:GREGORIAN",
    ]
    for topic in schedule:
        for s in topic["sessions"]:
            start = datetime(
                s["date"].year, s["date"].month, s["date"].day, hour, 0, 0
            )
            end = start + timedelta(hours=1)
            uid = uuid.uuid5(
                uuid.NAMESPACE_URL,
                "study-assistant/{}/{}".format(topic["name"], s["date"].isoformat()),
            ).hex + "@study-assistant"
            lines += [
                "BEGIN:VEVENT",
                "UID:" + uid,
                "DTSTAMP:" + now,
                "DTSTART:" + start.strftime("%Y%m%dT%H%M%S"),
                "DTEND:" + end.strftime("%Y%m%dT%H%M%S"),
                "SUMMARY:" + ics_escape("复习：{}（第 {} 次）".format(topic["name"], s["round"])),
                "DESCRIPTION:" + ics_escape(
                    "主题：{}，第 {} 次复习。先自测回忆，再翻看笔记；回忆困难则明天重复习本轮。".format(
                        topic["name"], s["round"]
                    )
                ),
            ]
            if reminder > 0:
                lines += [
                    "BEGIN:VALARM",
                    "TRIGGER:-PT{}M".format(reminder),
                    "ACTION:DISPLAY",
                    "DESCRIPTION:" + ics_escape("复习提醒"),
                    "END:VALARM",
                ]
            lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def main():
    parser = argparse.ArgumentParser(
        description="基于艾宾浩斯遗忘曲线生成复习计划，支持考前倒排与日历导出"
    )
    parser.add_argument("--topic", action="append", default=[], help="学习主题，可多次指定")
    parser.add_argument("--topics-file", help="主题列表文件，每行一个主题（UTF-8）")
    parser.add_argument(
        "--start-date",
        type=parse_date,
        default=date.today(),
        help="首次学习日期，YYYY-MM-DD，默认今天",
    )
    parser.add_argument(
        "--exam-date",
        type=parse_date,
        help="考试日期，启用考前倒排模式，此时 --intervals 表示考前天数",
    )
    parser.add_argument(
        "--intervals",
        type=parse_intervals,
        default=DEFAULT_INTERVALS,
        help="正排为复习间隔（天），倒排为考前天数，逗号分隔，默认 1,2,4,7,15,30",
    )
    parser.add_argument(
        "--format",
        choices=["markdown", "json", "ics"],
        default="markdown",
        help="输出格式，默认 markdown；ics 为日历文件",
    )
    parser.add_argument(
        "--hour", type=int, choices=range(0, 24), default=9, metavar="0-23",
        help="ics 复习事件的开始小时，默认 9 点",
    )
    parser.add_argument(
        "--reminder", type=int, default=30, help="ics 提前提醒分钟数，0 为不提醒，默认 30"
    )
    parser.add_argument("--output", help="输出文件路径，默认打印到标准输出")
    args = parser.parse_args()

    topics = list(args.topic)
    if args.topics_file:
        with open(args.topics_file, encoding="utf-8") as f:
            topics += [line.strip() for line in f if line.strip()]
    if not topics:
        parser.error("请至少提供一个主题（--topic 或 --topics-file）")
    if args.exam_date and args.exam_date <= args.start_date:
        parser.error("考试日期必须晚于首次学习日期")

    schedule = build_schedule(topics, args.start_date, args.intervals, args.exam_date)
    daily_plan = build_daily_plan(schedule)

    for topic in schedule:
        if not topic["sessions"]:
            print(
                "警告：主题「{}」在考试前无可安排的复习节点".format(topic["name"]),
                file=sys.stderr,
            )

    if args.format == "json":
        content = render_json(schedule, daily_plan, args.start_date, args.intervals, args.exam_date)
    elif args.format == "ics":
        content = render_ics(schedule, args.hour, args.reminder)
    else:
        content = render_markdown(schedule, daily_plan, args.start_date, args.intervals, args.exam_date)

    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as f:
            f.write(content if content.endswith("\n") else content + "\n")
        print("已写入 {}".format(args.output))
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(content)


if __name__ == "__main__":
    main()
