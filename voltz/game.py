"""A small real-time game loop for Voltz, drawn with Tkinter.

The built-in ``game(settings)`` function hands a settings map to this module.
A settings map looks like this::

    game({
      title: "Catch the Dot",
      width: 640,
      height: 480,
      fps: 60,
      background: "#101820",
      state: { x: 320, y: 240, score: 0 },
      update: fn(state, dt, keys) {
        state.x += 2 * dt * 60;
      },
      draw: fn(state, screen) {
        screen.clear("#101820");
        screen.circle(state.x, state.y, 18, "#00e5ff");
      },
      keys: {
        "Left": fn(state) { state.x -= 10; },
        "Right": fn(state) { state.x += 10; },
        "space": fn(state) { state.score += 1; }
      }
    });

The ``screen`` map provides ``clear``, ``rect``, ``circle``, ``line`` and
``text``.  ``update`` runs once per frame and receives the state, the seconds
since the last frame, and the list of keys currently held down.  ``draw`` runs
after ``update`` and should paint the frame.
"""

from __future__ import annotations

import sys
import time

from .errors import VoltzError, format_error
from .values import NativeFunction, is_callable, is_number


class GameError(RuntimeError):
    """Raised when a game window cannot be created or displayed."""


def _load_tk():
    try:
        import tkinter as tk
    except Exception as error:  # pragma: no cover - depends on the Python build
        raise GameError(
            "Tkinter is not available in this Python build"
        ) from error
    return tk


class Game:
    """Owns one Tkinter window and the per-frame callbacks."""

    def __init__(self, interp, settings: dict, node) -> None:
        self.interp = interp
        self.node = node

        self.title = self._string(settings.get("title", "Voltz Game"), "title")
        self.width = self._positive(settings.get("width", 640), "width")
        self.height = self._positive(settings.get("height", 480), "height")
        self.fps = self._positive(settings.get("fps", 60), "fps")
        self.fps = max(1, min(self.fps, 240))
        self.background = self._string(
            settings.get("background", "#101820"), "background"
        )
        self.state = settings.get("state", {})
        self.update = settings.get("update")
        self.draw = settings.get("draw")
        self.keys = settings.get("keys", {})

        if self.update is not None and not is_callable(self.update):
            raise self.interp.rt("game() update must be a function", node)
        if self.draw is not None and not is_callable(self.draw):
            raise self.interp.rt("game() draw must be a function", node)
        if not isinstance(self.keys, dict):
            raise self.interp.rt("game() keys must be a map", node)
        for name, handler in self.keys.items():
            if not isinstance(name, str):
                raise self.interp.rt("game() key names must be strings", node)
            if not is_callable(handler):
                raise self.interp.rt(
                    f"game() key handler for {name!r} must be a function",
                    node,
                )

        self.tk = _load_tk()
        try:
            self.root = self.tk.Tk()
        except Exception as error:
            raise GameError(f"could not create a window ({error})") from error

        self._closed = False
        self._after_id = None
        self._pressed: set[str] = set()
        self._last = time.perf_counter()

        try:
            self.root.title(self.title)
            self.root.resizable(False, False)
            self.canvas = self.tk.Canvas(
                self.root,
                width=self.width,
                height=self.height,
                highlightthickness=0,
                bd=0,
                bg=self.background,
            )
            self.canvas.pack()
            self.root.protocol("WM_DELETE_WINDOW", self.close)
            self.root.bind("<Escape>", lambda event: self.close())
            self.root.bind("<KeyPress>", self._key_down)
            self.root.bind("<KeyRelease>", self._key_up)
            self.root.focus_force()
        except Exception as error:
            self.close()
            raise GameError(f"could not build the game window ({error})") from error

        self.screen = self._make_screen()

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    def _string(self, value, label: str) -> str:
        if not isinstance(value, str):
            raise self.interp.rt(
                f"game() {label} must be a string", self.node
            )
        return value

    def _positive(self, value, label: str) -> int:
        if not is_number(value):
            raise self.interp.rt(
                f"game() {label} must be a number", self.node
            )
        number = int(value)
        if number <= 0:
            raise self.interp.rt(
                f"game() {label} must be greater than zero", self.node
            )
        return number

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def _number(self, value, label: str, node) -> float:
        if not is_number(value):
            raise self.interp.rt(f"{label} must be a number", node)
        return value

    def _text(self, value, label: str, node) -> str:
        if not isinstance(value, str):
            raise self.interp.rt(f"{label} must be a string", node)
        return value

    def _draw(self, call, label: str, node) -> None:
        try:
            call()
        except self.tk.TclError as error:
            raise self.interp.rt(
                f"{label} could not draw: {error}", node,
                "Use a colour name like 'red' or a hex colour like '#ff0055'.",
            ) from None

    def _make_screen(self) -> dict:
        canvas = self.canvas

        def clear(interp, args, node):
            color = self.background
            if args:
                color = self._text(args[0], "clear() colour", node)
            self._draw(
                lambda: (canvas.configure(bg=color), canvas.delete("all")),
                "clear()",
                node,
            )
            return None

        def rect(interp, args, node):
            x = self._number(args[0], "rect() x", node)
            y = self._number(args[1], "rect() y", node)
            width = self._number(args[2], "rect() width", node)
            height = self._number(args[3], "rect() height", node)
            color = self._text(args[4], "rect() colour", node)
            self._draw(
                lambda: canvas.create_rectangle(
                    x, y, x + width, y + height, fill=color, outline=""
                ),
                "rect()",
                node,
            )
            return None

        def circle(interp, args, node):
            x = self._number(args[0], "circle() x", node)
            y = self._number(args[1], "circle() y", node)
            radius = self._number(args[2], "circle() radius", node)
            color = self._text(args[3], "circle() colour", node)
            self._draw(
                lambda: canvas.create_oval(
                    x - radius,
                    y - radius,
                    x + radius,
                    y + radius,
                    fill=color,
                    outline="",
                ),
                "circle()",
                node,
            )
            return None

        def line(interp, args, node):
            x1 = self._number(args[0], "line() x1", node)
            y1 = self._number(args[1], "line() y1", node)
            x2 = self._number(args[2], "line() x2", node)
            y2 = self._number(args[3], "line() y2", node)
            color = self._text(args[4], "line() colour", node)
            width = 2
            if len(args) > 5:
                width = int(self._number(args[5], "line() width", node))
            self._draw(
                lambda: canvas.create_line(
                    x1, y1, x2, y2, fill=color, width=width
                ),
                "line()",
                node,
            )
            return None

        def text(interp, args, node):
            value = self._text(args[0], "text() text", node)
            x = self._number(args[1], "text() x", node)
            y = self._number(args[2], "text() y", node)
            color = "#ffffff"
            size = 16
            if len(args) > 3:
                color = self._text(args[3], "text() colour", node)
            if len(args) > 4:
                size = int(self._number(args[4], "text() size", node))
            self._draw(
                lambda: canvas.create_text(
                    x,
                    y,
                    text=value,
                    fill=color,
                    font=("Consolas", size),
                    anchor="nw",
                ),
                "text()",
                node,
            )
            return None

        return {
            "width": self.width,
            "height": self.height,
            "clear": NativeFunction("clear", clear, 0, 1),
            "rect": NativeFunction("rect", rect, 5, 5),
            "circle": NativeFunction("circle", circle, 4, 4),
            "line": NativeFunction("line", line, 5, 6),
            "text": NativeFunction("text", text, 2, 5),
        }

    # ------------------------------------------------------------------
    # Input and the frame loop
    # ------------------------------------------------------------------
    @staticmethod
    def _key_name(event) -> str:
        name = event.keysym
        if len(name) == 1:
            return name.lower()
        return name

    def _key_down(self, event) -> None:
        name = self._key_name(event)
        if name in self._pressed:
            return
        self._pressed.add(name)
        handler = self.keys.get(name)
        if handler is None:
            handler = self.keys.get(event.keysym)
        if handler is None:
            return
        try:
            self.interp._call_callback(handler, [self.state], self.node)
        except Exception as error:
            self._report(error)
            self.close()

    def _key_up(self, event) -> None:
        self._pressed.discard(self._key_name(event))

    def _frame(self) -> None:
        if self._closed:
            return

        now = time.perf_counter()
        elapsed = min(now - self._last, 0.25)
        self._last = now

        try:
            if self.update is not None:
                self.interp._call_callback(
                    self.update,
                    [self.state, elapsed, sorted(self._pressed)],
                    self.node,
                )
            if self.draw is not None:
                self.canvas.delete("all")
                self.interp._call_callback(
                    self.draw, [self.state, self.screen], self.node
                )
        except Exception as error:
            self._report(error)
            self.close()
            return

        delay = max(1, int(1000 / self.fps))
        self._after_id = self.root.after(delay, self._frame)

    def _report(self, error: Exception) -> None:
        stream = self.interp.stdout or sys.stderr
        if isinstance(error, VoltzError):
            stream.write(format_error(error, color=False) + "\n")
        else:
            stream.write(f"game error: {error}\n")
        try:
            stream.flush()
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        try:
            self.root.destroy()
        except Exception:
            pass

    def run(self) -> None:
        """Show the window and block until the player closes it."""
        try:
            self._frame()
            self.root.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            self.close()
