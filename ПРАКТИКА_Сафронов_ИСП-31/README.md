# Быстрое руководство проекта

В этом репозитории находится небольшой проект на Flask/SQLAlchemy. Полезные файлы:

- `database.py` — ленивые вспомогательные функции: `get_engine()`, `get_session()`, `get_db_url()`.
- `show_db.py` — скрипт, который отражает схему базы данных и выводит до 10 строк из каждой таблицы.
- `requirements.txt` — необходимые пакеты Python.

Как запустить `show_db.py` (пример для PowerShell):

1. Установите зависимости (рекомендуется):
```powershell
cd 'c:\УЧЕБА'
python -m pip install -r 'c:\УЧЕБА\requirements.txt'
```

2. Убедитесь, что задан `DATABASE_URL`. Создайте файл `.env` в корне проекта, например:
```dotenv
DATABASE_URL=sqlite:///./test.db
# или для Postgres (правильное написание диалекта):
DATABASE_URL=postgresql+psycopg2://user:password@host:5432/dbname
```

3. (Если используете Postgres) установите драйвер:
```powershell
python -m pip install psycopg2-binary
```

4. Запустите инспектор:
```powershell
python show_db.py
# опционально: show_db.py 20  # ограничить вывод 20 строк на таблицу
```

Примечания
- Если вы видите ошибки про `postgressql` или похожие, проверьте `.env` — возможно опечатка (должно быть `postgresql`).
- `database.py` намеренно создаёт движок только при вызове `get_engine()`, чтобы импорт моделей или Alembic не падал при отсутствии `DATABASE_URL`.

Если хотите, я могу:
- автоматически исправить опечатки в `.env`,
- установить здесь необходимые пакеты-драйверы,
- или изменить `show_db.py`, чтобы он печатал только схему без подключения.
