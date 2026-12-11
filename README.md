<p align="center">
  <img src="assets/logo.svg" alt="Voltz logo" width="132" height="132">
</p>

<h1 align="center">Voltz</h1>

<p align="center"><strong>A small programming language with a spark.</strong></p>

<p align="center">
  <a href="https://github.com/CodeMan924/voltz/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/CodeMan924/voltz/actions/workflows/tests.yml/badge.svg"></a>
  <a href="https://github.com/CodeMan924/voltz/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/CodeMan924/voltz?color=00e5ff&label=release"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-7aa2f7">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-9ece6a">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-b388ff"></a>
</p>

Voltz is dynamically typed, expression-friendly, and implemented completely from
scratch in Python: a hand-written lexer, a recursive-descent parser, and a
tree-walking interpreter. It has **no third-party dependencies**.

```voltz
fn greet(name) {
  return "hello, ${name}!";
}

let people = ["Ada", "Grace", "Alan"];
for person in people {
  print(greet(person));
}
```

```
hello, Ada!
hello, Grace!
hello, Alan!
```

---

## Quick start

Requirements: **Python 3.10+**.

```powershell
cd voltz

# Run a program
python -m voltz examples/hello.voltz

# Open a real desktop window
python -m voltz examples/gui/hello_window.voltz

# Start the REPL
python -m voltz

# Open the Voltz command prompt
python -m voltz shell

# Run the tests
python -m unittest discover -s tests
```

On Windows you can also use `.\voltz.cmd` instead of `python -m voltz`.  
To get a global `voltz` command, install the package in editable mode:

```powershell
pip install -e .
voltz examples/hello.voltz
```

Files use the **`.voltz`** extension and must be UTF-8.

### The Voltz shell

Voltz ships its own command prompt. It runs on **Windows, macOS and Linux**,
needs no extra packages, and mixes everyday shell commands with Voltz:

```powershell
voltz shell        # or: voltz-shell
```

```text
Voltz Shell 1.2.2 - a small language with a spark
Type help for commands, exit to leave. External commands run in your OS shell.

voltz ~/code> ls
examples/  src/  README.md
voltz ~/code> cd examples
voltz ~/code/examples> run hello.voltz
hello, world!
voltz ~/code/examples> git status
On branch main
...
voltz ~/code/examples> exit
```

Built in: `cd`, `pwd`, `ls`, `cat`, `echo`, `env`, `which`, `history`,
`clear`, `run <file>`, `repl`, `ide`, `voltz <args>` and `exit`. Everything
else is passed to the platform shell (`cmd.exe` on Windows, `/bin/sh` on
macOS and Linux), so `git`, `npm`, `pip` and friends keep working.

The prompt shows `~` for your home directory. Arrow-key history works wherever
Python's `readline` is available, and `history` works everywhere. The Windows
and macOS installers also create a standalone `voltz-shell` command.

### Install a release (Windows, no Python needed)

The release zip contains a standalone `voltz.exe`. Extract it, then run
`install.cmd` (or the PowerShell script below):

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

This copies `voltz.exe` to `%LOCALAPPDATA%\Voltz\bin`, copies the examples and
docs to `%LOCALAPPDATA%\Voltz\share`, and adds the folder to your **user PATH**.
It also installs a small `voltz.cmd` shim in `WindowsApps`, which is already on
PATH, so `voltz` works immediately - even in a command prompt that was already
open:

```powershell
voltz --version
voltz examples\hello.voltz
voltz ide
```

No administrator rights are needed. To remove it again, run `uninstall.cmd`.

### Install a release (macOS, no admin rights)

Download the tarball for your Mac:

- `Voltz-1.2.2-macos-arm64.tar.gz` - Apple Silicon
- `Voltz-1.2.2-macos-x64.tar.gz` - Intel
- `Voltz-1.2.2-macos-source.tar.gz` - both, needs Python 3.10+

Then extract it and run the installer:

```bash
tar -xzf Voltz-1.2.2-macos-arm64.tar.gz
cd Voltz-1.2.2-macos-arm64
bash install.sh
```

The installer puts Voltz in `~/Library/Application Support/Voltz`, links the
`voltz` and `voltz-shell` commands into `~/.local/bin`, and adds that folder to
your PATH in `~/.zprofile`. Open a new Terminal and start it:

```bash
voltz --version
voltz shell
```

You can also double-click **`Voltz Shell.command`** in the download. No
administrator rights are required. The source tarball works on Intel and Apple
Silicon alike, installs the bundled source directly - no downloads, no pip -
and only needs Python 3.10+. Remove either install with `bash uninstall.sh`.

### Install from the Python package

```powershell
pip install voltz_lang-1.2.2-py3-none-any.whl
voltz --version
```

The wheel needs Python 3.10+; Tkinter is required for `window()` and the IDE.
It has no other dependencies.

### Build the release yourself

On Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\build_release.ps1
```

On macOS (builds the native tarball for the current architecture):

```bash
python3 -m pip install --upgrade build pyinstaller
bash packaging/build_release_macos.sh
```

To build the architecture-neutral source tarball anywhere:

```bash
python packaging/build_release_macos_source.py
```

The scripts run the tests, build the wheel and source archive, and write
everything to `release/`.

---

## A tour of Voltz

### Variables and constants

```voltz
let count = 3;        // mutable
const greeting = "hi"; // immutable
count += 1;
```

`let` is block-scoped. A `let` in a block disappears when the block ends.
`const` bindings cannot be reassigned, though a nested scope may shadow them.

### Values

| Type | Examples |
| --- | --- |
| `number` | `1`, `-2.5`, `1_000`, `1.5e3` |
| `string` | `"hello"`, `'a'`, `"value: ${x}"` |
| `bool` | `true`, `false` |
| `nil` | `nil` |
| `array` | `[1, 2, 3]` |
| `map` | `{name: "Ada", age: 36}` |
| `function` | `fn(a, b) => a + b` |

There is a single `number` type. Integer arithmetic produces integers, and `/`
always produces a floating-point result:

```voltz
print(7 / 2);   // 3.5
print(7 % 3);   // 1
print(2 ** 10); // 1024
```

**Truthiness:** only `nil` and `false` are falsy. `0`, `""`, `[]` and `{}` are
truthy.

```voltz
print(!nil, !false, !0);  // true true false
print(nil || "default");  // default
```

`&&`, `||`, `and` and `or` short-circuit and return one of their operands (like
Ruby or JavaScript), so they work nicely as defaults.

### Strings

Strings support escapes, interpolation, concatenation, repetition and comparison:

```voltz
let name = "world";
print("hello, ${name}!");
print("n = ${1 + 2}");
print("ab" * 3);          // ababab
print("${name.upper()}-suffix");
```

Escape a dollar sign with `\$` when you want a literal `${`.

Common string methods:

```voltz
"  hi  ".trim()          "hello".upper()
"a,b".split(",")         "abc".replace("b", "B")
"hello".contains("ell")  "hello".indexOf("llo")
"hello".slice(1, 4)      "x".repeat(5)
"7".padStart(3, "0")     "abc".chars()
"hello".length
```

### Control flow

```voltz
if score >= 90 {
  print("A");
} else if score >= 80 {
  print("B");
} else {
  print("keep going");
}
```

```voltz
while n > 0 {
  n -= 1;
  if n == 3 { continue; }
  if n == 1 { break; }
}
```

`for` iterates arrays, strings and the keys of a map:

```voltz
for item in [10, 20, 30] { print(item); }
for ch in "abc" { print(ch); }
for key in {"a": 1, "b": 2} { print(key); }
```

Every loop iteration gets a **fresh binding** for the loop variable, so closures
capture the value they expect.

### Functions and closures

```voltz
fn add(a, b) {
  return a + b;
}

// Expression-bodied functions use =>
let double = fn(x) => x * 2;

// Functions are values; closures capture their environment.
fn makeCounter() {
  let n = 0;
  return fn() => n += 1;
}

let next = makeCounter();
print(next(), next()); // 1 2
```

User functions have **strict arity**: calling `f(1, 2)` when `f` takes one
argument is an error. Built-in callbacks are flexible and pass only as many
arguments as your callback declares.

### Arrays

```voltz
let xs = [3, 1, 2];

xs.push(4);            // mutates, returns xs
xs.pop();              // 4
xs.length              // 3
xs.sort()              // [1, 2, 3]  (returns a new array)
xs.reverse()           // [2, 1, 3]
xs.join("-")           // 3-1-2
xs.contains(2)         // true
xs.indexOf(2)          // 2
xs.slice(0, 2)         // [3, 1]
```

Higher-order methods make pipelines pleasant:

```voltz
let result = [1, 2, 3, 4]
  .map(fn(x) => x * x)
  .filter(fn(x) => x % 2 == 0)
  .reduce(fn(acc, x) => acc + x, 0);

print(result); // 20
```

Also available: `forEach`, `find`, `some`, `every`, and `sort(comparator)`.
Indexes may be negative (`xs[-1]` is the last element).

### Maps

Maps are string-keyed and preserve insertion order:

```voltz
let person = {name: "Ada", age: 36};

print(person.name);       // Ada
print(person["age"]);     // 36
print(person.missing);    // nil

person.age += 1;
person.city = "London";

print(person.keys());     // ["name", "age", "city"]
print(person.values());
print(person.has("age")); // true
print(person.get("x", 0)); // 0
```

Map methods: `keys()`, `values()`, `has()`, `get(key, default)`, `delete(key)`,
and the `length` property. A missing key reads as `nil`.

### Built-in functions

| Function | Description |
| --- | --- |
| `print(...)` | write values separated by spaces |
| `str(x)` / `int(x)` / `float(x)` | conversion |
| `type(x)` | `"number"`, `"string"`, `"bool"`, `"nil"`, `"array"`, `"map"`, `"function"` |
| `len(x)` | length of a string, array or map |
| `range(stop)` / `range(start, stop[, step])` | array of numbers |
| `input(prompt?)` | read a line from stdin |
| `window(text, title?)` | open a desktop window showing `text` until closed |
| `game(settings)` | run a real-time 2D GUI game with drawing and keyboard input |
| `game3d(settings)` | run a real-time 3D GUI game with a perspective camera |
| `clock()` | seconds from a high-resolution timer |
| `assert(cond, message?)` | runtime error when the condition is falsy |
| `exit(code?)` | leave the program |
| `abs(n)`, `min(...)`, `max(...)`, `sum(array)` | numeric helpers |
| `Math` | `PI`, `E`, `TAU`, `sqrt`, `abs`, `floor`, `ceil`, `round`, `pow`, `sin`, `cos`, `tan`, `log`, `log10`, `exp`, `random` |
| `args` | array of command-line arguments after the script path |

### Desktop windows

`window(text, title?)` opens a real window with a centered message and a Close
button, then blocks until the window is closed:

```voltz
window("hello, world!");
window("hello, Voltz!", "Greeting");
```

Windows use Tkinter, which ships with the standard Python installer on Windows
and macOS. Closing the window, pressing **Esc** or **Enter**, or clicking
**Close** resumes the program. GUI examples live in `examples/gui/`:

```powershell
voltz run examples/gui/hello_window.voltz
voltz run examples/gui/greeting.voltz Ada
voltz run examples/gui/message_board.voltz
```

If Tkinter is missing, `window()` raises a normal Voltz `RuntimeError` with a
hint instead of crashing the interpreter.

### GUI games

`game(settings)` opens a real-time game window. It blocks until the player
closes it, just like `window()`. A complete game is built from a settings map:

```voltz
let state = { x: 320, y: 240, score: 0 };

game({
  title: "My Game",
  width: 640,
  height: 480,
  fps: 60,
  background: "#0b1020",
  state: state,

  update: fn(state, dt, keys) {
    if keys.contains("Left")  { state.x -= 240 * dt; }
    if keys.contains("Right") { state.x += 240 * dt; }
  },

  draw: fn(state, screen) {
    screen.clear("#0b1020");
    screen.circle(state.x, state.y, 18, "#00e5ff");
    screen.text("Score ${state.score}", 16, 14, "#ffffff", 20);
  },

  keys: {
    "space": fn(state) { state.score += 1; }
  }
});
```

The `screen` map has:

| Method | Description |
| --- | --- |
| `clear(color?)` | clear the canvas |
| `rect(x, y, width, height, color)` | filled rectangle |
| `circle(x, y, radius, color)` | filled circle |
| `line(x1, y1, x2, y2, color, width?)` | line |
| `text(text, x, y, color?, size?)` | text |
| `width`, `height` | canvas size |

`update(state, dt, keys)` runs once per frame. `dt` is the seconds since the
last frame and `keys` is the list of keys currently held down. `draw(state,
screen)` runs after `update`. The optional `keys` map fires on the first press
of a key, so it is a good place for jumps, restarts and one-shot actions.
Press **Esc** or close the window to stop the game.

A full playable example is in `examples/gui/catch_the_dot.voltz`:

```powershell
voltz run examples/gui/catch_the_dot.voltz
```

### 3D games

`game3d(settings)` uses the same settings map and game loop as `game()`, but
the `draw` callback receives a `world` instead of a flat `screen`. The world
has a perspective camera and a handful of 3D primitives, all rendered with
Tkinter and no extra packages:

```voltz
let state = { x: 0, z: 0, yaw: 0, score: 0 };

game3d({
  title: "My 3D Game",
  width: 640,
  height: 480,
  fps: 60,
  background: "#060a16",
  state: state,

  update: fn(state, dt, keys) {
    if keys.contains("Left")  { state.yaw -= 2 * dt; }
    if keys.contains("Right") { state.yaw += 2 * dt; }
    if keys.contains("Up") {
      state.x += Math.sin(state.yaw) * 5 * dt;
      state.z += Math.cos(state.yaw) * 5 * dt;
    }
  },

  draw: fn(state, world) {
    world.clear("#060a16");
    world.camera(state.x, 1.6, state.z, state.yaw, -4, 68);
    world.grid(24, 2, "#16203a");
    world.cube(0, 0.5, 8, 1, "#00e5ff", clock() * 40);
    world.text("Score ${state.score}", 16, 14, "#ffffff", 20);
  },

  keys: {
    "space": fn(state) { state.score += 1; }
  }
});
```

The `world` map has:

| Method | Description |
| --- | --- |
| `camera(x, y, z, yaw, pitch, fov?)` | place the camera; angles in degrees |
| `clear(color?)` | clear the canvas |
| `line(x1, y1, z1, x2, y2, z2, color, width?)` | 3D line |
| `point(x, y, z, color, size?)` | screen-aligned dot |
| `poly([[x, y, z], ...], color)` | filled 3D polygon |
| `cube(x, y, z, size, color, yaw?)` | shaded, rotated cube |
| `grid(size, spacing, color)` | ground grid centred on the origin |
| `rect(x, y, width, height, color)` | 2D HUD rectangle |
| `text(text, x, y, color?, size?)` | 2D HUD text |
| `width`, `height` | canvas size |

World space uses **+X right**, **+Y up** and **+Z forward**. At `yaw = 0` the
camera looks down +Z. `update`, `draw` and the `keys` map behave exactly as
they do in `game()`. The renderer sorts cube faces by depth and clips geometry
behind the camera, so it stays correct as you move around.

A full first-person example is in `examples/gui/cube_hunt_3d.voltz`:

```powershell
voltz run examples/gui/cube_hunt_3d.voltz
```

---

## Errors that help

Voltz reports the file, line, column, the offending source line, and a caret:

```voltz
let count = 0;

fn total(items) {
  let sum = 0;
  for item in items { sum += item; }
  return cuont + sum;
}

print(total([1, 2, 3]));
```

```
$ python -m voltz app.voltz

RuntimeError: Undefined variable 'cuont'
  --> app.voltz:6:10
   |
 6 |   return cuont + sum;
   |          ^
  hint: Did you mean 'count'?
  stack trace:
    at total (app.voltz:9)
```

Syntax errors are reported before anything runs. Runtime errors carry a call
stack, and the REPL keeps functions alive across entries.

---

## Command line

```
  voltz                       start the REPL
  voltz run <file.voltz>      run a program
  voltz <file.voltz>          same as run
  voltz repl                  start the REPL
  voltz shell                 open the Voltz command prompt
  voltz ide [file.voltz]      open the Voltz desktop IDE
  voltz --tokens <file>       print the token stream
  voltz --ast <file>          print the parsed syntax tree
  voltz --no-color            disable ANSI colours
  voltz --version             print the version
  voltz --help                show this help
```

Program arguments become the global `args` array:

```powershell
python -m voltz examples/hello.voltz Anuga
# hello, Anuga!
```

Set `NO_COLOR=1` to disable ANSI colours.

### REPL

```
$ python -m voltz

Voltz 1.2.2 - a small language with a spark
Type :help for commands, Ctrl+D (Ctrl+Z on Windows) to exit.

>>> let xs = [1, 2, 3];
>>> xs.map(fn(x) => x * 10)
[10, 20, 30]
>>> fn square(x) => x * x;
>>> square(12)
144
```

Commands: `:help`, `:vars`, `:var_build`, `:var_change`, `:var_show`,
`:var_delete`, `:var_add`, `:builtins`, `:type`, `:time`, `:tokens`, `:ast`,
`:history`, `:load`, `:run`, `:pwd`, `:cd`, `:ls`, `:add_customs`, `:addons`,
`:examples`, `:voltz_ide`, `:shell`, `:reset`, `:clear`, `:version`, `:about`,
`:quit`.
Multi-line input is detected automatically.

### REPL inspection commands

The REPL doubles as a workbench. `:type` names the type of an expression,
`:time` reports how long a snippet takes, and `:tokens` / `:ast` expose the
pipeline:

```
>>> :type 1 + 2
number
>>> :time [1, 2, 3].map(fn(x) => x * x)
[1, 4, 9]
took 0.17 ms
>>> :tokens let x = 1;
   1:1    let          'let'
   1:5    IDENT        'x'
   1:7    =            '='
   1:9    NUMBER       '1'
   1:10   ;            ';'
   1:11   EOF          ''
>>> :ast 1 + 2
Block(statements=[ExprStmt(expr=Binary(op='+', ...
```

`:builtins` lists everything installed by the runtime, `:history` shows what
you have typed (`:history 10`, `:history clear`), and `:pwd` / `:cd` / `:ls`
move around the filesystem without leaving the session. `:help <command>`
explains a single command:

```
>>> :help time
:time <code>
  run code and report how long it took
```

`:run <file>` is an alias for `:load <file>`; both execute a program in the
current session so its functions and variables stay available.

At the `>>>` prompt you type **Voltz code**, not shell commands. A bare word
like `hu` is an undefined variable and produces an error; that is expected.

### REPL variable commands

`:var_build` and `:var_change` ask for the name and value interactively, or
take them as arguments:

```
>>> :var_build
What would you like to name your variable? count
Start number (blank for 0, or 'none'): 10
count = 10
created variable 'count'

>>> :var_change count 25
count = 25

>>> :var_add count 5
count = 30

>>> :var_show count
count = 30

>>> :var_delete count
deleted variable 'count'
```

- `:var_build` creates a number variable. A blank start value or `none` means `0`.
- `:var_change` sets a variable to a new number.
- `:var_show [name]` prints one variable.
- `:var_delete [name]` removes a variable.
- `:var_add [name] [amount]` adds to a number (default `1`; use `-1` to subtract).
- `:vars` / `:var_list` list everything you have defined.
- `:examples` lists the bundled example programs.

### Addons: extra REPL commands

`:add_customs` installs a `.addon` command pack. A starter pack ships with
Voltz and adds 18 text, number and fun commands:

```
>>> :add_customs text-tools
installed addon 'Text Tools' (18 commands)
  :upper <text>
  :lower <text>
  ...

>>> :upper hello world
HELLO WORLD

>>> :sum 1 2 3 4
10

>>> :table 3
3 x 1 = 3
3 x 2 = 6
...
```

Install without typing a path:

```
>>> :add_customs
Path to the .addon file (or 'list'): C:\Downloads\my-pack.addon
```

Other forms:

```
:add_customs list              list installed addons
:addons                        same thing
:add_customs remove <name>     uninstall an addon
:add_customs dir               show the addons folder
:add_customs help              show the addon file format
```

Installed addons live in `%LOCALAPPDATA%\Voltz\addons` and load automatically
at the start of every REPL session.

#### Writing an addon

An `.addon` file is JSON. Each command contains a small Voltz snippet. The
snippet sees `arg` (the raw text after the command), `argv` (that text split
into words) and `addon` (the addon's name):

```json
{
  "format": "voltz-addon",
  "name": "my-commands",
  "title": "My Commands",
  "version": "1.0.0",
  "author": "You",
  "description": "A couple of handy commands.",
  "commands": [
    {
      "name": "hello",
      "usage": "<name>",
      "description": "Say hello.",
      "code": "print('hello, ' + arg + '!');"
    },
    {
      "name": "double",
      "usage": "<number>",
      "description": "Double a number.",
      "code": "print(float(argv[0]) * 2);"
    }
  ]
}
```

A command can run a bundled Voltz file instead of an inline snippet:

```json
{
  "name": "game",
  "description": "Play Catch the Dot.",
  "file": "examples/gui/catch_the_dot.voltz"
}
```

Use either `"code"` or `"file"`, not both. The file path is relative to the
Voltz bundle. Optional `setup` Voltz code runs once when the addon loads, which
is useful for helper functions shared by several commands. Command names
cannot clash with built-in commands or with commands from another addon.

### Desktop IDE

Voltz ships with a small IDE built on Tkinter, so there is nothing extra to
install:

```powershell
voltz ide
voltz ide examples/hello.voltz
python -m voltz.ide
```

Or from inside the REPL:

```
>>> :voltz_ide
launching Voltz IDE - the REPL stays open
```

The IDE has:

- a syntax-highlighted editor with line numbers and a current-line marker
- an explorer for `.voltz` files in the current workspace, plus the examples
- **F5** to run the buffer in a separate process, with streamed output
- **F6** to stop a running program and **Ctrl+F5** to check syntax only
- **Ctrl+S** save, **Ctrl+O** open, **Ctrl+N** new, **Ctrl+/** toggle comment
- a draggable editor/output split and zoom controls

If the IDE cannot start, check `%TEMP%\voltz-ide.log`. On systems without
Tkinter, `:voltz_ide` prints a short explanation and the REPL keeps working.

---

## Project layout

```
voltz-lang/
  voltz/
    __init__.py        package entry point and version
    __main__.py        enables python -m voltz
    cli.py             command-line interface
    repl.py            interactive shell
    shell.py           the Voltz command prompt for Windows, macOS and Linux
    ide.py             IDE launcher and process management
    ide_app.py         Tkinter editor, explorer and runner
    gui.py             window() support built on Tkinter
    game.py            real-time 2D game loop and canvas drawing
    game3d.py          perspective camera and 3D primitives
    addons.py          .addon command packs
    runtime.py         frozen/source path helpers
    lexer.py           hand-written tokenizer
    tokens.py          token and keyword definitions
    ast_nodes.py       AST dataclasses
    parser.py          recursive-descent parser
    interpreter.py     tree-walking evaluator
    environment.py     lexical scopes
    values.py          runtime values, formatting, equality
    builtins.py        print, range, Math, and friends
    errors.py          diagnostics and stack traces
    style.py           ANSI colours
  examples/            runnable example programs (gui/ opens windows and games)
  addons/              bundled .addon command packs
  assets/              logo, wordmark and social preview artwork
  tests/               unittest suite (220+ tests)
  packaging/           release build and install scripts
  release/             generated release artifacts
  editors/vscode/      syntax highlighting extension
  .github/workflows/   continuous integration
  docs/grammar.md      EBNF grammar
```

The pipeline is:

```
source text -> Lexer -> tokens -> Parser -> AST -> Interpreter -> output
```

No parser generators, no AST libraries, no runtime packages.

---

## How it works (the short version)

1. **Lexing** turns characters into tokens, tracking line and column. It skips
   comments and understands string interpolation well enough to keep quotes
   inside `${...}` from ending the string.
2. **Parsing** is recursive descent with precedence climbing. The precedence
   ladder is assignment, ternary, `or`, `and`, equality, comparison, term,
   factor, unary, power, postfix, primary.
3. **Evaluation** walks the AST. Each block, loop iteration and function call
   creates an `Environment`; closures hold a reference to the environment they
   were created in. `return`, `break` and `continue` are implemented with small
   internal exception types.
4. **Errors** are `VoltzError` values carrying a source location, an optional
   hint, and a snapshot of the call stack. The CLI and REPL render them with a
   source snippet and caret.

---

## Design notes

- **Small, but not toy-sized.** Closures, first-class functions, higher-order
  array methods, string interpolation, maps and stack traces all work.
- **No implicit conversions in arithmetic.** `1 + "2"` is an error, not `"12"`.
  Use `str()` or `int()`.
- **Maps are string-keyed.** This keeps `person.name` and `person["name"]`
  consistent and avoids surprising key coercion.
- **Strings are immutable.** Array and map contents are mutable.
- **One number type.** Integers and floats coexist; `/` always returns a float.
- **Strict arity for named functions**, flexible arity for callbacks.
- **The REPL echoes expressions** so `2 + 2` prints `4`, but `print(2 + 2)`
  prints `4` only once.

---

## Tests

```powershell
python -m unittest discover -s tests -v
```

The suite covers literals, interpolation edge cases, precedence, assignment,
scoping, closures, recursion, arrays, maps, every built-in method, error
messages, and every example program.

---

## Troubleshooting

**`voltz` is not recognised.** Use `python -m voltz` from the project folder,
`.\voltz.cmd` in PowerShell, or install the command:

```powershell
pip install -e .
```

If `pip` says the script directory is not on `PATH`, add the directory printed
in the warning, or keep using `python -m voltz`.

**I see raw characters like `←[1m`.** Your console did not accept ANSI colour
codes. Voltz detects this and disables colour automatically in current versions.
If it still happens, run with `--no-color` or set `NO_COLOR=1`:

```powershell
voltz --no-color
$env:NO_COLOR = "1"
```

**Nothing happens when I type a word in the REPL.** The REPL expects Voltz code.
Try `print("hello")`, or `:help` for REPL commands.

---

## Roadmap

- Modules and `import`
- Structs or classes
- `try` / `throw`
- File I/O in the standard library
- A bytecode compiler and VM behind the same AST
- An LSP server and a proper VS Code extension package
- A formatter and a static linter

---

## Editor support

A minimal VS Code extension lives in [`editors/vscode`](editors/vscode). It
provides syntax highlighting, bracket matching and comment toggling for
`.voltz` files.

---

Voltz 1.2.2 — built from scratch, one token at a time.
