"""Инициализация PostgreSQL и демонстрация чтения и записи."""

import argparse
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.matrix_database import (
    Base, Operation, database_engine, demo, find_operation, make_operation,
    operation_details,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("demo")
    commands.add_parser("list")
    add = commands.add_parser("add")
    add.add_argument("title")
    add.add_argument("matrix", type=json.loads)
    show = commands.add_parser("show")
    show.add_argument("id", type=int)
    args = parser.parse_args()
    engine = database_engine()

    if args.command == "init":
        Base.metadata.create_all(engine)
        print("Созданы таблицы PostgreSQL:", ", ".join(Base.metadata.tables))
        return

    with Session(engine) as session, session.begin():
        if args.command == "demo":
            demo(session)
        elif args.command == "list":
            for entry in session.scalars(select(Operation).order_by(
                Operation.id
            )):
                print(f"{entry.id}. {entry.title} ({entry.created_at:%F %T})")
        elif args.command == "add":
            operation = make_operation(args.title, args.matrix)
            session.add(operation)
            session.flush()
            print(json.dumps(operation_details(operation), ensure_ascii=False))
        else:
            operation = find_operation(session, args.id)
            if operation is None:
                parser.exit(1, "Операция не найдена.\n")
            print(json.dumps(operation_details(operation), ensure_ascii=False))


if __name__ == "__main__":
    main()
