from datetime import date

from .storage import RuleError


# 表名、列名和控件定义均来自此固定清单。
CATALOG = {
    "classes": ("行政班", (
        ("name", "班级"), ("faculty", "学院"), ("major", "专业"),
    )),
    "students": ("学生档案", (
        ("number", "学号"), ("name", "姓名"), ("class_id", "行政班"),
    )),
    "courses": ("课程", (
        ("code", "课程编号"), ("name", "课程名称"), ("category", "课程类别"),
    )),
    "terms": ("学期", (
        ("name", "学期名称"), ("starts", "开始日期 YYYY-MM-DD"), ("ends", "结束日期 YYYY-MM-DD"),
    )),
    "rooms": ("教室", (("name", "教室"), ("seats", "座位数"))),
}


def required(value, label):
    text = str(value).strip() if value is not None else ""
    if not text:
        raise RuleError(f"请填写{label}。")
    return text


def number(value, label, minimum=1, maximum=None):
    try:
        result = int(str(value).strip())
    except (TypeError, ValueError) as error:
        raise RuleError(f"{label}应为整数。") from error
    if result < minimum or (maximum is not None and result > maximum):
        bounds = f"{minimum} 至 {maximum}" if maximum is not None else f"至少 {minimum}"
        raise RuleError(f"{label}应为{bounds}。")
    return result


def catalog_values(table, values):
    fields = CATALOG[table][1]
    normalized = {key: required(values.get(key), label) for key, label in fields}
    if table == "students":
        normalized["class_id"] = number(normalized["class_id"], "行政班")
    if table == "rooms":
        normalized["seats"] = number(normalized["seats"], "座位数")
    if table == "terms":
        try:
            starts = date.fromisoformat(normalized["starts"])
            ends = date.fromisoformat(normalized["ends"])
        except ValueError as error:
            raise RuleError("日期格式为 YYYY-MM-DD。") from error
        if ends < starts:
            raise RuleError("结束日期不能早于开始日期。")
        normalized.update(starts=starts.isoformat(), ends=ends.isoformat())
    return normalized
