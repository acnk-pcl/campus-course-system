from dataclasses import dataclass
from datetime import date
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from math import isfinite
from pathlib import Path
from secrets import token_bytes

from .analytics import learning_warnings, rank_grades, write_grade_csv
from .catalog import CATALOG, catalog_values, number, required
from .storage import Database, RuleError, record, records


ROLES = {"admin": "教务", "teacher": "教师", "student": "学生"}
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五")
PERIODS_PER_DAY = 10

SECTION_QUERY = """
SELECT s.*, c.name AS course, c.code AS course_code, c.category, t.name AS term,
       a.name AS teacher, r.name AS room,
       (SELECT COUNT(*) FROM enrollments e WHERE e.section_id=s.id AND e.active=1) AS taken
FROM sections s JOIN courses c ON c.id=s.course_id JOIN terms t ON t.id=s.term_id
JOIN accounts a ON a.id=s.teacher_id JOIN rooms r ON r.id=s.room_id
"""

GRADE_QUERY = """
SELECT e.id, e.student_id, st.number AS student_no, st.name AS student, cl.id AS class_id,
       cl.name AS class_name, s.term_id, t.name AS term, s.course_id, c.name AS course,
       s.id AS section_id, s.code AS section, s.teacher_id, g.score, g.state, g.note
FROM grades g JOIN enrollments e ON e.id=g.enrollment_id
JOIN students st ON st.id=e.student_id JOIN classes cl ON cl.id=st.class_id
JOIN sections s ON s.id=e.section_id JOIN terms t ON t.id=s.term_id
JOIN courses c ON c.id=s.course_id
"""


@dataclass(frozen=True, eq=False)
class Session:
    id: int
    role: str
    name: str
    student_id: int | None


def password_digest(password, salt):
    return pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)


class Campus:
    """应用服务。每次写入在一个事务内校验权限、业务规则和数据。"""

    def __init__(self, path):
        self.database = Database(path)
        self.sessions = {}

    def _require(self, db, actor, *roles):
        if actor not in self.sessions or actor.role not in roles:
            raise RuleError("当前账号无权执行此操作。")
        credentials = db.execute("SELECT active, salt FROM accounts WHERE id=?", (actor.id,)).fetchone()
        if credentials is None or not credentials["active"]:
            raise RuleError("当前账号已停用，请重新登录。")
        if credentials["salt"] != self.sessions[actor]:
            raise RuleError("登录凭据已更新，请重新登录。")

    def needs_setup(self):
        with self.database.open() as db:
            return db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone() is None

    def bootstrap(self, username, name, password):
        with self.database.open(write=True) as db:
            if db.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
                raise RuleError("数据库已经完成初始化。")
            return self._insert_account(db, username, name, password, "admin", None)

    def login(self, username, password):
        with self.database.open() as db:
            user = db.execute("SELECT * FROM accounts WHERE username=? AND active=1",
                              (username.strip(),)).fetchone()
            if user is None or not compare_digest(user["digest"], password_digest(password, user["salt"])):
                raise RuleError("账号或密码错误，或账号已停用。")
            actor = Session(user["id"], user["role"], user["name"], user["student_id"])
            self.sessions[actor] = user["salt"]
            return actor

    def logout(self, actor):
        self.sessions.pop(actor, None)

    def _password_fields(self, password):
        if len(password) < 8:
            raise RuleError("密码至少需要 8 个字符。")
        salt = token_bytes(16)
        return salt, password_digest(password, salt)

    def _insert_account(self, db, username, name, password, role, student_id):
        if role not in ROLES or (role == "student") != (student_id is not None):
            raise RuleError("请为学生账号关联学生档案，并选择有效角色。")
        salt, digest = self._password_fields(password)
        return db.execute(
            """INSERT INTO accounts (username, name, role, student_id, salt, digest)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (required(username, "登录账号"), required(name, "显示姓名"), role, student_id, salt, digest),
        ).lastrowid

    def accounts(self, actor):
        with self.database.open() as db:
            self._require(db, actor, "admin")
            return records(db, """
                SELECT a.id, a.username, a.name, a.role, a.active, st.number AS student_no
                FROM accounts a LEFT JOIN students st ON st.id=a.student_id ORDER BY a.username
            """)

    def create_account(self, actor, username, name, password, role, student_id=None):
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            return self._insert_account(db, username, name, password, role, student_id)

    def update_account(self, actor, account_id, name, password="", *, active=True, username=None):
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            account = record(db, "SELECT * FROM accounts WHERE id=?", (account_id,))
            if account_id == actor.id and not active:
                raise RuleError("不能停用当前登录账号。")
            salt, digest = self._password_fields(password) if password else (account["salt"], account["digest"])
            login_name = account["username"] if username is None else required(username, "登录账号")
            db.execute("UPDATE accounts SET username=?, name=?, active=?, salt=?, digest=? WHERE id=?",
                       (login_name, required(name, "显示姓名"), int(active), salt, digest, account_id))
        if account_id == actor.id:
            self.sessions[actor] = salt

    def delete_account(self, actor, account_id):
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            if account_id == actor.id:
                raise RuleError("不能删除当前登录账号。")
            record(db, "SELECT id FROM accounts WHERE id=?", (account_id,))
            if db.execute("SELECT 1 FROM sections WHERE teacher_id=?", (account_id,)).fetchone():
                raise RuleError("该教师有教学班记录，可停用账号以保留历史。")
            db.execute("DELETE FROM accounts WHERE id=?", (account_id,))

    def catalog(self, actor, table, *, keyword=""):
        if table not in CATALOG:
            raise RuleError("未知的资料类型。")
        with self.database.open() as db:
            roles = ("admin",) if table == "students" else tuple(ROLES)
            self._require(db, actor, *roles)
            if table == "students":
                keyword = keyword.strip()
                return records(db, """
                    SELECT st.*, cl.name AS class_name FROM students st
                    JOIN classes cl ON cl.id=st.class_id
                    WHERE ?='' OR instr(st.number, ?) OR instr(st.name, ?)
                    ORDER BY st.number
                """, (keyword, keyword, keyword))
            return records(db, f"SELECT * FROM {table} ORDER BY name")

    def save_catalog(self, actor, table, values, *, item_id=None):
        if table not in CATALOG:
            raise RuleError("未知的资料类型。")
        data = catalog_values(table, values)
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            if item_id is None:
                fields = ", ".join(data)
                placeholders = ", ".join("?" for _ in data)
                return db.execute(f"INSERT INTO {table} ({fields}) VALUES ({placeholders})",
                                  tuple(data.values())).lastrowid
            record(db, f"SELECT id FROM {table} WHERE id=?", (item_id,))
            if table == "rooms" and db.execute(
                "SELECT 1 FROM sections WHERE room_id=? AND capacity>? AND state='published'",
                (item_id, data["seats"]),
            ).fetchone():
                raise RuleError("座位数不能低于已发布教学班的容量。")
            assignments = ", ".join(f"{key}=?" for key in data)
            db.execute(f"UPDATE {table} SET {assignments} WHERE id=?", (*data.values(), item_id))
            return item_id

    def delete_catalog(self, actor, table, item_id):
        if table not in CATALOG:
            raise RuleError("未知的资料类型。")
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            if db.execute(f"DELETE FROM {table} WHERE id=?", (item_id,)).rowcount != 1:
                raise RuleError("这条记录已不存在。")

    def sections(self, actor, term_id, *, keyword="", category=""):
        with self.database.open() as db:
            self._require(db, actor, *ROLES)
            sql, params = SECTION_QUERY + " WHERE s.term_id=?", [term_id]
            if actor.role == "student":
                sql += " AND s.state='published'"
            if actor.role == "teacher":
                sql += " AND s.teacher_id=?"
                params.append(actor.id)
            if category:
                sql += " AND c.category=?"
                params.append(category)
            if keyword:
                sql += " AND (instr(c.name, ?) OR instr(c.code, ?) OR instr(s.code, ?) OR instr(a.name, ?))"
                params.extend([keyword.strip()] * 4)
            return records(db, sql + " ORDER BY s.weekday, s.first, s.code", params)

    def propose(self, actor, values, *, section_id=None):
        data = {key: number(values.get(key), label) for key, label in (
            ("term_id", "学期"), ("course_id", "课程"), ("room_id", "教室"), ("capacity", "容量"),
        )}
        data["code"] = required(values.get("code"), "教学班编号")
        data["weekday"] = number(values.get("weekday"), "星期", 1, len(WEEKDAYS))
        data["first"] = number(values.get("first"), "开始节次", 1, PERIODS_PER_DAY)
        data["last"] = number(values.get("last"), "结束节次", data["first"], PERIODS_PER_DAY)
        with self.database.open(write=True) as db:
            self._require(db, actor, "teacher")
            room = record(db, "SELECT seats FROM rooms WHERE id=?", (data["room_id"],))
            if data["capacity"] > room["seats"]:
                raise RuleError("教学班容量不能超过教室座位数。")
            if section_id is None:
                return db.execute("""
                    INSERT INTO sections
                    (term_id, course_id, room_id, capacity, code, weekday, first, last, teacher_id)
                    VALUES (:term_id, :course_id, :room_id, :capacity, :code, :weekday, :first, :last, :teacher_id)
                """, dict(data, teacher_id=actor.id)).lastrowid
            existing = record(db, "SELECT state FROM sections WHERE id=? AND teacher_id=?",
                              (section_id, actor.id))
            if existing["state"] == "published":
                raise RuleError("已发布的教学班不能由教师直接修改。")
            db.execute("""
                UPDATE sections SET term_id=:term_id, course_id=:course_id, room_id=:room_id,
                    capacity=:capacity, code=:code, weekday=:weekday, first=:first, last=:last,
                    state='pending', note='' WHERE id=:section_id
            """, dict(data, section_id=section_id))
            return section_id

    def review_section(self, actor, section_id, approve, note="", *, expected=None):
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            section = record(db, "SELECT * FROM sections WHERE id=?", (section_id,))
            if section["state"] != "pending":
                raise RuleError("这条教学班申请已处理，请刷新列表。")
            fields = ("term_id", "course_id", "teacher_id", "room_id", "code", "weekday", "first", "last", "capacity")
            if expected is not None and any(section[key] != expected[key] for key in fields):
                raise RuleError("教学班申请已修改，请刷新列表后重新审核。")
            if approve:
                room = record(db, "SELECT seats FROM rooms WHERE id=?", (section["room_id"],))
                if section["capacity"] > room["seats"]:
                    raise RuleError("教学班容量不能超过教室座位数。")
                conflicts = records(db, """
                    SELECT teacher_id, room_id, code FROM sections
                    WHERE term_id=:term_id AND weekday=:weekday AND state='published'
                      AND first<=:last AND last>=:first
                      AND (teacher_id=:teacher_id OR room_id=:room_id)
                """, section)
                if conflicts:
                    clash = conflicts[0]
                    label = "教师" if clash["teacher_id"] == section["teacher_id"] else "教室"
                    raise RuleError(f"{label}上课时间冲突，涉及教学班 {clash['code']}。")
            db.execute("UPDATE sections SET state=?, note=? WHERE id=?",
                       ("published" if approve else "returned",
                        "" if approve else required(note, "退回原因"), section_id))

    def _withdraw(self, db, actor, enrollment_id):
        entry = record(db, """
            SELECT e.section_id, g.enrollment_id AS locked FROM enrollments e
            LEFT JOIN grades g ON g.enrollment_id=e.id
            WHERE e.id=? AND e.student_id=? AND e.active=1
        """, (enrollment_id, actor.student_id))
        if entry["locked"] is not None:
            raise RuleError("已经开始录分，选课记录已锁定。")
        db.execute("UPDATE enrollments SET active=0 WHERE id=?", (enrollment_id,))
        return entry["section_id"]

    def enroll(self, actor, section_id, *, replace_id=None):
        with self.database.open(write=True) as db:
            self._require(db, actor, "student")
            section = record(db, "SELECT * FROM sections WHERE id=? AND state='published'", (section_id,))
            if replace_id is not None:
                old_section_id = self._withdraw(db, actor, replace_id)
                original = record(db, "SELECT term_id, course_id FROM sections WHERE id=?", (old_section_id,))
                if old_section_id == section_id or any(
                    original[key] != section[key] for key in ("term_id", "course_id")
                ):
                    raise RuleError("改选目标必须为本学期同一课程的另一个教学班。")
            taken = db.execute("SELECT COUNT(*) FROM enrollments WHERE section_id=? AND active=1",
                               (section_id,)).fetchone()[0]
            if taken >= section["capacity"]:
                raise RuleError("目标教学班已满。")
            current = records(db, """
                SELECT s.course_id, s.weekday, s.first, s.last FROM enrollments e
                JOIN sections s ON s.id=e.section_id
                WHERE e.student_id=? AND e.active=1 AND s.term_id=?
            """, (actor.student_id, section["term_id"]))
            for existing in current:
                if existing["course_id"] == section["course_id"]:
                    raise RuleError("本学期已选择这门课，请使用改选，避免重复选课。")
                if (existing["weekday"] == section["weekday"]
                    and existing["first"] <= section["last"] and section["first"] <= existing["last"]):
                    raise RuleError("与已选课程的上课时间冲突。")
            return db.execute("""
                INSERT INTO enrollments (student_id, section_id) VALUES (?, ?)
                ON CONFLICT (student_id, section_id) DO UPDATE SET active=1 RETURNING id
            """, (actor.student_id, section_id)).fetchone()[0]

    def withdraw(self, actor, enrollment_id):
        with self.database.open(write=True) as db:
            self._require(db, actor, "student")
            self._withdraw(db, actor, enrollment_id)

    def schedule(self, actor, term_id):
        if actor.role == "teacher":
            return [row for row in self.sections(actor, term_id) if row["state"] == "published"]
        with self.database.open() as db:
            self._require(db, actor, "student")
            return records(db, """
                SELECT e.id, s.id AS section_id, s.code, c.name AS course, a.name AS teacher,
                       r.name AS room, s.weekday, s.first, s.last, g.enrollment_id IS NOT NULL AS locked
                FROM enrollments e JOIN sections s ON s.id=e.section_id
                JOIN courses c ON c.id=s.course_id JOIN accounts a ON a.id=s.teacher_id
                JOIN rooms r ON r.id=s.room_id LEFT JOIN grades g ON g.enrollment_id=e.id
                WHERE e.student_id=? AND e.active=1 AND s.term_id=?
                ORDER BY s.weekday, s.first
            """, (actor.student_id, term_id))

    def calendar(self, actor, term_id):
        with self.database.open() as db:
            self._require(db, actor, "teacher")
            term = record(db, "SELECT starts, ends FROM terms WHERE id=?", (term_id,))
        starts, ends = date.fromisoformat(term["starts"]), date.fromisoformat(term["ends"])
        lessons = []
        for section in self.schedule(actor, term_id):
            first_day = starts.toordinal() + (section["weekday"] - starts.isoweekday()) % 7
            for day in range(first_day, ends.toordinal() + 1, 7):
                lessons.append(dict(section, date=date.fromordinal(day).isoformat()))
        return sorted(lessons, key=lambda row: (row["date"], row["first"], row["code"]))

    def roster(self, actor, section_id):
        with self.database.open() as db:
            self._require(db, actor, "teacher")
            record(db, "SELECT id FROM sections WHERE id=? AND teacher_id=? AND state='published'",
                   (section_id, actor.id))
            return records(db, """
                SELECT e.id, st.number AS student_no, st.name AS student, cl.name AS class_name,
                       g.score, g.state, g.note
                FROM enrollments e JOIN students st ON st.id=e.student_id
                JOIN classes cl ON cl.id=st.class_id LEFT JOIN grades g ON g.enrollment_id=e.id
                WHERE e.section_id=? AND e.active=1 ORDER BY st.number
            """, (section_id,))

    def _teacher_grade(self, db, actor, enrollment_id):
        self._require(db, actor, "teacher")
        return record(db, """
            SELECT e.id, g.state FROM enrollments e JOIN sections s ON s.id=e.section_id
            LEFT JOIN grades g ON g.enrollment_id=e.id
            WHERE e.id=? AND e.active=1 AND s.teacher_id=? AND s.state='published'
        """, (enrollment_id, actor.id))

    def save_grade(self, actor, enrollment_id, score):
        if score is not None:
            try:
                score = float(score)
            except (TypeError, ValueError, OverflowError) as error:
                raise RuleError("请输入 0 至 100 的分数，或勾选缺考。") from error
            if not isfinite(score) or not 0 <= score <= 100:
                raise RuleError("分数应在 0 至 100 之间。")
        with self.database.open(write=True) as db:
            entry = self._teacher_grade(db, actor, enrollment_id)
            if entry["state"] in ("pending", "published"):
                raise RuleError("待审核或已发布的成绩不能修改。")
            db.execute("""
                INSERT INTO grades (enrollment_id, score) VALUES (?, ?)
                ON CONFLICT (enrollment_id) DO UPDATE SET score=excluded.score, state='draft', note=''
            """, (enrollment_id, score))

    def submit_grade(self, actor, enrollment_id):
        with self.database.open(write=True) as db:
            entry = self._teacher_grade(db, actor, enrollment_id)
            if entry["state"] != "draft":
                raise RuleError("请先保存待提交的成绩草稿。")
            db.execute("UPDATE grades SET state='pending' WHERE enrollment_id=?", (enrollment_id,))

    def pending_grades(self, actor, term_id):
        with self.database.open() as db:
            self._require(db, actor, "admin")
            return records(db, GRADE_QUERY + """
                WHERE g.state='pending' AND s.term_id=? ORDER BY s.code, st.number
            """, (term_id,))

    def review_grade(self, actor, enrollment_id, approve, note="", *, expected=None):
        with self.database.open(write=True) as db:
            self._require(db, actor, "admin")
            grade = db.execute("SELECT score FROM grades WHERE enrollment_id=? AND state='pending'",
                               (enrollment_id,)).fetchone()
            if grade is None:
                raise RuleError("这条成绩已处理或尚未提交。")
            if expected is not None and grade["score"] != expected["score"]:
                raise RuleError("成绩已修改，请刷新列表后重新审核。")
            db.execute("UPDATE grades SET state=?, note=? WHERE enrollment_id=?",
                       ("published" if approve else "returned",
                        "" if approve else required(note, "退回原因"), enrollment_id))

    def grade_rows(self, actor, term_id, *, class_id=None, course_id=None, student_id=None, keyword=""):
        with self.database.open() as db:
            self._require(db, actor, *ROLES)
            if actor.role == "student" and student_id not in (None, actor.student_id):
                raise RuleError("只能查询本人成绩。")
            rows = records(db, GRADE_QUERY + """
                WHERE g.state='published' AND e.active=1 AND s.term_id=?
                ORDER BY c.name, cl.name, g.score DESC, st.number
            """, (term_id,))
        keyword = keyword.strip().casefold()
        return [
            row for row in rank_grades(rows)
            if (actor.role != "student" or row["student_id"] == actor.student_id)
            and (actor.role != "teacher" or row["teacher_id"] == actor.id)
            and (class_id is None or row["class_id"] == class_id)
            and (course_id is None or row["course_id"] == course_id)
            and (student_id is None or row["student_id"] == student_id)
            and (not keyword or keyword in row["student"].casefold() or keyword in row["student_no"].casefold())
        ]

    def warnings(self, actor, term_id, **filters):
        visible_students = {row["student_id"] for row in self.grade_rows(actor, term_id, **filters)}
        return [item for item in learning_warnings(self.grade_rows(actor, term_id))
                if item["student_id"] in visible_students]

    def export_grades(self, actor, path, term_id, **filters):
        path = Path(path)
        if path.exists() and path.samefile(self.database.path):
            raise RuleError("不能使用数据库文件作为 CSV 导出目标。")
        if path.suffix.lower() != ".csv":
            raise RuleError("请使用 .csv 扩展名保存成绩。")
        write_grade_csv(path, self.grade_rows(actor, term_id, **filters))

    def enrollment_report(self, actor, term_id):
        with self.database.open() as db:
            self._require(db, actor, "admin")
            return records(db, """
                SELECT cl.faculty, cl.major, c.category, COUNT(DISTINCT e.student_id) AS students,
                       COUNT(*) AS enrollments
                FROM enrollments e JOIN students st ON st.id=e.student_id
                JOIN classes cl ON cl.id=st.class_id JOIN sections s ON s.id=e.section_id
                JOIN courses c ON c.id=s.course_id WHERE e.active=1 AND s.term_id=?
                GROUP BY cl.faculty, cl.major, c.category ORDER BY cl.faculty, cl.major, c.category
            """, (term_id,))

    def room_report(self, actor, term_id):
        slots = len(WEEKDAYS) * PERIODS_PER_DAY
        with self.database.open() as db:
            self._require(db, actor, "admin")
            rooms = records(db, """
                SELECT r.id, r.name AS room, COALESCE(SUM(s.last-s.first+1), 0) AS used
                FROM rooms r LEFT JOIN sections s
                    ON s.room_id=r.id AND s.term_id=? AND s.state='published'
                GROUP BY r.id, r.name ORDER BY r.name
            """, (term_id,))
        return [dict(room, slots=slots, rate=room["used"] / slots * 100) for room in rooms]
