import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .analytics import summarize
from .catalog import CATALOG
from .charts import bar_chart, draw_summary
from .core import ROLES, WEEKDAYS, RuleError
from .widgets import (
    ACCENT, BG, EXPECTED_ERRORS, INK, MUTED, SIDEBAR, WHITE,
    TablePage, edit_dialog, install_styles,
)


SECTION_STATES = {"pending": "待审核", "returned": "已退回", "published": "已发布"}
GRADE_STATES = {None: "未录入", "draft": "草稿", **SECTION_STATES}
PAGES = {
    "admin": (
        ("catalog", "基础资料"), ("accounts", "账号管理"), ("sections", "教学班审核"),
        ("review", "成绩审核"), ("grades", "学情分析"), ("reports", "教务报表"),
    ),
    "teacher": (
        ("sections", "开课申请"), ("calendar", "教学日历"), ("roster", "学生名单与录分"),
        ("grades", "学情分析"),
    ),
    "student": (("choose", "选择课程"), ("schedule", "我的周课表"), ("grades", "我的成绩")),
}
SECTION_COLUMNS = (
    ("code", "教学班", 105), ("course", "课程", 160), ("category", "类别", 90),
    ("teacher", "教师", 90), ("slot", "时间", 135), ("room", "教室", 110),
    ("available", "已选 / 容量", 95), ("status", "状态", 80), ("note", "审核意见", 155),
)
GRADE_COLUMNS = (
    ("student_no", "学号", 105), ("student", "姓名", 90), ("class_name", "行政班", 140),
    ("course", "课程", 160), ("section", "教学班", 100),
    ("mark", "成绩", 80), ("rank", "排名", 80),
)


def slot_text(row):
    return f"{WEEKDAYS[row['weekday'] - 1]} · 第 {row['first']}–{row['last']} 节"


def section_display(row):
    return dict(row, slot=slot_text(row), available=f"{row['taken']} / {row['capacity']}",
                status=SECTION_STATES[row["state"]])


def grade_display(row):
    mark = row["score"]
    if mark is None:
        mark = "缺考" if row["state"] else ""
    else:
        mark = str(mark).removesuffix(".0")
    return dict(row, mark=mark, status=GRADE_STATES[row["state"]])


class CampusWindow:
    def __init__(self, root, service, *, demo=False):
        self.root = root
        self.service = service
        self.demo = demo
        self.actor = None
        self.screen = None
        self.page = None
        root.title("教务选课与学情分析系统")
        root.geometry("1250x740")
        root.minsize(1040, 620)
        root.configure(background=BG)
        install_styles(root)
        self.show_login()

    def _replace_screen(self):
        if self.screen:
            self.screen.destroy()
        self.screen = ttk.Frame(self.root, style="Screen.TFrame")
        self.screen.pack(fill="both", expand=True)

    def show_login(self):
        self.root.unbind("<Return>")
        self._replace_screen()
        if self.service.needs_setup():
            self._login_form(first_run=True)
        else:
            self._login_form(first_run=False)

    def _login_form(self, *, first_run):
        panel = ttk.Frame(self.screen, padding=(38, 31), style="Surface.TFrame")
        panel.place(relx=0.5, rely=0.46, anchor="center")
        ttk.Label(panel, text="教务选课与学情分析", style="Heading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(panel, text="首次运行，请创建教务账号。" if first_run else "请使用你的账号登录。",
                  style="Quiet.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 19))
        labels = [("username", "账号")]
        if first_run:
            labels.append(("name", "姓名"))
        labels.append(("password", "密码"))
        variables = {}
        for index, (key, label) in enumerate(labels, 2):
            ttk.Label(panel, text=label, style="Surface.TLabel").grid(
                row=index, column=0, padx=(0, 15), pady=5, sticky="w")
            variables[key] = tk.StringVar(panel)
            entry = ttk.Entry(panel, textvariable=variables[key], width=30,
                              show="•" if key == "password" else "")
            entry.grid(row=index, column=1, pady=5, sticky="ew")
            if key == "username":
                entry.focus_set()
        status = tk.StringVar(panel)
        end = len(labels) + 2
        ttk.Label(panel, textvariable=status, style="Quiet.TLabel", wraplength=360).grid(
            row=end, columnspan=2, sticky="w", pady=(7, 7))

        def submit():
            try:
                username = variables["username"].get()
                password = variables["password"].get()
                if first_run:
                    self.service.bootstrap(username, variables["name"].get(), password)
                self.show_workspace(self.service.login(username, password))
            except EXPECTED_ERRORS as error:
                status.set(str(error))

        ttk.Button(panel, text="创建教务账号" if first_run else "登录", command=submit,
                   style="Accent.TButton").grid(row=end + 1, columnspan=2, sticky="ew")
        if self.demo:
            ttk.Label(panel, text="演示库 · 账号和密码见启动说明", style="Quiet.TLabel").grid(
                row=end + 2, columnspan=2, sticky="w", pady=(14, 0))
        self.root.bind("<Return>", lambda _: submit())

    def show_workspace(self, actor):
        self.root.unbind("<Return>")
        self.actor = actor
        self._replace_screen()
        outer = self.screen
        sidebar = tk.Frame(outer, background=SIDEBAR, width=182)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text="教务工作台", background=SIDEBAR, foreground=WHITE,
                 font=("Microsoft YaHei UI", 16, "bold"), anchor="w").pack(
            fill="x", padx=16, pady=(24, 3))
        tk.Label(sidebar, text=f"{ROLES[actor.role]}  ·  {actor.name}", background=SIDEBAR,
                 foreground="#aec4d0", anchor="w").pack(fill="x", padx=17, pady=(0, 24))
        self.navigation = {}
        for key, title in PAGES[actor.role]:
            button = tk.Button(sidebar, text=title, anchor="w", padx=13, pady=9, relief="flat",
                               background=SIDEBAR, foreground=WHITE, activebackground=ACCENT,
                               activeforeground=WHITE, highlightthickness=0,
                               command=lambda name=key: self.open_page(name))
            button.pack(fill="x", padx=10, pady=2)
            self.navigation[key] = button
        ttk.Button(sidebar, text="退出登录", command=self.logout).pack(side="bottom", fill="x", padx=15, pady=17)

        workspace = ttk.Frame(outer, padding=17, style="Screen.TFrame")
        workspace.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(workspace, padding=(16, 13), style="Surface.TFrame")
        header.pack(fill="x", pady=(0, 10))
        self.title = ttk.Label(header, style="Heading.TLabel")
        self.title.pack(side="left")
        term_bar = ttk.Frame(header, style="Surface.TFrame")
        term_bar.pack(side="right")
        ttk.Label(term_bar, text="当前学期", style="Quiet.TLabel").pack(side="left", padx=(0, 8))
        self.term_label = tk.StringVar(header)
        self.term_combo = ttk.Combobox(term_bar, textvariable=self.term_label, width=24, state="readonly")
        self.term_combo.pack(side="left")
        self.term_combo.bind("<<ComboboxSelected>>", lambda _: self.open_page(self.page_key))
        self.body = ttk.Frame(workspace, padding=15, style="Surface.TFrame")
        self.body.pack(fill="both", expand=True)
        self.refresh_terms()
        self.open_page(PAGES[actor.role][0][0])

    def refresh_terms(self):
        terms = sorted(self.service.catalog(self.actor, "terms"), key=lambda row: row["starts"], reverse=True)
        old = self.term_label.get()
        self.terms = {row["name"]: row["id"] for row in terms}
        self.term_combo.configure(values=tuple(self.terms))
        self.term_label.set(old if old in self.terms else next(iter(self.terms), ""))
        self.term_combo.configure(state="readonly" if self.terms else "disabled")

    @property
    def term(self):
        return self.terms.get(self.term_label.get())

    def logout(self):
        self.service.logout(self.actor)
        self.actor = None
        self.show_login()

    def open_page(self, key):
        title = dict(PAGES[self.actor.role]).get(key)
        if title is None:
            raise RuleError("当前账号无权打开此功能。")
        self.page_key = key
        for name, button in self.navigation.items():
            button.configure(background=ACCENT if name == key else SIDEBAR)
        for child in self.body.winfo_children():
            child.destroy()
        self.title.configure(text=title)
        pages = {
            "catalog": self.catalog_page, "accounts": self.accounts_page, "sections": self.sections_page,
            "choose": self.sections_page, "schedule": self.schedule_page, "calendar": self.schedule_page,
            "roster": self.roster_page, "review": self.review_page, "grades": self.grades_page,
            "reports": self.reports_page,
        }
        self.page = None
        if key not in ("catalog", "accounts") and self.term is None:
            ttk.Label(self.body, text="请先由教务人员添加学期，再使用此功能。",
                      style="Quiet.TLabel").pack(anchor="w")
            return
        try:
            pages[key]()
        except EXPECTED_ERRORS as error:
            messagebox.showerror("无法打开功能", str(error), parent=self.root)

    def table(self, columns, loader):
        page = TablePage(self.body, columns, loader)
        page.pack(fill="both", expand=True)
        self.page = page
        return page

    def options(self, table):
        rows = self.service.catalog(self.actor, table)
        if table == "courses":
            return {f"{row['name']} [{row['code']}]": row["id"] for row in rows}
        if table == "students":
            return {f"{row['name']} [{row['number']}]": row["id"] for row in rows}
        if table == "classes":
            return {f"{row['name']} · {row['faculty']} / {row['major']}": row["id"] for row in rows}
        return {row["name"]: row["id"] for row in rows}

    def catalog_page(self):
        selector = ttk.Frame(self.body, style="Surface.TFrame")
        selector.pack(fill="x", pady=(0, 11))
        active = tk.StringVar(self.body, "classes")
        for key, (label, _) in CATALOG.items():
            ttk.Radiobutton(selector, text=label, variable=active, value=key,
                            command=lambda: render()).pack(side="left", padx=(0, 16))

        def render():
            if self.page:
                self.page.destroy()
            table = active.get()
            label, fields = CATALOG[table]
            columns = [(("class_name" if key == "class_id" else key), name, 170)
                       for key, name in fields]

            def load():
                return self.service.catalog(self.actor, table, keyword=page.value("keyword", ""))

            page = self.table(columns, load)
            if table == "students":
                page.search(label="学号 / 姓名")

            def edit(row=None):
                form = [(key, name, self.options("classes") if key == "class_id" else None)
                        for key, name in fields]

                def save(values):
                    self.service.save_catalog(self.actor, table, values, item_id=row["id"] if row else None)
                    if table == "terms":
                        self.refresh_terms()
                    page.refresh()

                edit_dialog(page, f"{'编辑' if row else '新增'}{label}", form, save, row)

            def remove():
                row = page.selected()
                if messagebox.askyesno("删除资料", f"确认删除「{row['name']}」？",
                                       parent=page, default="no"):
                    self.service.delete_catalog(self.actor, table, row["id"])
                    if table == "terms":
                        self.refresh_terms()
                    page.refresh()

            page.button("新增", edit, primary=True)
            page.button("编辑", lambda: edit(page.selected()))
            page.button("删除", remove)
            page.refresh()

        render()

    def accounts_page(self):
        def load():
            return [dict(row, role_label=ROLES[row["role"]], enabled="启用" if row["active"] else "停用")
                    for row in self.service.accounts(self.actor)]

        page = self.table((("username", "登录账号", 160), ("name", "显示姓名", 150),
                           ("role_label", "角色", 100), ("student_no", "关联学号", 150),
                           ("enabled", "状态", 100)), load)

        def create():
            fields = [("username", "登录账号", None), ("name", "显示姓名", None),
                      ("password", "密码（至少 8 个字符）", None),
                      ("role", "角色", {label: key for key, label in ROLES.items()}),
                      ("student_id", "学生账号关联档案", {"无": None, **self.options("students")})]

            def save(values):
                self.service.create_account(self.actor, **values)
                page.refresh()

            edit_dialog(page, "新增账号", fields, save)

        def edit():
            row = page.selected()
            fields = [("username", "登录账号", None), ("name", "显示姓名", None),
                      ("password", "新密码（留空保留）", None),
                      ("active", "状态", {"启用": 1, "停用": 0})]

            def save(values):
                self.service.update_account(self.actor, row["id"], **values)
                page.refresh()

            edit_dialog(page, "编辑账号", fields, save, row)

        def remove():
            row = page.selected()
            if messagebox.askyesno("删除登录账号", f"确认删除账号「{row['username']}」？",
                                   parent=page, default="no"):
                self.service.delete_account(self.actor, row["id"])
                page.refresh()

        page.button("新增账号", create, primary=True)
        page.button("编辑 / 重置密码 / 停用", edit)
        page.button("删除账号", remove)
        page.refresh()

    def sections_page(self):
        def load():
            sections = self.service.sections(self.actor, self.term, keyword=page.value("keyword", ""),
                                             category=page.value("category", ""))
            state = page.value("state")
            return [section_display(row) for row in sections if not state or row["state"] == state]

        columns = SECTION_COLUMNS if self.actor.role != "student" else SECTION_COLUMNS[:-2]
        page = self.table(columns, load)
        categories = sorted({row["category"] for row in self.service.catalog(self.actor, "courses")})
        page.choice("category", "类别", {"全部类别": "", **{item: item for item in categories}}, width=12)
        if self.actor.role != "student":
            page.choice("state", "状态", {"全部状态": None, **{v: k for k, v in SECTION_STATES.items()}},
                        width=11)
        page.search()

        def propose(row=None):
            fields = [
                ("course_id", "课程", self.options("courses")), ("code", "教学班编号", None),
                ("room_id", "教室", self.options("rooms")), ("capacity", "容量", None),
                ("weekday", "固定上课日", {day: index for index, day in enumerate(WEEKDAYS, 1)}),
                ("first", "开始节次（1–10）", None), ("last", "结束节次（1–10）", None),
            ]

            def save(values):
                self.service.propose(self.actor, dict(values, term_id=self.term),
                                     section_id=row["id"] if row else None)
                page.refresh()

            edit_dialog(page, "修改申请" if row else "提交教学班申请", fields, save, row)

        if self.actor.role == "admin":
            page.button("通过并发布", lambda: self._review_selected(page, self.service.review_section, True),
                        primary=True)
            page.button("退回申请", lambda: self._review_selected(page, self.service.review_section, False))
            page.button("刷新", page.refresh)
        elif self.actor.role == "teacher":
            page.button("申请开课", propose, primary=True)
            page.button("修改并重新提交", lambda: propose(page.selected()))
        else:
            def enroll():
                row = page.selected()
                self.service.enroll(self.actor, row["id"])
                page.refresh()
                page.message.set(f"已选课 · {row['code']} {row['course']}")

            page.button("确认选课", enroll, primary=True)
        page.refresh()

    def _review_selected(self, page, review, approve):
        record = page.selected()
        if approve:
            review(self.actor, record["id"], True, expected=record)
            page.refresh()
            page.message.set("已通过并发布。")
            return

        def save(values):
            review(self.actor, record["id"], False, values["note"], expected=record)
            page.refresh()
            page.message.set("已退回，提交人可以查看原因。")

        edit_dialog(page, "填写退回原因", [("note", "原因", None)], save)

    def schedule_page(self):
        teacher = self.actor.role == "teacher"

        def load():
            if teacher and page.value("mode") == "calendar":
                rows = self.service.calendar(self.actor, self.term)
            else:
                rows = self.service.schedule(self.actor, self.term)
            return [dict(row, slot=slot_text(row), edit_state="录分已锁定" if row.get("locked") else "已选")
                    for row in rows]

        columns = [("course", "课程", 160), ("code", "教学班", 100),
                   ("slot", "时间", 140), ("room", "教室", 125)]
        if teacher:
            columns.insert(0, ("date", "上课日期", 120))
        else:
            columns.extend((("teacher", "教师", 90), ("edit_state", "状态", 120)))
        page = self.table(columns, load)
        if teacher:
            page.choice("mode", "查看", {"教学日历": "calendar", "每周授课计划": "weekly"})
        else:
            def withdraw():
                row = page.selected()
                if messagebox.askyesno("退课", f"确认退出 {row['course']} {row['code']}？",
                                       parent=page, default="no"):
                    self.service.withdraw(self.actor, row["id"])
                    page.refresh()
                    page.message.set("已退课。")

            def switch():
                row = page.selected()
                if row["locked"]:
                    raise RuleError("已经开始录分，选课记录已锁定。")
                sections = self.service.sections(self.actor, self.term)
                current = next(section for section in sections if section["id"] == row["section_id"])
                options = {f"{s['code']} · {slot_text(s)} · 余 {s['capacity'] - s['taken']}": s["id"]
                           for s in sections if s["course_id"] == current["course_id"]
                           and s["id"] != current["id"]}
                if not options:
                    raise RuleError("本学期没有可改选的同课程教学班。")

                def save(values):
                    self.service.enroll(self.actor, values["target"], replace_id=row["id"])
                    page.refresh()
                    page.message.set("已改选。")

                edit_dialog(page, "改选教学班", [("target", "目标教学班", options)], save)

            page.button("改选同课程教学班", switch, primary=True)
            page.button("退课", withdraw)
        page.refresh()

    def roster_page(self):
        def load():
            section = page.value("section")
            return [grade_display(row) for row in self.service.roster(self.actor, section)] if section else []

        page = self.table((("student_no", "学号", 105), ("student", "姓名", 110),
                           ("class_name", "行政班", 145), ("mark", "成绩", 90),
                           ("status", "状态", 95), ("note", "退回意见", 240)), load)
        options = {f"{row['code']} · {row['course']}": row["id"]
                   for row in self.service.schedule(self.actor, self.term)}
        page.choice("section", "教学班", options, width=34)

        def enter():
            row = page.selected()
            initial = {"attended": row["state"] is None or row["score"] is not None,
                       "score": row["score"]}

            def save(values):
                self.service.save_grade(self.actor, row["id"], values["score"] if values["attended"] else None)
                page.refresh()
                page.message.set("已保存为草稿，请提交审核。")

            edit_dialog(page, f"录入成绩 · {row['student']}", [
                ("attended", "考试状态", {"实考": True, "缺考": False}),
                ("score", "成绩（0–100，缺考可空）", None),
            ], save, initial)

        def submit():
            self.service.submit_grade(self.actor, page.selected()["id"])
            page.refresh()
            page.message.set("成绩已提交教务审核。")

        page.button("录入 / 修改", enter, primary=True)
        page.button("提交选中成绩审核", submit)
        page.refresh()
        if not options:
            page.message.set("本学期还没有已发布的教学班。")

    def review_page(self):
        page = self.table(GRADE_COLUMNS[:-1], lambda: [
            grade_display(row) for row in self.service.pending_grades(self.actor, self.term)
        ])
        page.button("通过并发布", lambda: self._review_selected(page, self.service.review_grade, True), primary=True)
        page.button("退回成绩", lambda: self._review_selected(page, self.service.review_grade, False))
        page.button("刷新", page.refresh)
        page.refresh()

    def grades_page(self):
        def filters():
            return dict(class_id=page.value("class"), course_id=page.value("course"),
                        keyword=page.value("keyword", ""))

        def load():
            page.loaded_filters = filters()
            rows = self.service.grade_rows(self.actor, self.term, **page.loaded_filters)
            stats = summarize(rows)
            show = lambda value: "—" if value is None else f"{value:.2f}"
            stats_label.set(f"实考 {stats.count} ｜ 缺考 {stats.absent} ｜ 平均 {show(stats.average)} ｜ "
                            f"最低 {show(stats.minimum)} ｜ 最高 {show(stats.maximum)} ｜ "
                            f"及格率 {show(stats.pass_rate)}{'%' if stats.pass_rate is not None else ''}")
            return [grade_display(row) for row in rows]

        stats_label = tk.StringVar(self.body)
        ttk.Label(self.body, textvariable=stats_label, style="Surface.TLabel").pack(anchor="w", pady=(1, 13))
        page = self.table(GRADE_COLUMNS, load)
        if self.actor.role != "student":
            page.choice("class", "班级", {"全部班级": None, **self.options("classes")}, width=18)
        page.choice("course", "课程", {"全部课程": None, **self.options("courses")}, width=20)
        if self.actor.role != "student":
            page.search(label="学号 / 姓名")

        def distribution():
            if not page.rows:
                raise RuleError("当前筛选结果没有已发布成绩。")
            draw_summary(page, page.rows)

        def warnings():
            rows = self.service.warnings(self.actor, self.term, **page.loaded_filters)
            popup = tk.Toplevel(page)
            popup.title("学情预警")
            popup.geometry("800x380")
            content = TablePage(popup, (
                ("student_no", "学号", 95), ("student", "姓名", 90),
                ("courses", "低于 60 分的课程", 240), ("advice", "复习建议", 335),
            ), lambda: rows)
            content.pack(fill="both", expand=True, padx=12, pady=12)
            content.refresh()

        def export():
            if not page.rows:
                raise RuleError("当前筛选结果没有可导出的成绩。")
            path = filedialog.asksaveasfilename(parent=page, title="导出成绩", defaultextension=".csv",
                                                initialfile="成绩单.csv", filetypes=[("CSV 文件", "*.csv")])
            if path:
                self.service.export_grades(self.actor, path, self.term, **page.loaded_filters)
                page.message.set("已导出当前查询结果。")

        page.button("查看分布图", distribution, primary=True)
        page.button("学情预警", warnings)
        page.button("导出 CSV", export)
        page.refresh()

    def reports_page(self):
        selector = ttk.Frame(self.body, style="Surface.TFrame")
        selector.pack(fill="x", pady=(0, 10))
        mode = tk.StringVar(self.body, "enrollment")
        for key, label in (("enrollment", "选课统计"), ("rooms", "教室利用率")):
            ttk.Radiobutton(selector, text=label, value=key, variable=mode,
                            command=lambda: render()).pack(side="left", padx=(0, 18))

        def render():
            if self.page:
                self.page.destroy()
            if mode.get() == "enrollment":
                def load():
                    return self.service.enrollment_report(self.actor, self.term)

                columns = (("faculty", "学院", 160), ("major", "专业", 150),
                           ("category", "课程类别", 140), ("students", "选课人数", 100),
                           ("enrollments", "选课人次", 100))
            else:
                def load():
                    return [dict(row, percentage=f"{row['rate']:.2f}%")
                            for row in self.service.room_report(self.actor, self.term)]

                columns = (("room", "教室", 170), ("used", "每周已排节次", 150),
                           ("slots", "每周可用节次", 150), ("percentage", "利用率", 120))
            page = self.table(columns, load)

            def chart():
                if not page.rows:
                    raise RuleError("当前学期没有可绘制的数据。")
                if mode.get() == "rooms":
                    bar_chart(page, "教室每周利用率", [r["room"] for r in page.rows],
                              [r["rate"] for r in page.rows], unit="利用率（%）", limit=110)
                else:
                    bar_chart(page, "各专业与类别的选课人数",
                              [f"{r['faculty']}\n{r['major']}\n{r['category']}" for r in page.rows],
                              [r["students"] for r in page.rows])

            page.button("查看图表", chart, primary=True)
            page.refresh()

        render()
