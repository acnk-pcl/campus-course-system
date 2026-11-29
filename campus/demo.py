import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import Campus, RuleError


DEMO_PASSWORD = "CampusDemo26"


def seed_demo(app):
    admin_id = app.bootstrap("admin", "教务值班员", DEMO_PASSWORD)
    admin = app.login("admin", DEMO_PASSWORD)

    def add(table, **fields):
        return app.save_catalog(admin, table, fields)

    term = add("terms", name="2026–2027 学年第一学期", starts="2026-09-07", ends="2026-12-25")
    class_id = add("classes", name="移动软件 1 班", faculty="计算机学院", major="移动软件")
    second_class = add("classes", name="数据技术 1 班", faculty="计算机学院", major="数据技术")
    python = add("courses", code="CS101", name="Python 程序设计", category="专业必修")
    databases = add("courses", code="CS102", name="数据库基础", category="专业必修")
    math = add("courses", code="MA101", name="离散数学", category="专业选修")
    room1 = add("rooms", name="实训楼 A201", seats=36)
    room2 = add("rooms", name="实训楼 A202", seats=40)
    app.create_account(admin, "teacher", "陈老师", DEMO_PASSWORD, "teacher")
    app.create_account(admin, "teacher2", "周老师", DEMO_PASSWORD, "teacher")
    teacher = app.login("teacher", DEMO_PASSWORD)
    teacher2 = app.login("teacher2", DEMO_PASSWORD)

    def section(actor, course, code, day, room, capacity, *, publish=True, first=1):
        section_id = app.propose(actor, dict(
            term_id=term, course_id=course, code=code, weekday=day, first=first,
            last=first + 1, room_id=room, capacity=capacity,
        ))
        if publish:
            app.review_section(admin, section_id, True)
        return section_id

    regular = section(teacher, python, "CS101-A", 1, room1, 18)
    alternate = section(teacher2, python, "CS101-B", 2, room2, 18)
    full = section(teacher2, python, "CS101-C", 3, room2, 1)
    overlap = section(teacher2, databases, "CS102-A", 1, room2, 20)
    math_section = section(teacher, math, "MA101-A", 4, room1, 18)

    def add_student(username, number, name, group):
        student_id = add("students", number=number, name=name, class_id=group)
        app.create_account(admin, username, name, DEMO_PASSWORD, "student", student_id)
        return app.login(username, DEMO_PASSWORD)

    add_student("student", "250100", "林小舟", class_id)
    sample_ids = []
    for index, (name, score) in enumerate(zip(("刘雨", "张晨", "李秋", "唐宁", "赵乐"),
                                               (0, 60, 60, 100, None)), start=1):
        student = add_student(f"sample{index}", f"25010{index}", name, class_id)
        sample_ids.append(student.student_id)
        grade = app.enroll(student, regular)
        app.save_grade(teacher, grade, score)
        app.submit_grade(teacher, grade)
        app.review_grade(admin, grade, True)
        if index == 1:
            other_grade = app.enroll(student, math_section)
            app.save_grade(teacher, other_grade, 52)
            app.submit_grade(teacher, other_grade)
            app.review_grade(admin, other_grade, True)
        app.logout(student)
    filler = add_student("filler", "250201", "王可", second_class)
    app.enroll(filler, full)
    section(teacher, databases, "CS102-B", 5, room1, 20, publish=False, first=3)
    return dict(admin=admin_id, term=term, python=python, **{"class": class_id},
                room1=room1, room2=room2, regular=regular, alternate=alternate,
                full=full, overlap=overlap, sample_student=sample_ids[0])


def create_demo(path):
    path = Path(path).resolve()
    if path.exists():
        raise RuleError("演示数据库已经存在。请指定一个新文件名。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / "demo.db"
        seed_demo(Campus(temporary))
        try:
            if os.name == "nt":
                temporary.rename(path)
            else:
                os.link(temporary, path)
        except FileExistsError as error:
            raise RuleError("演示数据库已经存在。请指定一个新文件名。") from error
    return path
