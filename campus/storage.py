import sqlite3
from contextlib import contextmanager
from pathlib import Path


class RuleError(ValueError):
    """可向用户展示的业务错误。"""


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        with self.open() as db:
            db.executescript(schema)

    @contextmanager
    def open(self, *, write=False):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            if db.in_transaction:
                db.commit()
        except sqlite3.IntegrityError as error:
            db.rollback()
            messages = {
                "SQLITE_CONSTRAINT_UNIQUE": "编号、名称或关联账号已存在，请检查后重试。",
                "SQLITE_CONSTRAINT_FOREIGNKEY": "关联记录不存在，或这条记录正在被使用。",
            }
            raise RuleError(messages.get(error.sqlite_errorname, "数据不符合填写要求。")) from error
        finally:
            db.close()


def records(db, sql, parameters=()):
    return [dict(row) for row in db.execute(sql, parameters)]


def record(db, sql, parameters=()):
    row = db.execute(sql, parameters).fetchone()
    if row is None:
        raise RuleError("记录不存在或当前账号无权操作。")
    return dict(row)
