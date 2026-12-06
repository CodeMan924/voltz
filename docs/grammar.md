# Voltz grammar

This is the grammar implemented by `voltz/parser.py`. It is written in a
notation close to EBNF: `{ x }` means zero or more, `[ x ]` means optional,
and `|` separates alternatives.

```ebnf
program        = { statement } EOF ;

statement      = "let" IDENT "=" expression ";"?
               | "const" IDENT "=" expression ";"?
               | "fn" IDENT parameters function-body
               | "if" expression block [ "else" ( if-statement | block ) ]
               | "while" expression block
               | "for" IDENT "in" expression block
               | "return" [ expression ] ";"?
               | "break" ";"?
               | "continue" ";"?
               | block
               | expression ";"? ;

block          = "{" { statement } "}" ;

parameters     = "(" [ IDENT { "," IDENT } [ "," ] ] ")" ;

function-body  = block
               | "=>" expression ;

expression     = assignment ;

assignment     = ternary [ assign-op assignment ] ;
assign-op      = "=" | "+=" | "-=" | "*=" | "/=" | "%=" ;

ternary        = logic-or [ "?" ternary ":" assignment ] ;

logic-or       = logic-and { ( "||" | "or" ) logic-and } ;
logic-and      = equality { ( "&&" | "and" ) equality } ;
equality       = comparison { ( "==" | "!=" ) comparison } ;
comparison     = term { ( "<" | "<=" | ">" | ">=" ) term } ;
term           = factor { ( "+" | "-" ) factor } ;
factor         = unary { ( "*" | "/" | "%" ) unary } ;
unary          = ( "!" | "not" | "-" ) unary
               | power ;
power          = postfix [ "**" unary ] ;
postfix        = primary { call | index | property } ;

call           = "(" [ expression { "," expression } [ "," ] ] ")" ;
index          = "[" expression "]" ;
property       = "." IDENT ;

primary        = NUMBER
               | STRING
               | "true" | "false" | "nil"
               | IDENT
               | "(" expression ")"
               | array
               | map
               | function-expression ;

array          = "[" [ expression { "," expression } [ "," ] ] "]" ;

map            = "{" [ pair { "," pair } [ "," ] ] "}" ;
pair           = IDENT ":" expression       (* string key shorthand *)
               | expression ":" expression ;

function-expression = "fn" parameters function-body ;
```

## Notes

- **Precedence, lowest to highest:** assignment, ternary, `or`, `and`, equality,
  comparison, `+ -`, `* / %`, unary, power, postfix, primary. Power and
  assignment are right-associative; everything else is left-associative.
- `-2 ** 2` parses as `-(2 ** 2)` and evaluates to `-4`.
- `**` is right-associative: `2 ** 3 ** 2` is `2 ** 9 = 512`.
- A bare identifier immediately followed by `:` inside a map is a literal
  string key: `{name: 1}` is `{"name": 1}`. Parenthesize to use a computed key:
  `{(k): 1}`.
- Semicolons are required between statements, but may be omitted before `}` or
  at end of file.
- `break` and `continue` are only legal inside a loop. `return` is only legal
  inside a function. Both are checked at parse time.
- `if`, `while` and `for` bodies must be braced blocks. There is no
  single-statement form.
- Strings accept `"..."` and `'...'` quotes and support `${expression}`
  interpolation. Interpolation may contain nested braces and strings.
- Line comments start with `//` or `#`. Block comments use `/* ... */` and do
  not nest.
