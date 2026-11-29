import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from campus.core import Campus
from campus.demo import DEMO_PASSWORD, create_demo
from campus.ui import CampusWindow, draw_summary


class DesktopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import tkinter as tk
            import matplotlib  # noqa: F401
        except ImportError as error:
            raise unittest.SkipTest(str(error)) from error
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(str(error)) from error
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)

    @staticmethod
    def click(parent, label):
        for widget in parent.winfo_children():
            if widget.winfo_class() == "TButton" and widget.cget("text") == label:
                widget.invoke()
                return
        raise AssertionError(f"未找到按钮 {label}")

    @staticmethod
    def select(window, key, value):
        page = window.page
        index = next(i for i, row in enumerate(page.rows) if row[key] == value)
        page.tree.selection_set(str(index))

    def test_demonstration_through_desktop_buttons(self):
        with tempfile.TemporaryDirectory() as directory:
            path = create_demo(Path(directory) / "demo.db")
            app = Campus(path)
            window = CampusWindow(self.root, app, demo=True)

            def login(username, next_page):
                if window.actor:
                    window.logout()
                panel = window.screen.winfo_children()[0]
                username_entry, password_entry = [item for item in panel.winfo_children()
                                                  if item.winfo_class() == "TEntry"]
                username_entry.insert(0, username)
                password_entry.insert(0, DEMO_PASSWORD)
                self.click(panel, "登录")
                window.navigation[next_page].invoke()

            try:
                login("admin", "sections")
                self.select(window, "code", "CS102-B")
                self.click(window.page.actions, "通过并发布")
                login("student", "choose")
                self.select(window, "code", "CS102-B")
                self.click(window.page.actions, "确认选课")
                window.navigation["schedule"].invoke()
                self.assertEqual([row["code"] for row in window.page.rows], ["CS102-B"])

                login("teacher", "roster")
                window.page.set_filter("section", "CS102-B · 数据库基础")
                window.page.refresh()
                self.select(window, "student_no", "250100")
                errors = []

                def enter_score():
                    dialog = next(child for child in window.page.winfo_children()
                                  if child.winfo_class() == "Toplevel")
                    try:
                        panel = dialog.winfo_children()[0]
                        field = next(child for child in panel.winfo_children()
                                     if child.winfo_class() == "TEntry")
                        field.insert(0, "82.5")
                        self.click(panel.winfo_children()[-1], "确认")
                        if dialog.winfo_exists():
                            raise AssertionError("成绩弹窗未成功保存")
                    except Exception as error:
                        errors.append(error)
                        if dialog.winfo_exists():
                            dialog.destroy()

                self.root.after(0, enter_score)
                self.click(window.page.actions, "录入 / 修改")
                if errors:
                    raise errors[0]
                self.select(window, "student_no", "250100")
                self.click(window.page.actions, "提交选中成绩审核")

                login("admin", "review")
                self.select(window, "student_no", "250100")
                self.click(window.page.actions, "通过并发布")
                login("student", "grades")
                self.assertEqual([row["score"] for row in window.page.rows], [82.5])
                output = Path(directory) / "成绩.csv"
                with patch("campus.ui.filedialog.asksaveasfilename", return_value=str(output)):
                    self.click(window.page.actions, "导出 CSV")
                self.assertIn("250100", output.read_text(encoding="utf-8-sig"))

                reopened = Campus(path)
                student = reopened.login("student", DEMO_PASSWORD)
                term = reopened.catalog(student, "terms")[0]["id"]
                self.assertEqual([row["score"] for row in reopened.grade_rows(student, term)], [82.5])
            finally:
                window.logout()

    def test_roles_grade_filters_and_matplotlib_canvas(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Campus(create_demo(Path(directory) / "demo.db"))
            window = CampusWindow(self.root, app)
            try:
                for username, page in (("admin", "reports"), ("teacher", "roster"),
                                       ("student", "choose")):
                    window.show_workspace(app.login(username, DEMO_PASSWORD))
                    window.open_page(page)
                    self.root.update_idletasks()
                    self.assertTrue(window.page.rows)
                    window.logout()
                window.show_workspace(app.login("admin", DEMO_PASSWORD))
                window.open_page("grades")
                window.page.set_filter("course", "Python 程序设计 [CS101]")
                window.page.refresh()
                self.assertEqual(len(window.page.rows), 5)
                graph = draw_summary(self.root, window.page.rows)
                try:
                    self.root.update_idletasks()
                    self.assertEqual(len(graph.winfo_children()), 1)
                finally:
                    graph.destroy()
            finally:
                window.logout()
