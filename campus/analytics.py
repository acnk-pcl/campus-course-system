import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory


BANDS = ("0–59", "60–69", "70–79", "80–89", "90–100")


@dataclass(frozen=True)
class Summary:
    count: int
    absent: int
    average: float | None
    minimum: float | None
    maximum: float | None
    pass_rate: float | None
    distribution: tuple[int, ...]


def rank_grades(rows):
    ranked = [dict(row, rank=None) for row in rows]
    groups = defaultdict(list)
    for row in ranked:
        if row["score"] is not None:
            groups[row["term_id"], row["class_id"], row["course_id"]].append(row)

    for group in groups.values():
        last_score = None
        for position, row in enumerate(sorted(group, key=lambda item: -item["score"]), 1):
            if row["score"] != last_score:
                rank = position
                last_score = row["score"]
            row["rank"] = rank
    return ranked


def summarize(rows):
    scores = [row["score"] for row in rows if row["score"] is not None]
    distribution = [0] * len(BANDS)
    for score in scores:
        band = 0 if score < 60 else min(4, int(score) // 10 - 5)
        distribution[band] += 1
    return Summary(
        len(scores), len(rows) - len(scores),
        mean(scores) if scores else None, min(scores, default=None), max(scores, default=None),
        sum(score >= 60 for score in scores) / len(scores) * 100 if scores else None,
        tuple(distribution),
    )


def learning_warnings(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["score"] is not None and row["score"] < 60:
            groups[row["term_id"], row["student_id"]].append(row)
    return [
        {
            "student_id": student_id,
            "student_no": grades[0]["student_no"],
            "student": grades[0]["student"],
            "courses": "、".join(grade["course"] for grade in grades),
            "advice": "复盘上述课程的错题，联系任课教师制定补习计划。",
        }
        for (_, student_id), grades in groups.items() if len(grades) >= 2
    ]


def write_grade_csv(path, rows):
    def safe_cell(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    path = Path(path)
    with TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / "grades.csv"
        with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("学期", "学号", "姓名", "行政班", "课程", "教学班", "成绩", "排名"))
            for row in rows:
                writer.writerow(map(safe_cell, (
                    row["term"], row["student_no"], row["student"], row["class_name"],
                    row["course"], row["section"], "缺考" if row["score"] is None else row["score"],
                    row["rank"],
                )))
        temporary.replace(path)
