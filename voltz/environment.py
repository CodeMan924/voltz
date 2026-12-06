"""Lexical scopes for Voltz.

Environments form a parent chain.  Blocks, loop iterations and function calls
each get their own environment, which gives Voltz proper lexical closures and
per-iteration loop variables.
"""

from __future__ import annotations


class Environment:
    __slots__ = ("values", "consts", "parent")

    def __init__(self, parent: "Environment | None" = None) -> None:
        self.values: dict[str, object] = {}
        self.consts: set[str] = set()
        self.parent = parent

    def define(self, name: str, value: object, const: bool = False) -> None:
        self.values[name] = value
        if const:
            self.consts.add(name)
        else:
            self.consts.discard(name)

    def get(self, name: str) -> tuple[bool, object]:
        env: Environment | None = self
        while env is not None:
            if name in env.values:
                return True, env.values[name]
            env = env.parent
        return False, None

    def assign(self, name: str, value: object) -> str:
        """Assign to the nearest existing binding.

        Returns ``"ok"``, ``"missing"`` (no such variable) or ``"const"``
        (the binding is immutable).
        """
        env: Environment | None = self
        while env is not None:
            if name in env.values:
                if name in env.consts:
                    return "const"
                env.values[name] = value
                return "ok"
            env = env.parent
        return "missing"

    def all_names(self) -> list[str]:
        """All visible names, nearest binding first."""
        names: list[str] = []
        seen: set[str] = set()
        env: Environment | None = self
        while env is not None:
            for name in env.values:
                if name not in seen:
                    seen.add(name)
                    names.append(name)
            env = env.parent
        return names

    def visible(self) -> dict[str, object]:
        """A snapshot of visible bindings, with the nearest binding winning."""
        result: dict[str, object] = {}
        env: Environment | None = self
        while env is not None:
            for name, value in env.values.items():
                result.setdefault(name, value)
            env = env.parent
        return result
