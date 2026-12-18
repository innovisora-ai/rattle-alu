# SPDX-License-Identifier: Apache-2.0
"""Lower a small, acyclic subset of reference Rattle MIR to Google XLS IR."""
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


@dataclass(frozen=True)
class Wire:
    name: str
    ty: str
    lo: int
    hi: int


class Lower:
    """Symbolically execute the two successors of a branch, then mux returns.

    Intervals conservatively reject strict arithmetic, casts or shift amounts
    that might fault. No pointer, loop, calling convention or heap is modeled.
    """
    def __init__(self):
        self.lines = []
        self.types = []
        self.nodes = {}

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
                require(self.types[pointer] == "non_null" and ty in WIDTH and pointer not in live,
                        f"unsupported storage for {pointer}")
                fresh = len(self.types)
                self.types.append(ty)
                yield from self.promote(inner, {**live, pointer: fresh})
            elif tag == "store":
                pointer, ty, x = args
                yield ["set", local(pointer, ty), x]
            elif tag == "set" and args[1][0] == "load":
                _, pointer, ty = args[1]
                yield ["set", args[0], ["copy", local(pointer, ty)]]
            elif tag == "block":
                yield ["block", *self.promote(args, live)]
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
        require(kind in {"not", "and", "or", "xor", "shl", "shr", "add", "sub",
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
            if not todo:
                require(blocks, "fell off end without returning")
                todo, blocks = blocks[0], blocks[1:]
                continue
            (tag, *args), todo = todo[0], todo[1:]
            if tag == "set":
                slot, expr = args
                value = self.expr(expr, env)
                require(0 <= slot < len(self.types) and self.types[slot] == value.ty,
                        f"type mismatch writing local {slot}")
                env[slot] = value
            elif tag == "block":
                blocks, todo = [todo] + blocks, args
            elif tag == "exit":
                depth, = args
                require(0 <= depth < len(blocks), "exit outside block")
                todo, blocks = blocks[depth], blocks[depth+1:]
            elif tag == "if":
                cond, yes, no = args
                test = self.expr(cond, env)
                require(test.ty == "bool" and yes[0] == "then" and no[0] == "else",
                        "invalid conditional")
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

    def compile(self, fn):
        tag, args, ret, locals_, body = fn
        require(tag == "fn" and args == ["args", "u8", "u8", "u8"] and ret == "u8",
                "expected one (u8, u8, u8) -> u8 function")
        require(locals_[0] == "locals" and body[0] == "body", "invalid MIR structure")
        self.types = args[1:] + locals_[1:]
        env = {i: Wire(name, "u8", 0, 255) for i, name in enumerate(("a", "b", "op"))}
        statements = list(self.promote(body[1:], {}))
        result = self.run(statements, env, [])
        require(result.ty == ret, "wrong return type")
        return "\n".join([
            "package rattle_alu", "",
            "top fn alu(a: bits[8], b: bits[8], op: bits[8]) -> bits[8] {",
            *self.lines, f"  ret answer: bits[8] = identity({result.name})", "}", ""
        ])
