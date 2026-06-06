"""
manage_users.py — CLI tool for managing RouteRunner users.

Usage:
    python manage_users.py list
    python manage_users.py add <username> <password>
    python manage_users.py password <username> <new_password>
    python manage_users.py disable <username>
    python manage_users.py enable <username>
    python manage_users.py delete <username>
"""

from __future__ import annotations

import sys
from sqlalchemy import select

from database import init_db, get_session
from models.user import User


def cmd_list() -> None:
    session = get_session()
    users = session.execute(select(User)).scalars().all()
    if not users:
        print("No users found.")
    else:
        print(f"{'ID':<5} {'Username':<20} {'Active'}")
        print("-" * 35)
        for u in users:
            print(f"{u.id:<5} {u.username:<20} {'yes' if u.is_active else 'no'}")
    session.close()


def cmd_add(username: str, password: str) -> None:
    session = get_session()
    existing = session.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if existing:
        print(f"Error: user '{username}' already exists.")
        session.close()
        return
    user = User(username=username)
    user.set_password(password)
    session.add(user)
    session.commit()
    session.close()
    print(f"User '{username}' created.")


def cmd_password(username: str, new_password: str) -> None:
    session = get_session()
    user = session.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if not user:
        print(f"Error: user '{username}' not found.")
        session.close()
        return
    user.set_password(new_password)
    session.commit()
    session.close()
    print(f"Password updated for '{username}'.")


def cmd_disable(username: str) -> None:
    _set_active(username, False)


def cmd_enable(username: str) -> None:
    _set_active(username, True)


def _set_active(username: str, active: bool) -> None:
    session = get_session()
    user = session.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if not user:
        print(f"Error: user '{username}' not found.")
        session.close()
        return
    user.is_active = active
    session.commit()
    session.close()
    print(f"User '{username}' {'enabled' if active else 'disabled'}.")


def cmd_delete(username: str) -> None:
    session = get_session()
    user = session.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if not user:
        print(f"Error: user '{username}' not found.")
        session.close()
        return
    confirm = input(f"Delete user '{username}'? This cannot be undone. [y/N] ")
    if confirm.lower() != "y":
        print("Cancelled.")
        session.close()
        return
    session.delete(user)
    session.commit()
    session.close()
    print(f"User '{username}' deleted.")


COMMANDS = {
    "list":     (cmd_list,     0),
    "add":      (cmd_add,      2),
    "password": (cmd_password, 2),
    "disable":  (cmd_disable,  1),
    "enable":   (cmd_enable,   1),
    "delete":   (cmd_delete,   1),
}

if __name__ == "__main__":
    init_db()

    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)

    cmd_name = sys.argv[1]
    fn, n_args = COMMANDS[cmd_name]
    args = sys.argv[2:]

    if len(args) != n_args:
        print(f"Usage: python manage_users.py {cmd_name}" + (" <args>" * n_args))
        sys.exit(1)

    fn(*args)
