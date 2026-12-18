# SPDX-License-Identifier: Apache-2.0
"""Lower a bounded scalar subset of reference Rattle MIR to Google XLS IR."""
import operator
import re
from dataclasses import dataclass


def require(ok, why):
    if not ok:
        raise ValueError(why)


def parse(text):
    """The AnTT exporter emits only parenthesized lists, names and naturals."""
    stack = [[]]
    for token in re.findall(r'[()]|[^()\s]+', text):
        if token == '(':
            stack.append([])
        elif token == ')':
            require(len(stack) > 1, "unexpected close parenthesis")
            group = stack.pop()
            stack[-1].append(group)
        else:
            require(re.fullmatch(r'[a-z_0-9]+', token), f"bad token {token!r}")
            stack[-1].append(int(token) if token.isdecimal() else token)
    require(len(stack) == 1 and len(stack[0]) == 1, "expected one MIR function")
    return stack[0][0]


WIDTH = {"bool": 1, "u8": 8, "u16": 16, "u32": 32}


# Port names are positional because the reference MIR only carries types here.
SIGNATURES = {
    "alu": (("a", "b", "op"), ("u8", "u8", "u8"), "u8"),
    "crc16_modbus": (("seed", "data"), ("u16", "u8"), "u16"),
}
COMPARE = {"eq": operator.eq, "ne": operator.ne, "ult": operator.lt,
           "ule": operator.le, "ugt": operator.gt, "uge": operator.ge}


@dataclass(frozen=True)
class Wire:
    name: str
    ty: str
    lo: int
    hi: int


class Lower:
    """Symbolically execute the two successors of a branch, then mux returns.

    Intervals conservatively reject strict arithmetic, casts or shift amounts
    that might fault. Loops are expanded within a fixed work budget. No general pointers or heap.
    """
    def __init__(self):
        self.lines = []
        self.types = []
        self.nodes = {}
        self.loop_visits = 0
        self.steps = 0

    def promote(self, statements, live):
        """Turn directly addressed, scoped scalar temporaries into fresh locals.

        with_storage is not a jump target. Dereferencing an alias, escaping an
        address, or using a cell outside its lifetime is deliberately unsupported.
        """
        def local(pointer, ty):
            require(pointer in live and self.types[live[pointer]] == ty,
                    f"invalid scalar access through {pointer}")
            return live[pointer]

        for stmt in statements:
            tag, *args = stmt
            if tag == "storage":
                pointer, ty, *inner = args
                require(self.types[pointer] == "non_null" and (ty in WIDTH or ty == "unit")
                        and pointer not in live,
                        f"unsupported storage for {pointer}")
                fresh = len(self.types)
                self.types.append(ty)
                yield ["invalidate", fresh]
                yield from self.promote(inner, {**live, pointer: fresh})
            elif tag == "store":
                pointer, ty, x = args
                yield ["set", local(pointer, ty), x]
            elif tag == "set" and args[1][0] == "load":
                _, pointer, ty = args[1]
                yield ["set", args[0], ["copy", local(pointer, ty)]]
            elif tag in ("block", "loop"):
                yield [tag, *self.promote(args, live)]
            elif tag == "if":
                cond, yes, no = args
                yield ["if", cond, [yes[0], *self.promote(yes[1:], live)],
                       [no[0], *self.promote(no[1:], live)]]
            else:
                yield stmt

    def emit(self, ty, expr, lo=0, hi=None):
        require(ty in WIDTH, f"unsupported live type: {ty}")
        limit = 1 << WIDTH[ty]
        if hi is None:
            hi = limit - 1
        require(0 <= lo <= hi < limit, f"possible {ty} overflow: {expr} in [{lo}, {hi}]")
        key = (ty, expr)
        if key not in self.nodes:
            name = f"v{len(self.nodes)}"
            self.lines.append(f"  {name}: bits[{WIDTH[ty]}] = {expr}")
            self.nodes[key] = Wire(name, ty, lo, hi)
        return self.nodes[key]

    def expr(self, e, env):
        kind, *args = e
        if kind == "copy":
            local, = args
            require(local in env, f"uninitialized local {local}")
            return env[local]
        if kind == "const":
            ty, n = args
            if ty == "unit" and n == 0:
                return Wire("", "unit", 0, 0)  # discarded assignment result, no hardware
            return self.emit(ty, f"literal(value={n})", n, n)
        if kind == "cast":
            src, dst, arg = args
            x = self.expr(arg, env)
            require(x.ty == src and dst in WIDTH, "invalid cast types")
            if dst == src:
                return x
            width = WIDTH[dst]
            op = (f"zero_ext({x.name}, new_bit_count={width})" if width > WIDTH[src]
                  else f"bit_slice({x.name}, start=0, width={width})")
            return self.emit(dst, op, x.lo, x.hi)
        require(kind in {"not", "and", "or", "xor", "shl", "shr", "add", "sub", "mul",
                         "eq", "ne", "ult", "ule", "ugt", "uge"}, f"unsupported MIR: {kind}")
        ty, first, *others = args
        x = self.expr(first, env)
        require(x.ty == ty, f"expected {ty}, got {x.ty}")
        if kind == "not":
            require(not others, "unexpected unary operands")
            return self.emit(ty, f"not({x.name})")
        second, = others
        y = self.expr(second, env)
        if kind in ("shl", "shr"):
            require(y.hi < WIDTH[ty], f"shift amount may exceed {WIDTH[ty] - 1}")
            return self.emit(ty, f"{kind}l({x.name}, {y.name})")
        require(y.ty == ty, "operand width mismatch")
        if kind == "mul":
            return self.emit(ty, f"umul({x.name}, {y.name})", x.lo * y.lo, x.hi * y.hi)
        if kind in COMPARE and x.lo == x.hi and y.lo == y.hi:
            # Only fold comparisons when both values are known exactly.
            return self.expr(["const", "bool", int(COMPARE[kind](x.lo, y.lo))], env)
        expr = f"{kind}({x.name}, {y.name})"
        if kind == "add":
            return self.emit(ty, expr, x.lo + y.lo, x.hi + y.hi)
        if kind == "sub":
            return self.emit(ty, expr, x.lo - y.hi, x.hi - y.lo)
        if kind == "and":
            return self.emit(ty, expr, 0, min(x.hi, y.hi))
        if kind in ("or", "xor"):
            return self.emit(ty, expr)
        return self.emit("bool", expr)

    def run(self, todo, env, blocks):
        # blocks[0] is the continuation immediately after the innermost block.
        while True:
            self.steps += 1
            require(self.steps <= 200000, "MIR expansion budget exceeded")
            if not todo:
                require(blocks, "fell off end without returning")
                todo, blocks = blocks[0], blocks[1:]
                continue
            statement, todo = todo[0], todo[1:]
            tag, *args = statement
            if tag == "invalidate":
                env.pop(args[0], None)
            elif tag == "set":
                slot, expr = args
                value = self.expr(expr, env)
                require(0 <= slot < len(self.types) and self.types[slot] == value.ty,
                        f"type mismatch writing local {slot}")
                env[slot] = value
            elif tag == "block":
                blocks, todo = [todo] + blocks, args
            elif tag == "loop":
                # MIR fallthrough and exit 0 both jump back to this loop.
                self.loop_visits += 1
                require(self.loop_visits <= 64, "unsupported loop expansion beyond 64 visits")
                blocks, todo = [[statement] + todo] + blocks, args
            elif tag == "exit":
                depth, = args
                require(0 <= depth < len(blocks), "exit outside block")
                todo, blocks = blocks[depth], blocks[depth+1:]
            elif tag == "if":
                cond, yes, no = args
                test = self.expr(cond, env)
                require(test.ty == "bool" and yes[0] == "then" and no[0] == "else",
                        "invalid conditional")
                if test.lo == test.hi:
                    todo = (yes if test.lo else no)[1:] + todo
                    continue
                a = self.run(yes[1:] + todo, env.copy(), blocks)
                b = self.run(no[1:] + todo, env.copy(), blocks)
                require(a.ty == b.ty, "branches return different types")
                return self.emit(a.ty, f"sel({test.name}, cases=[{b.name}, {a.name}])",
                                 min(a.lo, b.lo), max(a.hi, b.hi))
            elif tag == "return":
                result, = args
                return self.expr(result, env)
            else:
                raise ValueError(f"unsupported or reachable invalid MIR statement: {tag}")

    def compile(self, fn, top="alu"):
        tag, args, ret, locals_, body = fn
        require(top in SIGNATURES, f"unknown top {top}")
        names, params, output = SIGNATURES[top]
        require(tag == "fn" and args == ["args", *params] and ret == output,
                f"{top} expects ({', '.join(params)}) -> {output}")
        require(locals_[0] == "locals" and body[0] == "body", "invalid MIR structure")
        self.types = args[1:] + locals_[1:]
        env = {i: Wire(name, ty, 0, (1 << WIDTH[ty]) - 1)
               for i, (name, ty) in enumerate(zip(names, params))}
        statements = list(self.promote(body[1:], {}))
        result = self.run(statements, env, [])
        require(result.ty == ret, "wrong return type")
        ports = ", ".join(f"{n}: bits[{WIDTH[t]}]" for n, t in zip(names, params))
        return "\n".join([
            f"package rattle_{top}", "",
            f"top fn {top}({ports}) -> bits[{WIDTH[ret]}] {{",
            *self.lines, f"  ret answer: bits[{WIDTH[ret]}] = identity({result.name})", "}", ""
        ])
