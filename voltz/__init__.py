"""Voltz - a small, dynamically typed programming language.

Voltz is implemented from scratch in Python: a hand-written lexer, a
recursive-descent parser, and a tree-walking interpreter.  It has no
runtime dependencies.
"""

from .lexer import Lexer
from .parser import Parser
from .interpreter import Interpreter

__version__ = "1.2.1"
__all__ = ["Lexer", "Parser", "Interpreter", "__version__"]
