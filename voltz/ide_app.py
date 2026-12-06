"""A small, dependency-free IDE for Voltz, built with Tkinter.

Features:
  * syntax highlighting, line numbers and a current-line marker
  * open/save/new, an explorer for .voltz files, and the bundled examples
  * run the current buffer in a separate process with streaming output
  * stop a running program, or check syntax without running
  * keyboard shortcuts and a dark theme tuned for long sessions
"""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .errors import VoltzError, format_error
from .parser import Parser
from .runtime import is_frozen, resource_path
from .tokens import KEYWORDS

# ---------------------------------------------------------------------------
# Palette (Tokyo Night-ish)
# ---------------------------------------------------------------------------
BG = "#0b0e14"
PANEL = "#11151f"
PANEL_ALT = "#151a26"
EDITOR_BG = "#0e121b"
GUTTER_BG = "#0b0e14"
GUTTER_FG = "#3b4261"
FG = "#c0caf5"
MUTED = "#565f89"
BORDER = "#1f2433"
ACCENT = "#7aa2f7"
ACCENT_HOVER = "#8fb3ff"
GREEN = "#9ece6a"
ORANGE = "#e0af68"
PURPLE = "#bb9af7"
CYAN = "#7dcfff"
RED = "#f7768e"
COMMENT = "#565f89"
SELECTION = "#283457"
CURRENT_LINE = "#161b26"
HOVER = "#1b2130"

BUILTINS = {
    "print",
    "str",
    "int",
    "float",
    "type",
    "len",
    "range",
    "input",
    "clock",
    "window",
    "assert",
    "exit",
    "abs",
    "min",
    "max",
    "sum",
    "Math",
    "args",
}

WELCOME = """\
// Welcome to the Voltz IDE.
// Press F5 to run this buffer, Ctrl+S to save it.
// Open examples/gui/hello_window.voltz to open a desktop window.

fn greet(name) {
  return "hello, ${name}!";
}

print(greet("world"));
"""

TOKEN_RE = re.compile(
    r"(?P<comment>//[^\n]*|\#[^\n]*|/\*.*?\*/)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')"
    r"|(?P<number>\b\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?\b)"
    r"|(?P<ident>[^\W\d]\w*)"
    r"|(?P<op>==|!=|<=|>=|&&|\|\||=>|\*\*|\+=|-=|\*=|/=|%=|[-+*/%=<>!?:])",
    re.DOTALL,
)


def iter_tokens(source: str):
    """Yield ``(kind, offset, text)`` for syntax highlighting.

    Explicit syntax checking is the parser's job; this is a forgiving scanner
    that also works on half-typed code.
    """
    for match in TOKEN_RE.finditer(source):
        kind = match.lastgroup or "op"
        text = match.group()
        if kind == "ident":
            if text in KEYWORDS:
                kind = "keyword"
            elif text in BUILTINS:
                kind = "builtin"
            elif source[match.end() :].lstrip().startswith("("):
                kind = "function"
        yield kind, match.start(), text


def build_run_command(path: str | Path) -> list[str]:
    if is_frozen():
        return [sys.executable, str(path)]

    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe":
        candidate = executable.with_name("python.exe")
        if candidate.exists():
            executable = candidate
    return [str(executable), "-m", "voltz", str(path)]


class VoltzIDE:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.path: Path | None = None
        self.workspace = Path.cwd()
        self.dirty = False
        self._loading = False
        self._process: subprocess.Popen | None = None
        self._queue: queue.Queue | None = None
        self._temp_path: Path | None = None
        self._started = 0.0
        self._stopping = False

        self._make_fonts()
        self._configure_root()
        self._configure_styles()
        self._build_menu()
        self._build_toolbar()
        self._build_body()
        self._build_status()
        self._bind_shortcuts()
        self._set_content(WELCOME, None)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(120, self._place_sash)
        self.editor.focus_set()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _make_fonts(self) -> None:
        families = set(tkfont.families(self.root))
        mono_family = next(
            (
                family
                for family in (
                    "Cascadia Code",
                    "Cascadia Mono",
                    "Consolas",
                    "DejaVu Sans Mono",
                    "Courier New",
                )
                if family in families
            ),
            "Courier New",
        )
        ui_family = next(
            (
                family
                for family in ("Segoe UI", "Segoe UI Variable", "Helvetica")
                if family in families
            ),
            "TkDefaultFont",
        )

        self.mono = tkfont.Font(family=mono_family, size=11)
        self.mono_bold = tkfont.Font(family=mono_family, size=11, weight="bold")
        self.mono_italic = tkfont.Font(family=mono_family, size=11, slant="italic")
        self.mono_output = tkfont.Font(family=mono_family, size=10)
        self.ui = tkfont.Font(family=ui_family, size=9)
        self.ui_bold = tkfont.Font(family=ui_family, size=9, weight="bold")
        self.brand = tkfont.Font(family=ui_family, size=11, weight="bold")

    def _configure_root(self) -> None:
        self.root.configure(bg=BG)
        width, height = 1120, 760
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(820, 520)
        self.root.title("untitled.voltz - Voltz IDE")
        self.root.report_callback_exception = self._report_callback_exception

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            ".",
            background=BG,
            foreground=FG,
            fieldbackground=EDITOR_BG,
            bordercolor=BORDER,
            darkcolor=PANEL,
            lightcolor=PANEL,
            troughcolor=BG,
            focuscolor=ACCENT,
            font=self.ui,
        )
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG, font=self.ui)
        style.configure("Panel.TLabel", background=PANEL, foreground=FG, font=self.ui)
        style.configure(
            "Muted.TLabel", background=PANEL, foreground=MUTED, font=self.ui
        )
        style.configure(
            "Header.TLabel",
            background=PANEL,
            foreground=MUTED,
            font=self.ui_bold,
        )

        style.configure(
            "Tool.TButton",
            background=PANEL,
            foreground=FG,
            borderwidth=0,
            focusthickness=0,
            padding=(10, 5),
            font=self.ui,
        )
        style.map(
            "Tool.TButton",
            background=[("active", HOVER), ("pressed", SELECTION)],
            foreground=[("disabled", MUTED)],
        )
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="#0b0e14",
            borderwidth=0,
            focusthickness=0,
            padding=(14, 5),
            font=self.ui_bold,
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_HOVER), ("disabled", PANEL_ALT)],
            foreground=[("disabled", MUTED)],
        )
        style.configure(
            "Danger.TButton",
            background=PANEL_ALT,
            foreground=RED,
            borderwidth=0,
            focusthickness=0,
            padding=(10, 5),
            font=self.ui,
        )
        style.map(
            "Danger.TButton",
            background=[("active", SELECTION), ("disabled", PANEL_ALT)],
            foreground=[("disabled", MUTED)],
        )

        style.configure(
            "Explorer.Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=FG,
            borderwidth=0,
            rowheight=22,
            indent=12,
            font=self.ui,
        )
        style.map(
            "Explorer.Treeview",
            background=[("selected", SELECTION)],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "TScrollbar",
            background=PANEL_ALT,
            troughcolor=BG,
            borderwidth=0,
            arrowcolor=MUTED,
        )
        style.map("TScrollbar", background=[("active", MUTED)])

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=FG)

        def menu() -> tk.Menu:
            return tk.Menu(
                menubar,
                tearoff=0,
                bg=PANEL,
                fg=FG,
                activebackground=ACCENT,
                activeforeground="#0b0e14",
                bd=0,
            )

        file_menu = menu()
        file_menu.add_command(label="New", accelerator="Ctrl+N", command=self.new_file)
        file_menu.add_command(
            label="Open...", accelerator="Ctrl+O", command=self.open_dialog
        )
        file_menu.add_command(label="Save", accelerator="Ctrl+S", command=self.save)
        file_menu.add_command(
            label="Save As...", accelerator="Ctrl+Shift+S", command=self.save_as
        )
        file_menu.add_separator()
        file_menu.add_command(label="Run", accelerator="F5", command=self.run_program)
        file_menu.add_command(label="Stop", accelerator="F6", command=self.stop_program)
        file_menu.add_command(
            label="Check Syntax", accelerator="Ctrl+F5", command=self.check_syntax
        )
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.on_close)

        edit_menu = menu()
        edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=lambda: self._edit("<<Undo>>"))
        edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=lambda: self._edit("<<Redo>>"))
        edit_menu.add_separator()
        edit_menu.add_command(label="Cut", accelerator="Ctrl+X", command=lambda: self._edit("<<Cut>>"))
        edit_menu.add_command(label="Copy", accelerator="Ctrl+C", command=lambda: self._edit("<<Copy>>"))
        edit_menu.add_command(label="Paste", accelerator="Ctrl+V", command=lambda: self._edit("<<Paste>>"))
        edit_menu.add_command(label="Select All", accelerator="Ctrl+A", command=lambda: self._edit("<<SelectAll>>"))
        edit_menu.add_separator()
        edit_menu.add_command(
            label="Toggle Comment", accelerator="Ctrl+/", command=self.toggle_comment
        )

        view_menu = menu()
        view_menu.add_command(label="Zoom In", accelerator="Ctrl++", command=lambda: self.zoom(1))
        view_menu.add_command(label="Zoom Out", accelerator="Ctrl+-", command=lambda: self.zoom(-1))
        view_menu.add_command(label="Reset Zoom", accelerator="Ctrl+0", command=self.reset_zoom)
        view_menu.add_separator()
        view_menu.add_command(label="Refresh Explorer", command=self.refresh_explorer)

        help_menu = menu()
        help_menu.add_command(label="Voltz Language Guide", command=self.open_guide)
        help_menu.add_command(label="About Voltz IDE", command=self.about)

        menubar.add_cascade(label="File", menu=file_menu)
        menubar.add_cascade(label="Edit", menu=edit_menu)
        menubar.add_cascade(label="View", menu=view_menu)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.configure(menu=menubar)

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self.root, bg=PANEL, height=44)
        bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            bar, text="VOLTZ", bg=PANEL, fg=ACCENT, font=self.brand
        ).pack(side=tk.LEFT, padx=(14, 18), pady=8)

        def separator() -> None:
            tk.Frame(bar, bg=BORDER, width=1, height=22).pack(
                side=tk.LEFT, padx=8, pady=11
            )

        def button(text: str, command, style: str = "Tool.TButton") -> ttk.Button:
            widget = ttk.Button(bar, text=text, command=command, style=style)
            widget.pack(side=tk.LEFT, padx=(6, 0), pady=8)
            return widget

        button("New", self.new_file)
        button("Open", self.open_dialog)
        button("Save", self.save)
        separator()
        self.run_button = button("Run", self.run_program, "Accent.TButton")
        self.stop_button = button("Stop", self.stop_program, "Danger.TButton")
        self.stop_button.state(["disabled"])
        button("Check", self.check_syntax)

        tk.Label(
            bar, text=f"IDE {__version__}", bg=PANEL, fg=MUTED, font=self.ui
        ).pack(side=tk.RIGHT, padx=14)

    def _build_body(self) -> None:
        outer = tk.Frame(self.root, bg=BORDER)
        outer.pack(fill=tk.BOTH, expand=True)

        self.hsplit = tk.PanedWindow(
            outer,
            orient=tk.HORIZONTAL,
            sashwidth=6,
            bg=BORDER,
            bd=0,
            sashrelief=tk.FLAT,
        )
        self.hsplit.pack(fill=tk.BOTH, expand=True)

        sidebar = tk.Frame(self.hsplit, bg=PANEL, width=230)
        header = tk.Frame(sidebar, bg=PANEL)
        header.pack(fill=tk.X)
        tk.Label(
            header, text="EXPLORER", bg=PANEL, fg=MUTED, font=self.ui_bold
        ).pack(side=tk.LEFT, padx=12, pady=(10, 6))
        ttk.Button(
            header,
            text="Refresh",
            command=self.refresh_explorer,
            style="Tool.TButton",
        ).pack(side=tk.RIGHT, padx=8, pady=(6, 2))

        self.tree = ttk.Treeview(
            sidebar, show="tree", style="Explorer.Treeview", selectmode="browse"
        )
        self.tree.pack(fill=tk.BOTH, expand=True, padx=(8, 4), pady=(0, 8))
        self.tree.bind("<Double-1>", self._on_tree_open)
        self.hsplit.add(sidebar, minsize=180, stretch="never")

        self.vsplit = tk.PanedWindow(
            self.hsplit,
            orient=tk.VERTICAL,
            sashwidth=6,
            bg=BORDER,
            bd=0,
            sashrelief=tk.FLAT,
        )
        self.hsplit.add(self.vsplit, minsize=420, stretch="always")

        editor_frame = tk.Frame(self.vsplit, bg=EDITOR_BG)
        self.vsplit.add(editor_frame, minsize=220, stretch="always")

        tabbar = tk.Frame(editor_frame, bg=PANEL, height=30)
        tabbar.pack(side=tk.TOP, fill=tk.X)
        self.tab_label = tk.Label(
            tabbar,
            text="untitled.voltz",
            bg=PANEL,
            fg=FG,
            font=self.ui_bold,
            padx=14,
            pady=6,
        )
        self.tab_label.pack(side=tk.LEFT)

        container = tk.Frame(editor_frame, bg=EDITOR_BG)
        container.pack(fill=tk.BOTH, expand=True)

        self.gutter = tk.Text(
            container,
            width=5,
            padx=6,
            pady=8,
            takefocus=0,
            bd=0,
            relief=tk.FLAT,
            highlightthickness=0,
            bg=GUTTER_BG,
            fg=GUTTER_FG,
            font=self.mono,
            state=tk.DISABLED,
            cursor="arrow",
            wrap=tk.NONE,
        )
        self.gutter.pack(side=tk.LEFT, fill=tk.Y)

        self.editor = tk.Text(
            container,
            wrap=tk.NONE,
            undo=True,
            maxundo=-1,
            bg=EDITOR_BG,
            fg=FG,
            insertbackground=ACCENT,
            selectbackground=SELECTION,
            selectforeground="#ffffff",
            font=self.mono,
            relief=tk.FLAT,
            bd=0,
            padx=10,
            pady=8,
            highlightthickness=0,
            spacing1=0,
            spacing3=0,
        )
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        vertical = ttk.Scrollbar(
            container, orient=tk.VERTICAL, command=self.editor.yview
        )
        vertical.pack(side=tk.RIGHT, fill=tk.Y)
        self.vbar = vertical
        horizontal = ttk.Scrollbar(
            editor_frame, orient=tk.HORIZONTAL, command=self.editor.xview
        )
        horizontal.pack(side=tk.BOTTOM, fill=tk.X)
        self.editor.configure(
            yscrollcommand=self._on_editor_scroll, xscrollcommand=horizontal.set
        )

        self._configure_editor_tags()

        self.editor.bind("<<Modified>>", self._on_modified)
        self.editor.bind("<KeyRelease>", self._on_cursor)
        self.editor.bind("<ButtonRelease-1>", self._on_cursor)
        self.editor.bind("<Return>", self._on_return)
        self.editor.bind("<Tab>", self._on_tab)

        output_frame = tk.Frame(self.vsplit, bg=BG)
        self.vsplit.add(output_frame, minsize=110, stretch="always")

        output_header = tk.Frame(output_frame, bg=PANEL, height=28)
        output_header.pack(fill=tk.X)
        tk.Label(
            output_header, text="OUTPUT", bg=PANEL, fg=MUTED, font=self.ui_bold
        ).pack(side=tk.LEFT, padx=12, pady=5)
        ttk.Button(
            output_header,
            text="Clear",
            command=self.clear_output,
            style="Tool.TButton",
        ).pack(side=tk.RIGHT, padx=8, pady=2)

        output_body = tk.Frame(output_frame, bg=BG)
        output_body.pack(fill=tk.BOTH, expand=True)
        self.output = tk.Text(
            output_body,
            bg=BG,
            fg=FG,
            font=self.mono_output,
            relief=tk.FLAT,
            bd=0,
            padx=12,
            pady=8,
            highlightthickness=0,
            wrap=tk.WORD,
            state=tk.DISABLED,
        )
        self.output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        output_scroll = ttk.Scrollbar(
            output_body, orient=tk.VERTICAL, command=self.output.yview
        )
        output_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.output.configure(yscrollcommand=output_scroll.set)

        self.output.tag_configure("stdout", foreground=FG)
        self.output.tag_configure("info", foreground=ACCENT)
        self.output.tag_configure("success", foreground=GREEN)
        self.output.tag_configure("error", foreground=RED)
        self.output.tag_configure("muted", foreground=MUTED)

    def _configure_editor_tags(self) -> None:
        self.editor.tag_configure("current_line", background=CURRENT_LINE)
        self.editor.tag_lower("current_line")
        self.gutter.tag_configure("current_line", background=CURRENT_LINE)

        self.editor.tag_configure("keyword", foreground=PURPLE, font=self.mono_bold)
        self.editor.tag_configure("builtin", foreground=CYAN)
        self.editor.tag_configure("string", foreground=GREEN)
        self.editor.tag_configure("number", foreground=ORANGE)
        self.editor.tag_configure("comment", foreground=COMMENT, font=self.mono_italic)
        self.editor.tag_configure("function", foreground=ACCENT)
        self.editor.tag_configure("operator", foreground="#89ddff")

    def _build_status(self) -> None:
        bar = tk.Frame(self.root, bg=PANEL, height=24)
        bar.pack(side=tk.BOTTOM, fill=tk.X)
        self.position_label = tk.Label(
            bar, text="Ln 1, Col 1", bg=PANEL, fg=MUTED, font=self.ui, padx=10
        )
        self.position_label.pack(side=tk.LEFT)
        self.path_label = tk.Label(
            bar,
            text="untitled.voltz",
            bg=PANEL,
            fg=MUTED,
            font=self.ui,
            padx=10,
            anchor="w",
        )
        self.path_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            bar, text=f"Voltz {__version__}", bg=PANEL, fg=MUTED, font=self.ui, padx=10
        ).pack(side=tk.RIGHT)

        self.root.bind("<Configure>", lambda event: None)

    def _bind_shortcuts(self) -> None:
        bindings = (
            ("<Control-n>", self.new_file),
            ("<Control-o>", self.open_dialog),
            ("<Control-s>", self.save),
            ("<Control-Shift-S>", self.save_as),
            ("<F5>", self.run_program),
            ("<F6>", self.stop_program),
            ("<Control-F5>", self.check_syntax),
            ("<Control-slash>", self.toggle_comment),
            ("<Control-Key-/>", self.toggle_comment),
            ("<Control-equal>", lambda: self.zoom(1)),
            ("<Control-plus>", lambda: self.zoom(1)),
            ("<Control-minus>", lambda: self.zoom(-1)),
            ("<Control-Key-0>", self.reset_zoom),
            ("<Control-q>", self.on_close),
        )
        for sequence, callback in bindings:
            self._shortcut(sequence, callback)

    def _shortcut(self, sequence: str, callback) -> None:
        def handler(event):
            callback()
            return "break"

        self.root.bind(sequence, handler)

    def _place_sash(self) -> None:
        try:
            self.vsplit.sash_place(0, 0, 470)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # Editing helpers
    # ------------------------------------------------------------------
    def _edit(self, event: str) -> None:
        self.editor.focus_set()
        self.editor.event_generate(event)

    def _on_editor_scroll(self, first: str, last: str) -> None:
        self.vbar.set(first, last)
        self.gutter.yview_moveto(first)

    def _on_modified(self, event=None) -> None:
        if self._loading:
            return
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        if not self.dirty:
            self.dirty = True
            self._update_title()
        self._update_gutter()
        self._highlight()
        self._update_cursor()

    def _on_cursor(self, event=None) -> None:
        self._update_cursor()

    def _update_cursor(self) -> None:
        line, column = self.editor.index("insert").split(".")
        self.position_label.configure(text=f"Ln {line}, Col {int(column) + 1}")
        self.editor.tag_remove("current_line", "1.0", "end")
        self.gutter.tag_remove("current_line", "1.0", "end")
        self.editor.tag_add("current_line", f"{line}.0", f"{line}.end + 1c")
        self.gutter.tag_add("current_line", f"{line}.0", f"{line}.end")

    def _update_gutter(self) -> None:
        lines = int(self.editor.index("end-1c").split(".")[0])
        numbers = "\n".join(f"{number:>4}" for number in range(1, lines + 1))
        self.gutter.configure(state=tk.NORMAL)
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", numbers)
        self.gutter.configure(state=tk.DISABLED)
        self.gutter.yview_moveto(self.editor.yview()[0])
        self._update_cursor()

    def _highlight(self) -> None:
        text = self.editor.get("1.0", "end-1c")
        for tag in (
            "keyword",
            "builtin",
            "string",
            "number",
            "comment",
            "function",
            "operator",
        ):
            self.editor.tag_remove(tag, "1.0", "end")

        for kind, offset, value in iter_tokens(text):
            if kind == "ident":
                continue
            start = f"1.0 + {offset} chars"
            self.editor.tag_add(kind, start, f"{start} + {len(value)} chars")

    def _on_return(self, event):
        if self.editor.tag_ranges("sel"):
            return None
        line_start = self.editor.index("insert linestart")
        before = self.editor.get(line_start, "insert")
        indent = re.match(r"[ \t]*", before).group(0)
        if before.rstrip().endswith("{"):
            indent += "  "
        self.editor.insert("insert", "\n" + indent)
        return "break"

    def _on_tab(self, event):
        if self.editor.tag_ranges("sel"):
            return None
        self.editor.insert("insert", "  ")
        return "break"

    def toggle_comment(self) -> None:
        try:
            start = self.editor.index("sel.first linestart")
            end = self.editor.index("sel.last lineend")
        except tk.TclError:
            start = self.editor.index("insert linestart")
            end = self.editor.index("insert lineend")

        lines = self.editor.get(start, end).split("\n")
        content = [line for line in lines if line.strip()]
        commented = bool(content) and all(
            line.lstrip().startswith("//") for line in content
        )

        updated = []
        for line in lines:
            stripped = line.lstrip()
            indent = line[: len(line) - len(stripped)]
            if commented:
                if stripped.startswith("// "):
                    stripped = stripped[3:]
                elif stripped.startswith("//"):
                    stripped = stripped[2:]
                updated.append(indent + stripped)
            else:
                updated.append(indent + "// " + stripped)

        self.editor.delete(start, end)
        self.editor.insert(start, "\n".join(updated))

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------
    def _update_title(self) -> None:
        name = self.path.name if self.path else "untitled.voltz"
        marker = " *" if self.dirty else ""
        self.root.title(f"{name}{marker} - Voltz IDE")
        self.tab_label.configure(text=f"{name}{marker}")
        self.path_label.configure(text=str(self.path) if self.path else "untitled.voltz")

    def _set_content(self, text: str, path: Path | None) -> None:
        self._loading = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self._loading = False

        self.path = Path(path) if path else None
        self.dirty = False
        if self.path:
            self.workspace = self.path.parent
        self.refresh_explorer()
        self._update_title()
        self._update_gutter()
        self._highlight()
        self.editor.mark_set("insert", "1.0")
        self.editor.see("1.0")
        self._update_cursor()

    def _confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(
            "Unsaved changes",
            "Save the current file before continuing?",
            parent=self.root,
        )
        if answer is None:
            return False
        if answer:
            return self.save()
        return True

    def new_file(self) -> None:
        if not self._confirm_discard():
            return
        self._set_content("", None)

    def open_dialog(self) -> None:
        if not self._confirm_discard():
            return
        target = filedialog.askopenfilename(
            parent=self.root,
            title="Open Voltz program",
            initialdir=str(self.workspace),
            filetypes=[("Voltz files", "*.voltz"), ("All files", "*.*")],
        )
        if target:
            self.open_path(Path(target))

    def open_path(self, path: Path) -> bool:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            messagebox.showerror(
                "Open failed", f"{path} is not valid UTF-8 text.", parent=self.root
            )
            return False
        except OSError as error:
            messagebox.showerror(
                "Open failed", f"Could not read {path}:\n{error}", parent=self.root
            )
            return False

        if not self._confirm_discard():
            return False
        self._set_content(text, path)
        return True

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._write(self.path)

    def save_as(self) -> bool:
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save Voltz program",
            initialdir=str(self.workspace),
            initialfile=self.path.name if self.path else "untitled.voltz",
            defaultextension=".voltz",
            filetypes=[("Voltz files", "*.voltz"), ("All files", "*.*")],
        )
        if not target:
            return False
        return self._write(Path(target))

    def _write(self, path: Path) -> bool:
        try:
            path.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8")
        except OSError as error:
            messagebox.showerror(
                "Save failed", f"Could not write {path}:\n{error}", parent=self.root
            )
            return False

        self.path = path
        self.workspace = path.parent
        self.dirty = False
        self._update_title()
        self.refresh_explorer()
        return True

    def _on_tree_open(self, event) -> None:
        item = self.tree.identify_row(event.y)
        if not item:
            return
        values = self.tree.item(item, "values")
        if values:
            self.open_path(Path(values[0]))

    def refresh_explorer(self) -> None:
        for item in self.tree.get_children(""):
            self.tree.delete(item)

        root_name = self.workspace.name or str(self.workspace)
        workspace_node = self.tree.insert(
            "", tk.END, text=f" {root_name}", open=True
        )
        files = sorted(self.workspace.glob("*.voltz"))
        if files:
            for path in files[:300]:
                self.tree.insert(
                    workspace_node, tk.END, text=f" {path.name}", values=(str(path),)
                )
        else:
            self.tree.insert(workspace_node, tk.END, text=" (no .voltz files)")

        examples = resource_path("examples")
        if examples.is_dir():
            examples_node = self.tree.insert("", tk.END, text=" Examples", open=False)
            for path in sorted(examples.glob("*.voltz")):
                self.tree.insert(
                    examples_node, tk.END, text=f" {path.name}", values=(str(path),)
                )

            gui = examples / "gui"
            if gui.is_dir():
                gui_node = self.tree.insert(
                    examples_node, tk.END, text=" gui", open=False
                )
                for path in sorted(gui.glob("*.voltz")):
                    self.tree.insert(
                        gui_node, tk.END, text=f" {path.name}", values=(str(path),)
                    )

    # ------------------------------------------------------------------
    # Running programs
    # ------------------------------------------------------------------
    def check_syntax(self) -> None:
        source = self.editor.get("1.0", "end-1c")
        name = str(self.path) if self.path else "<untitled>"
        self.clear_output()
        try:
            Parser(source, name).parse()
        except VoltzError as error:
            self.append_output(format_error(error) + "\n", "error")
        else:
            self.append_output("Syntax OK.\n", "success")

    def run_program(self) -> None:
        if self._process is not None:
            return

        source = self.editor.get("1.0", "end-1c")
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".voltz", delete=False, encoding="utf-8", newline="\n"
        )
        handle.write(source)
        handle.close()
        self._temp_path = Path(handle.name)

        name = self.path.name if self.path else "untitled.voltz"
        self.clear_output()
        self.append_output(f"> voltz run {name}\n\n", "info")

        environment = os.environ.copy()
        if not is_frozen():
            root = str(resource_path())
            existing = environment.get("PYTHONPATH")
            environment["PYTHONPATH"] = root + (
                os.pathsep + existing if existing else ""
            )

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._process = subprocess.Popen(
                build_run_command(self._temp_path),
                cwd=str(self.workspace),
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=flags,
            )
        except OSError as error:
            self.append_output(f"Could not start Voltz:\n{error}\n", "error")
            self._cleanup_temp()
            return

        self._queue = queue.Queue()
        self._started = time.perf_counter()
        self._stopping = False
        self._set_running(True)
        threading.Thread(
            target=self._reader,
            args=(self._process, self._queue),
            daemon=True,
        ).start()
        self.root.after(50, self._poll_output)

    def _reader(self, process: subprocess.Popen, sink: queue.Queue) -> None:
        try:
            if process.stdout is not None:
                for line in process.stdout:
                    sink.put(("out", line))
        finally:
            sink.put(("done", process.wait()))

    def _poll_output(self) -> None:
        if self._queue is None:
            return

        finished = None
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "out":
                    self.append_output(payload, "stdout")
                else:
                    finished = payload
        except queue.Empty:
            pass

        if finished is not None:
            self._finish_run(finished)
        elif self._process is not None:
            self.root.after(50, self._poll_output)

    def _finish_run(self, code: int) -> None:
        duration = time.perf_counter() - self._started
        if self._stopping:
            self.append_output("\n[stopped]\n", "muted")
        else:
            tag = "success" if code == 0 else "error"
            self.append_output(f"\n[exit {code} in {duration:.2f}s]\n", tag)
        self._cleanup_temp()
        self._process = None
        self._queue = None
        self._stopping = False
        self._set_running(False)

    def _cleanup_temp(self) -> None:
        if self._temp_path is not None:
            try:
                self._temp_path.unlink()
            except OSError:
                pass
            self._temp_path = None

    def stop_program(self) -> None:
        if self._process is None:
            return
        self._stopping = True
        try:
            self._process.terminate()
        except OSError:
            pass
        self.root.after(700, self._force_kill)

    def _force_kill(self) -> None:
        if self._process is not None and self._process.poll() is None:
            try:
                self._process.kill()
            except OSError:
                pass

    def _set_running(self, running: bool) -> None:
        if running:
            self.run_button.state(["disabled"])
            self.stop_button.state(["!disabled"])
        else:
            self.run_button.state(["!disabled"])
            self.stop_button.state(["disabled"])

    def append_output(self, text: str, tag: str = "stdout") -> None:
        self.output.configure(state=tk.NORMAL)
        self.output.insert(tk.END, text, tag)
        self.output.see(tk.END)
        self.output.configure(state=tk.DISABLED)

    def clear_output(self) -> None:
        self.output.configure(state=tk.NORMAL)
        self.output.delete("1.0", tk.END)
        self.output.configure(state=tk.DISABLED)

    # ------------------------------------------------------------------
    # View and help
    # ------------------------------------------------------------------
    def zoom(self, delta: int) -> None:
        size = int(self.mono.cget("size")) + delta
        size = max(8, min(24, size))
        for font in (self.mono, self.mono_bold, self.mono_italic):
            font.configure(size=size)
        self._update_gutter()

    def reset_zoom(self) -> None:
        for font in (self.mono, self.mono_bold, self.mono_italic):
            font.configure(size=11)
        self._update_gutter()

    def open_guide(self) -> None:
        guide = resource_path("README.md")
        try:
            if os.name == "nt":
                os.startfile(guide)  # type: ignore[attr-defined]
            else:
                import webbrowser

                webbrowser.open(guide.as_uri())
        except Exception as error:
            messagebox.showerror(
                "Could not open guide", str(error), parent=self.root
            )

    def about(self) -> None:
        messagebox.showinfo(
            "About Voltz IDE",
            f"Voltz IDE {__version__}\n\n"
            "A small language with a spark.\n"
            "Lexer, parser and interpreter built from scratch in Python.\n\n"
            "F5 run  -  F6 stop  -  Ctrl+S save  -  Ctrl+/ comment",
            parent=self.root,
        )

    def _report_callback_exception(self, exc_type, value, traceback) -> None:
        messagebox.showerror(
            "Voltz IDE error",
            f"{exc_type.__name__}: {value}",
            parent=self.root,
        )

    def on_close(self) -> None:
        if not self._confirm_discard():
            return
        if self._process is not None:
            try:
                self._process.terminate()
            except OSError:
                pass
        self._cleanup_temp()
        self.root.destroy()


def run_app(arguments: list[str]) -> int:
    try:
        root = tk.Tk()
    except tk.TclError as error:
        if sys.stderr:
            sys.stderr.write(f"Could not start the Voltz IDE: {error}\n")
        return 1

    app = VoltzIDE(root)
    if arguments:
        target = Path(arguments[0]).expanduser()
        root.after(200, lambda: app.open_path(target))
    root.mainloop()
    return 0
