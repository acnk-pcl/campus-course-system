import argparse
import subprocess
import sys
import venv
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="创建教务系统的 Python 虚拟环境")
    parser.add_argument("--reuse-packages", action="store_true",
                        help="在已安装 Matplotlib 的环境中复用本机依赖")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        parser.exit(1, "此项目需要 Python 3.12 或更高版本。\n")
    try:
        import tkinter

        tkinter.Tcl()
    except ImportError as error:
        parser.exit(1, f"请使用带 Tcl/Tk 的 Python。\n{error}\n")
    except tkinter.TclError as error:
        parser.exit(1, f"此 Python 无法初始化 Tcl/Tk。\n{error}\n")

    project = Path(__file__).resolve().parent
    env = project / ".venv"
    venv.EnvBuilder(with_pip=True, system_site_packages=args.reuse_packages).create(env)
    python = env / "Scripts" / "python.exe"
    subprocess.run([python, "-m", "pip", "install", "-r", project / "requirements.txt"],
                   cwd=project, check=True)
    subprocess.run([python, "-m", "campus", "--check"], cwd=project, check=True)
    print("安装完成。运行 start.cmd，或运行 start.cmd --demo 打开演示库。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"安装未完成：{error}", file=sys.stderr)
        raise SystemExit(1) from error
