"""Desktop windows for Voltz programs.

The built-in ``window(text, title?)`` function calls into this module.  Tkinter
is imported lazily so the language, the REPL and the test suite keep working on
Python builds without it.

The API here is deliberately tiny: create one window with a message and a
Close button, run it until the user closes it, and clean up.
"""

from __future__ import annotations

BG = "#0b0e14"
FG = "#c0caf5"
MUTED = "#565f89"
ACCENT = "#7aa2f7"
PANEL = "#151a26"


class GuiError(RuntimeError):
    """Raised when a window cannot be created or displayed."""


def _load_tk():
    try:
        import tkinter as tk
        from tkinter import font as tkfont
    except Exception as error:  # pragma: no cover - depends on the Python build
        raise GuiError(
            "Tkinter is not available in this Python build"
        ) from error
    return tk, tkfont


def create_window(
    text: str,
    title: str = "Voltz",
    width: int = 520,
    height: int = 260,
):
    """Create (but do not display) a window showing *text*.

    Returns the ``tk.Tk`` root so callers and tests can inspect or destroy it.
    The caller owns the window and must eventually destroy it.
    """
    tk, _ = _load_tk()

    try:
        root = tk.Tk()
    except Exception as error:
        raise GuiError(f"could not create a window ({error})") from error

    try:
        root.title(title)
        root.configure(bg=BG)
        root.minsize(320, 160)

        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2)
        root.geometry(f"{width}x{height}+{x}+{y}")

        frame = tk.Frame(root, bg=BG)
        frame.pack(fill="both", expand=True)

        label = tk.Label(
            frame,
            text=text,
            bg=BG,
            fg=FG,
            font=("Segoe UI", 20, "bold"),
            wraplength=max(200, width - 80),
            justify="center",
        )
        label.pack(expand=True, fill="both", padx=24, pady=(24, 8))

        close_button = tk.Button(
            frame,
            text="Close",
            command=root.destroy,
            bg=PANEL,
            fg=FG,
            activebackground=ACCENT,
            activeforeground=BG,
            relief="flat",
            bd=0,
            padx=20,
            pady=6,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        )
        close_button.pack(pady=(0, 16))

        hint = tk.Label(
            frame,
            text="Press Esc or Enter to close",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
        )
        hint.pack(pady=(0, 14))

        root.bind("<Escape>", lambda event: root.destroy())
        root.bind("<Return>", lambda event: root.destroy())
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        return root
    except GuiError:
        try:
            root.destroy()
        except Exception:
            pass
        raise
    except Exception as error:
        try:
            root.destroy()
        except Exception:
            pass
        raise GuiError(f"could not build the window ({error})") from error


def open_window(
    text: str,
    title: str = "Voltz",
    width: int = 520,
    height: int = 260,
) -> None:
    """Show a window with *text* and block until the user closes it."""
    root = create_window(text, title, width, height)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            root.destroy()
        except Exception:
            pass
