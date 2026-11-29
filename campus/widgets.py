import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from .storage import RuleError


EXPECTED_ERRORS = (RuleError, OSError, sqlite3.Error)
BG = "#eef3f7"
INK = "#182b3b"
MUTED = "#526477"
ACCENT = "#08675f"
SIDEBAR = "#152a38"
WHITE = "#ffffff"


def install_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    root.option_add("*Font", "TkDefaultFont")
    style.configure(".", font=("Microsoft YaHei UI", 10), foreground=INK)
    style.configure("Surface.TFrame", background=WHITE)
    style.configure("Screen.TFrame", background=BG)
    style.configure("Surface.TLabel", foreground=INK, background=WHITE)
    style.configure("Quiet.TLabel", foreground=MUTED, background=WHITE)
    style.configure("Heading.TLabel", font=("Microsoft YaHei UI", 19, "bold"), background=WHITE)
    style.configure("TButton", padding=(12, 7))
    style.configure("Accent.TButton", background=ACCENT, foreground=WHITE, bordercolor=ACCENT)
    style.map("Accent.TButton", background=[("active", "#0a7a70"), ("disabled", "#a7b8b6")],
              foreground=[("disabled", WHITE)])
    style.configure("Treeview", rowheight=31, fieldbackground=WHITE, background=WHITE, borderwidth=0)
    style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 10, "bold"),
                    background=BG, foreground=INK, padding=(7, 7))
    style.map("Treeview", background=[("selected", "#cceae3")], foreground=[("selected", INK)])


class TablePage(ttk.Frame):
    def __init__(self, parent, columns, loader):
        super().__init__(parent, style="Surface.TFrame")
        self.loader = loader
        self.rows = []
        self.inputs = {}
        self.choices = {}
        self.states = {}
        self.filter_bar = ttk.Frame(self, style="Surface.TFrame")
        self.filter_bar.pack(fill="x", pady=(0, 9))
        self.actions = ttk.Frame(self, style="Surface.TFrame")
        self.actions.pack(fill="x", pady=(0, 9))
        table = ttk.Frame(self, style="Surface.TFrame")
        table.pack(fill="both", expand=True)
        self.columns = [column[0] for column in columns]
        self.tree = ttk.Treeview(table, columns=self.columns, show="headings", selectmode="browse")
        vertical = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        for key, label, width in columns:
            self.tree.heading(key, text=label, anchor="w")
            self.tree.column(key, width=width, minwidth=min(width, 65), anchor="w")
        self.tree.tag_configure("stripe", background="#f5f8fa")
        self.message = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.message, style="Quiet.TLabel").pack(anchor="w", pady=(7, 0))

    def choice(self, key, label, options, *, width=19):
        if not options:
            return
        self.choices[key] = options
        value = tk.StringVar(value=next(iter(options)))
        self.inputs[key] = value
        ttk.Label(self.filter_bar, text=label, style="Surface.TLabel").pack(side="left", padx=(0, 5))
        widget = ttk.Combobox(self.filter_bar, textvariable=value, values=tuple(options),
                              state="readonly", width=width)
        widget.pack(side="left", padx=(0, 12))
        widget.bind("<<ComboboxSelected>>", lambda _: self.refresh())

    def search(self, key="keyword", label="关键词", width=17):
        value = tk.StringVar()
        self.inputs[key] = value
        ttk.Label(self.filter_bar, text=label, style="Surface.TLabel").pack(side="left", padx=(0, 5))
        entry = ttk.Entry(self.filter_bar, textvariable=value, width=width)
        entry.pack(side="left", padx=(0, 8))
        entry.bind("<Return>", lambda _: self.refresh())
        ttk.Button(self.filter_bar, text="查询", command=self.refresh).pack(side="left")

    def set_filter(self, key, value):
        self.inputs[key].set(value)

    def value(self, key, default=None):
        if key not in self.inputs:
            return default
        text = self.inputs[key].get()
        return self.choices[key].get(text) if key in self.choices else text.strip()

    def button(self, label, callback, *, primary=False):
        def run():
            try:
                callback()
            except EXPECTED_ERRORS as error:
                messagebox.showerror("操作未完成", str(error), parent=self)

        ttk.Button(self.actions, text=label, command=run,
                   style="Accent.TButton" if primary else "TButton").pack(side="left", padx=(0, 8))

    def selected(self):
        selected = self.tree.selection()
        if not selected:
            raise RuleError("请先选择表格中的一条记录。")
        return self.rows[int(selected[0])]

    def refresh(self):
        try:
            rows = self.loader()
        except EXPECTED_ERRORS as error:
            self.rows = []
            self.tree.delete(*self.tree.get_children())
            self.message.set(str(error))
            return
        self.rows = rows
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(rows):
            values = [row.get(key) if row.get(key) is not None else "" for key in self.columns]
            self.tree.insert("", "end", iid=str(index), values=values,
                             tags=("stripe",) if index % 2 else ())
        self.message.set(f"共 {len(rows)} 条记录" if rows else "当前条件下没有记录。")


def edit_dialog(parent, title, fields, save, initial=None):
    initial = initial or {}
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.resizable(False, False)
    content = ttk.Frame(dialog, padding=20, style="Surface.TFrame")
    content.pack(fill="both", expand=True)
    variables = {}
    first_widget = None
    for index, (key, label, options) in enumerate(fields):
        ttk.Label(content, text=label, style="Surface.TLabel").grid(
            row=index, column=0, padx=(0, 14), pady=5, sticky="w")
        prior = initial.get(key, "")
        value = tk.StringVar(dialog)
        if options is None:
            value.set("" if prior is None else prior)
            widget = ttk.Entry(content, textvariable=value, width=31,
                               show="•" if key == "password" else "")
        else:
            label_value = next((name for name, stored in options.items() if stored == prior),
                               next(iter(options), ""))
            value.set(label_value)
            widget = ttk.Combobox(content, textvariable=value, values=tuple(options),
                                  width=29, state="readonly")
        widget.grid(row=index, column=1, pady=5, sticky="ew")
        if first_widget is None:
            first_widget = widget
        variables[key] = value, options

    status = tk.StringVar(dialog)
    ttk.Label(content, textvariable=status, wraplength=350, style="Quiet.TLabel").grid(
        row=len(fields), columnspan=2, sticky="w", pady=(7, 6))
    controls = ttk.Frame(content, style="Surface.TFrame")
    controls.grid(row=len(fields) + 1, columnspan=2, sticky="e")

    def submit():
        values = {
            key: variable.get() if options is None else options.get(variable.get())
            for key, (variable, options) in variables.items()
        }
        try:
            save(values)
        except EXPECTED_ERRORS as error:
            status.set(str(error))
        else:
            dialog.destroy()

    ttk.Button(controls, text="取消", command=dialog.destroy).pack(side="left", padx=(0, 8))
    ttk.Button(controls, text="确认", command=submit, style="Accent.TButton").pack(side="left")
    dialog.bind("<Return>", lambda _: submit())
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()
    if first_widget:
        first_widget.focus_set()
    parent.wait_window(dialog)
