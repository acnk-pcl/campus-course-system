import csv
import tempfile
import unittest
from pathlib import Path

from campus.analytics import rank_grades, summarize
from campus.core import Campus, RuleError
from campus.demo import DEMO_PASSWORD, seed_demo


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.baseline = Path(cls.temp.name) / "baseline.db"
        cls.ids = seed_demo(Campus(cls.baseline))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "work.db"
        self.path.write_bytes(self.baseline.read_bytes())
        self.app = Campus(self.path)
        self.admin = self.app.login("admin", DEMO_PASSWORD)
        self.teacher = self.app.login("teacher", DEMO_PASSWORD)
        self.other_teacher = self.app.login("teacher2", DEMO_PASSWORD)
        self.student = self.app.login("student", DEMO_PASSWORD)

    def test_bootstrap_only_on_empty_database(self):
        fresh = Campus(self.path.with_name("fresh.db"))
        self.assertTrue(fresh.needs_setup())
        fresh.bootstrap("office", "教务员", "new-password")
        self.assertEqual(fresh.login("office", "new-password").role, "admin")
        with self.assertRaises(RuleError):
            fresh.bootstrap("office2", "另一位教务员", "new-password")
        with self.assertRaises(RuleError):
            fresh.login("office", "wrong-password")

    def test_teacher_and_room_schedule_conflict(self):
        base = dict(term_id=self.ids["term"], course_id=self.ids["python"],
                    code="冲突班", weekday=1, first=1, last=2, capacity=2)
        same_teacher = self.app.propose(self.teacher, {**base, "room_id": self.ids["room2"]})
        with self.assertRaisesRegex(RuleError, "教师.*冲突"):
            self.app.review_section(self.admin, same_teacher, True)
        same_room = self.app.propose(
            self.other_teacher, {**base, "code": "教室冲突班", "room_id": self.ids["room1"]})
        with self.assertRaisesRegex(RuleError, "教室.*冲突"):
            self.app.review_section(self.admin, same_room, True)

    def test_full_target_preserves_original_enrollment(self):
        original = self.app.enroll(self.student, self.ids["regular"])
        with self.assertRaisesRegex(RuleError, "满"):
            self.app.enroll(self.student, self.ids["full"], replace_id=original)
        self.assertEqual([row["id"] for row in self.app.schedule(self.student, self.ids["term"])],
                         [original])

    def test_conflict_repeat_and_successful_switch(self):
        original = self.app.enroll(self.student, self.ids["regular"])
        with self.assertRaisesRegex(RuleError, "冲突"):
            self.app.enroll(self.student, self.ids["overlap"])
        with self.assertRaisesRegex(RuleError, "重复"):
            self.app.enroll(self.student, self.ids["alternate"])
        replacement = self.app.enroll(self.student, self.ids["alternate"], replace_id=original)
        self.app.withdraw(self.student, replacement)
        self.assertEqual(self.app.schedule(self.student, self.ids["term"]), [])

    def test_grade_review_permissions_and_persistence(self):
        enrollment = self.app.enroll(self.student, self.ids["regular"])
        with self.assertRaises(RuleError):
            self.app.save_grade(self.other_teacher, enrollment, 82)
        with self.assertRaises(RuleError):
            self.app.save_grade(self.student, enrollment, 82)
        self.app.save_grade(self.teacher, enrollment, 0)
        with self.assertRaisesRegex(RuleError, "锁定"):
            self.app.withdraw(self.student, enrollment)
        self.app.submit_grade(self.teacher, enrollment)
        self.assertEqual(self.app.grade_rows(self.student, self.ids["term"]), [])
        self.app.review_grade(self.admin, enrollment, False, "请复核")
        roster = self.app.roster(self.teacher, self.ids["regular"])
        self.assertEqual(next(row for row in roster if row["id"] == enrollment)["note"], "请复核")
        self.app.save_grade(self.teacher, enrollment, 82.5)
        self.app.submit_grade(self.teacher, enrollment)
        self.app.review_grade(self.admin, enrollment, True)
        reopened = Campus(self.path)
        actor = reopened.login("student", DEMO_PASSWORD)
        grades = reopened.grade_rows(actor, self.ids["term"])
        self.assertEqual([(row["id"], row["score"]) for row in grades], [(enrollment, 82.5)])

    def test_student_cannot_use_another_students_id(self):
        with self.assertRaises(RuleError):
            self.app.grade_rows(self.student, self.ids["term"], student_id=self.ids["sample_student"])
        with self.assertRaises(RuleError):
            self.app.review_section(self.student, self.ids["regular"], True)

    def test_filtered_export_matches_rows_and_ranks(self):
        filters = dict(class_id=self.ids["class"], course_id=self.ids["python"])
        grades = self.app.grade_rows(self.admin, self.ids["term"], **filters)
        output = self.path.with_suffix(".csv")
        self.app.export_grades(self.admin, output, self.ids["term"], **filters)
        with output.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([row["学号"] for row in rows], [row["student_no"] for row in grades])
        self.assertEqual([row["排名"] for row in rows],
                         [str(row["rank"] or "") for row in grades])
        self.assertEqual([row["学号"] for row in rows if row["成绩"] == "缺考"], ["250105"])

    def test_export_cannot_overwrite_database(self):
        before = self.path.read_bytes()
        with self.assertRaisesRegex(RuleError, "CSV|数据库"):
            self.app.export_grades(self.admin, self.path, self.ids["term"])
        self.assertEqual(self.path.read_bytes(), before)

    def test_delete_unused_account_preserves_student_profile(self):
        record_id = self.app.save_catalog(self.admin, "students", dict(
            number="NO-NEW", name="新学生", class_id=self.ids["class"],
        ))
        account_id = self.app.create_account(
            self.admin, "temporary", "新学生", "temporary-password", "student", record_id,
        )
        self.app.delete_account(self.admin, account_id)
        with self.assertRaises(RuleError):
            self.app.login("temporary", "temporary-password")
        self.assertEqual(self.app.catalog(self.admin, "students", keyword="新学生")[0]["id"], record_id)
        with self.assertRaises(RuleError):
            self.app.delete_account(self.admin, self.teacher.id)
        with self.assertRaises(RuleError):
            self.app.delete_account(self.admin, self.admin.id)

    def test_student_profile_search_by_student_number(self):
        rows = self.app.catalog(self.admin, "students", keyword="250101")
        self.assertEqual([(row["number"], row["name"]) for row in rows], [("250101", "刘雨")])

    def test_review_rejects_changed_application_and_grade(self):
        proposal = dict(term_id=self.ids["term"], course_id=self.ids["python"],
                        room_id=self.ids["room1"], code="新开课", weekday=5, first=7, last=8, capacity=15)
        section = self.app.propose(self.teacher, proposal)
        seen = next(row for row in self.app.sections(self.admin, self.ids["term"]) if row["id"] == section)
        self.app.propose(self.teacher, dict(proposal, capacity=16), section_id=section)
        with self.assertRaisesRegex(RuleError, "刷新"):
            self.app.review_section(self.admin, section, True, expected=seen)
        enrollment = self.app.enroll(self.student, self.ids["regular"])
        self.app.save_grade(self.teacher, enrollment, None)
        self.app.submit_grade(self.teacher, enrollment)
        seen = self.app.pending_grades(self.admin, self.ids["term"])[0]
        self.app.review_grade(self.admin, enrollment, False, "复核")
        self.app.save_grade(self.teacher, enrollment, 92)
        self.app.submit_grade(self.teacher, enrollment)
        with self.assertRaisesRegex(RuleError, "刷新"):
            self.app.review_grade(self.admin, enrollment, True, expected=seen)

    def test_password_reset_revokes_other_window_session(self):
        other_window = Campus(self.path)
        old_session = other_window.login("teacher", DEMO_PASSWORD)
        self.app.update_account(self.admin, self.teacher.id, "陈老师", "new-password")
        with self.assertRaisesRegex(RuleError, "重新登录"):
            other_window.schedule(old_session, self.ids["term"])
        self.assertEqual(other_window.login("teacher", "new-password").role, "teacher")

    def test_reports_calendar_and_warning(self):
        self.assertTrue(self.app.enrollment_report(self.admin, self.ids["term"]))
        rooms = self.app.room_report(self.admin, self.ids["term"])
        room = next(row for row in rooms if row["id"] == self.ids["room1"])
        self.assertAlmostEqual(room["rate"], room["used"] / room["slots"] * 100)
        calendar = self.app.calendar(self.teacher, self.ids["term"])
        self.assertGreater(len(calendar), len(self.app.schedule(self.teacher, self.ids["term"])))
        warnings = self.app.warnings(self.admin, self.ids["term"])
        self.assertTrue(any(row["student_id"] == self.ids["sample_student"] for row in warnings))


class AnalyticsTest(unittest.TestCase):
    def test_score_summary_and_ties(self):
        data = [dict(term_id=1, class_id=1, course_id=1, score=score)
                for score in (0, 60, 60, 100, None)]
        ranked = rank_grades(data)
        self.assertEqual([row["rank"] for row in ranked], [4, 2, 2, 1, None])
        summary = summarize(ranked)
        self.assertEqual((summary.average, summary.minimum, summary.maximum), (55, 0, 100))
        self.assertEqual((summary.pass_rate, summary.absent), (75, 1))
        self.assertEqual(summary.distribution, (1, 2, 0, 0, 1))
        self.assertIsNone(summarize([]).average)
