import argparse
import os
import sys
from pathlib import Path

# Попробуем загрузить .env из нескольких возможных мест (cwd, корень проекта, папка app)
try:
    from dotenv import load_dotenv
    from pathlib import Path as _Path

    _candidates = [
        _Path.cwd() / '.env',
        _Path(__file__).resolve().parent.parent / '.env',
        _Path(__file__).resolve().parent / '.env',
    ]
    for p in _candidates:
        if p.exists():
            load_dotenv(dotenv_path=str(p))
            break
except Exception:
    # если python-dotenv не установлен, просто читаем переменные окружения
    pass

import sqlalchemy as sa
from typing import Optional


def suggest_fix(url: Optional[str]) -> str:
    if not url:
        return (
            "DATABASE_URL не задан. Создайте `.env` с `DATABASE_URL=` или передайте `--db-url`."
        )
    if "postgressql" in url:
        return "Найдена опечатка 'postgressql' — используйте 'postgresql'."
    return "Проверьте правильность `DATABASE_URL` и установку драйвера (psycopg2-binary)."


def print_table(conn, table: sa.Table, limit: int):
    cols = [c.name for c in table.columns]
    print(f"=== Таблица: {table.name} ===")
    print("  " + " | ".join(cols))

    try:
        sel = sa.select(table).limit(limit)
        res = conn.execute(sel)
        rows = res.fetchall()
    except Exception as e:
        print(f"  Не удалось выполнить SELECT: {e}")
        return

    if not rows:
        print("  (пусто)")
    else:
        for r in rows:
            print("  " + " | ".join(str(x) for x in r))
    print()


def main():
    p = argparse.ArgumentParser(description="Inspect DB schema and print rows")
    p.add_argument("--limit", "-n", type=int, default=10, help="Max rows per table")
    p.add_argument("--db-url", type=str, help="Database URL (overrides env)")
    p.add_argument("--schema-only", action="store_true", help="Print only table names and columns")
    args = p.parse_args()

    db_url = args.db_url or os.getenv("DATABASE_URL")
    if not db_url:
        print(suggest_fix(None))
        sys.exit(1)

    
    if "postgressql" in db_url:
        print(suggest_fix(db_url))
        sys.exit(1)

    print("Using DATABASE_URL:", db_url)

    try:
        engine = sa.create_engine(db_url)
    except Exception as e:
        print("Не удалось создать engine:", e)
        print(suggest_fix(db_url))
        sys.exit(1)

    metadata = sa.MetaData()
    try:
        metadata.reflect(bind=engine)
    except Exception as e:
        print("Ошибка при отражении схемы:", e)
        sys.exit(1)

    if not metadata.tables:
        print("Таблицы не найдены в базе данных.")
        sys.exit(0)

    with engine.connect() as conn:
        for tname, table in metadata.tables.items():
            if args.schema_only:
                cols = [c.name for c in table.columns]
                print(f"{tname}: {', '.join(cols)}")
                continue
            print_table(conn, table, args.limit)


if __name__ == "__main__":
    main()