#!/usr/bin/env python3
"""
todo — a minimal, beautiful CLI task manager backed by SQLite.

Usage:
  todo add "Buy groceries" --priority high --due 2024-12-31 --tag shopping
  todo list
  todo list --priority high
  todo list --tag work
  todo done 3
  todo delete 3
  todo edit 3 --task "Buy organic groceries" --due 2024-12-30
  todo clear done
  todo stats
"""

import argparse
import sqlite3
import os
import sys
from datetime import datetime, date
from pathlib import Path


# ── Config ─────────────────────────────────────────────────────────────────────

DB_PATH = Path.home() / ".todo.db"

PRIORITIES = {"low": 1, "medium": 2, "high": 3, "urgent": 4}
PRIORITY_ORDER = {v: k for k, v in PRIORITIES.items()}

# ANSI colors
class C:
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    BLUE   = "\033[94m"
    MAGENTA= "\033[95m"
    CYAN   = "\033[96m"
    WHITE  = "\033[97m"
    GRAY   = "\033[90m"

PRIORITY_COLOR = {
    "low":    C.GRAY,
    "medium": C.CYAN,
    "high":   C.YELLOW,
    "urgent": C.RED,
}

PRIORITY_ICON = {
    "low": "○", "medium": "◎", "high": "●", "urgent": "⬤"
}


# ── Database ───────────────────────────────────────────────────────────────────

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                task        TEXT    NOT NULL,
                priority    INTEGER NOT NULL DEFAULT 2,
                tag         TEXT,
                due_date    TEXT,
                done        INTEGER NOT NULL DEFAULT 0,
                created_at  TEXT    NOT NULL,
                done_at     TEXT
            )
        """)

def row_to_dict(row) -> dict:
    return dict(row)


# ── Commands ───────────────────────────────────────────────────────────────────

def cmd_add(args):
    priority_num = PRIORITIES.get(args.priority, 2)
    due = None
    if args.due:
        try:
            due = datetime.strptime(args.due, "%Y-%m-%d").date().isoformat()
        except ValueError:
            die(f"Invalid date format: '{args.due}'. Use YYYY-MM-DD.")

    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (task, priority, tag, due_date, created_at) VALUES (?,?,?,?,?)",
            (args.task, priority_num, args.tag, due, datetime.now().isoformat())
        )
        task_id = cur.lastrowid

    p = args.priority
    icon = PRIORITY_ICON[p]
    color = PRIORITY_COLOR[p]
    print(f"\n  {C.GREEN}✓{C.RESET} Task added  {C.DIM}#{task_id}{C.RESET}")
    print(f"  {color}{icon} {args.task}{C.RESET}")
    if due:
        print(f"  {C.GRAY}due {due}{C.RESET}")
    print()


def cmd_list(args):
    conditions = ["1=1"]
    params = []

    if not args.all:
        conditions.append("done = 0")

    if args.priority:
        p = PRIORITIES.get(args.priority)
        if p is None:
            die(f"Unknown priority: {args.priority}")
        conditions.append("priority = ?")
        params.append(p)

    if args.tag:
        conditions.append("tag = ?")
        params.append(args.tag)

    where = " AND ".join(conditions)
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM tasks WHERE {where} ORDER BY done ASC, priority DESC, id ASC",
            params
        ).fetchall()

    if not rows:
        print(f"\n  {C.GRAY}No tasks found.{C.RESET}\n")
        return

    today = date.today().isoformat()
    print()
    for row in rows:
        t = row_to_dict(row)
        _print_task(t, today)
    print()


def _print_task(t: dict, today: str):
    done = t["done"]
    priority_name = PRIORITY_ORDER.get(t["priority"], "medium")
    color = PRIORITY_COLOR[priority_name]
    icon  = PRIORITY_ICON[priority_name]

    # Status
    if done:
        status = f"{C.GREEN}✓{C.RESET}"
        task_text = f"{C.DIM}{t['task']}{C.RESET}"
    else:
        status = f"{color}{icon}{C.RESET}"
        task_text = f"{C.WHITE}{t['task']}{C.RESET}"

    id_str = f"{C.GRAY}#{t['id']:<4}{C.RESET}"

    # Due date
    due_str = ""
    if t["due_date"] and not done:
        if t["due_date"] < today:
            due_str = f"  {C.RED}overdue {t['due_date']}{C.RESET}"
        elif t["due_date"] == today:
            due_str = f"  {C.YELLOW}due today{C.RESET}"
        else:
            due_str = f"  {C.GRAY}due {t['due_date']}{C.RESET}"

    # Tag
    tag_str = f"  {C.MAGENTA}#{t['tag']}{C.RESET}" if t["tag"] else ""

    print(f"  {id_str} {status}  {task_text}{due_str}{tag_str}")


def cmd_done(args):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (args.id,)).fetchone()
        if not row:
            die(f"No task with id #{args.id}")
        if row["done"]:
            print(f"\n  {C.GRAY}Task #{args.id} already done.{C.RESET}\n")
            return
        conn.execute(
            "UPDATE tasks SET done = 1, done_at = ? WHERE id = ?",
            (datetime.now().isoformat(), args.id)
        )
    print(f"\n  {C.GREEN}✓{C.RESET} Done: {C.DIM}{row['task']}{C.RESET}\n")


def cmd_delete(args):
    with get_connection() as conn:
        row = conn.execute("SELECT task FROM tasks WHERE id = ?", (args.id,)).fetchone()
        if not row:
            die(f"No task with id #{args.id}")
        conn.execute("DELETE FROM tasks WHERE id = ?", (args.id,))
    print(f"\n  {C.RED}✕{C.RESET} Deleted #{args.id}: {C.DIM}{row['task']}{C.RESET}\n")


def cmd_edit(args):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (args.id,)).fetchone()
        if not row:
            die(f"No task with id #{args.id}")

        updates, params = [], []
        if args.task:
            updates.append("task = ?"); params.append(args.task)
        if args.priority:
            p = PRIORITIES.get(args.priority)
            if p is None: die(f"Unknown priority: {args.priority}")
            updates.append("priority = ?"); params.append(p)
        if args.due:
            try:
                due = datetime.strptime(args.due, "%Y-%m-%d").date().isoformat()
            except ValueError:
                die(f"Invalid date format: '{args.due}'. Use YYYY-MM-DD.")
            updates.append("due_date = ?"); params.append(due)
        if args.tag:
            updates.append("tag = ?"); params.append(args.tag)

        if not updates:
            print(f"\n  {C.GRAY}Nothing to update.{C.RESET}\n")
            return

        params.append(args.id)
        conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)

    print(f"\n  {C.CYAN}↻{C.RESET} Task #{args.id} updated.\n")


def cmd_clear(args):
    with get_connection() as conn:
        count = conn.execute("SELECT COUNT(*) FROM tasks WHERE done = 1").fetchone()[0]
        if count == 0:
            print(f"\n  {C.GRAY}No completed tasks to clear.{C.RESET}\n")
            return
        conn.execute("DELETE FROM tasks WHERE done = 1")
    print(f"\n  {C.GREEN}✓{C.RESET} Cleared {count} completed task{'s' if count > 1 else ''}.\n")


def cmd_stats(args):
    with get_connection() as conn:
        total  = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        done   = conn.execute("SELECT COUNT(*) FROM tasks WHERE done = 1").fetchone()[0]
        pending= total - done
        urgent = conn.execute("SELECT COUNT(*) FROM tasks WHERE priority = 4 AND done = 0").fetchone()[0]
        overdue= conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE done = 0 AND due_date < ?",
            (date.today().isoformat(),)
        ).fetchone()[0]
        tags   = conn.execute(
            "SELECT tag, COUNT(*) as n FROM tasks WHERE tag IS NOT NULL AND done = 0 GROUP BY tag ORDER BY n DESC LIMIT 5"
        ).fetchall()

    pct = int(done / total * 100) if total else 0
    bar_filled = int(pct / 5)
    bar = f"{C.GREEN}{'█' * bar_filled}{C.GRAY}{'░' * (20 - bar_filled)}{C.RESET}"

    print(f"\n  {C.BOLD}Task Stats{C.RESET}\n")
    print(f"  {bar}  {pct}%")
    print(f"\n  {C.WHITE}{done}{C.RESET} done  ·  {C.CYAN}{pending}{C.RESET} pending  ·  {C.GRAY}{total}{C.RESET} total")
    if urgent:  print(f"  {C.RED}{urgent} urgent{C.RESET} task{'s' if urgent > 1 else ''}")
    if overdue: print(f"  {C.RED}{overdue} overdue{C.RESET} task{'s' if overdue > 1 else ''}")
    if tags:
        tag_str = "  ".join([f"{C.MAGENTA}#{r['tag']}{C.RESET} ({r['n']})" for r in tags])
        print(f"\n  Tags: {tag_str}")
    print()


# ── Helpers ────────────────────────────────────────────────────────────────────

def die(msg: str):
    print(f"\n  {C.RED}Error:{C.RESET} {msg}\n", file=sys.stderr)
    sys.exit(1)


# ── CLI ────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="todo",
        description="A minimal CLI task manager",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Add a new task")
    p_add.add_argument("task", help="Task description")
    p_add.add_argument("--priority", "-p", choices=PRIORITIES.keys(), default="medium")
    p_add.add_argument("--due", "-d", help="Due date (YYYY-MM-DD)")
    p_add.add_argument("--tag", "-t", help="Tag/category")

    # list
    p_list = sub.add_parser("list", aliases=["ls"], help="List tasks")
    p_list.add_argument("--priority", "-p", choices=PRIORITIES.keys())
    p_list.add_argument("--tag", "-t")
    p_list.add_argument("--all", "-a", action="store_true", help="Include done tasks")

    # done
    p_done = sub.add_parser("done", help="Mark task as done")
    p_done.add_argument("id", type=int)

    # delete
    p_del = sub.add_parser("delete", aliases=["rm"], help="Delete a task")
    p_del.add_argument("id", type=int)

    # edit
    p_edit = sub.add_parser("edit", help="Edit a task")
    p_edit.add_argument("id", type=int)
    p_edit.add_argument("--task", "-n")
    p_edit.add_argument("--priority", "-p", choices=PRIORITIES.keys())
    p_edit.add_argument("--due", "-d")
    p_edit.add_argument("--tag", "-t")

    # clear done
    p_clear = sub.add_parser("clear", help="Clear completed tasks")
    p_clear.add_argument("what", choices=["done"], nargs="?", default="done")

    # stats
    sub.add_parser("stats", help="Show statistics")

    return parser


def main():
    init_db()
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "add":    cmd_add,
        "list":   cmd_list,
        "ls":     cmd_list,
        "done":   cmd_done,
        "delete": cmd_delete,
        "rm":     cmd_delete,
        "edit":   cmd_edit,
        "clear":  cmd_clear,
        "stats":  cmd_stats,
    }

    if not args.command:
        # Default: show list
        args.priority = None
        args.tag = None
        args.all = False
        cmd_list(args)
        return

    fn = dispatch.get(args.command)
    if fn:
        fn(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
