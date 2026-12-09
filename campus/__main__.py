import argparse
import os
import sqlite3
import sys
from pathlib import Path

from .core import Campus, RuleError
from .demo import create_demo


PROJECT = Path(__file__).resolve().parents[1]


def desktop(database_path, *, demo=False, check=False):
    os.environ.setdefault("MPLCONFIGDIR", str(PROJECT / "data" / ".matplotlib"))
    try:
        import tkinter as tk
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # 验证 Tk 图表后端
    except ImportError as error:
        raise RuleError("缺少 Tkinter 或 Matplotlib，请先执行 pip install -r requirements.txt。") from error
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise RuleError(f"桌面窗口无法启动。请确认 Python 已安装 Tcl/Tk。\n{error}") from error
    try:
        root.withdraw()
        if check:
            print(f"环境检查通过：Python {sys.version.split()[0]}、Tk {tk.TkVersion}、SQLite {sqlite3.sqlite_version}。")
            return
        from .ui import CampusWindow

        if demo and not database_path.exists():
            create_demo(database_path)
        CampusWindow(root, Campus(database_path), demo=demo)
        root.deiconify()
        root.mainloop()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass  # 用户关闭主窗口时，Tk 已经销毁。


def main(argv=None):
    parser = argparse.ArgumentParser(description="教务选课与学情分析系统")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--db", type=Path, help="指定正式数据库")
    mode.add_argument("--demo", type=Path, nargs="?", const=PROJECT / "data" / "demo.db",
                      help="启动演示库，文件不存在时自动生成")
    mode.add_argument("--init-demo", type=Path, help="生成一份新的演示库")
    mode.add_argument("--check", action="store_true", help="检查桌面运行环境")
    args = parser.parse_args(argv)
    try:
        if args.init_demo:
            print(f"已生成演示库：{create_demo(args.init_demo)}")
        else:
            path = args.demo or args.db or PROJECT / "data" / "campus.db"
            desktop(path, demo=args.demo is not None, check=args.check)
    except (RuleError, OSError, sqlite3.Error) as error:
        print(f"操作未完成：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
