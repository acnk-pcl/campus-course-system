# 教务选课与学情分析系统

面向《面向对象程序设计实训》的 X2＋X3 单机项目。教务、教师和学生通过各自账号在同一个桌面程序中完成排课、选课、成绩审核与学情分析。

## Windows 启动

安装带 Tcl/Tk 的 Python 3.12，在本目录打开 PowerShell，以普通用户身份运行。

```powershell
.\setup.cmd
.\start.cmd --demo
```

安装脚本创建 `.venv` 并安装 Matplotlib。可以用 `.\start.cmd --check` 单独检查环境。如果 Python 不在命令搜索路径中，可以明确指定它。

```powershell
.\setup.cmd "C:\实际安装路径\python.exe"
```

在已有 Matplotlib 的环境中可以通过 `--reuse-packages` 复用本机依赖。例如，本次验收使用的本机环境可以运行 `.\setup.cmd D:\anaconda\python.exe --reuse-packages`。首次使用一般网络安装时保留默认隔离方式。

## 正式库与演示库

| 命令 | 用途 |
| --- | --- |
| `.\start.cmd` | 打开正式库 `data\campus.db`，首次启动时创建教务账号 |
| `.\start.cmd --demo` | 打开独立演示库 `data\demo.db`，文件不存在时生成示例数据 |
| `.\start.cmd --demo data\demo-02.db` | 用新文件名开始下一次演示 |
| `.\start.cmd --init-demo data\demo-03.db` | 生成演示库并退出，已有同名文件时返回错误 |

| 演示账号 | 角色 | 密码 |
| --- | --- | --- |
| `admin` | 教务 | `CampusDemo26` |
| `teacher`、`teacher2` | 教师 | `CampusDemo26` |
| `student` | 学生林小舟，学号 `250100` | `CampusDemo26` |
| `sample1` | 学生刘雨，学号 `250101`，已有学情预警 | `CampusDemo26` |

SQLite 数据库保存在本机。需要留存数据时，在关闭程序后复制相应的 `.db` 文件。删除学生登录账号会保留档案与成绩。已有教学班的教师账号可以停用，以便继续查阅历史记录。

## 测试与材料

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

- [答辩演示清单](docs/demo.md)
- [实训报告](docs/report.md)
- [实训日志与分工表](docs/log-and-roles.md)
