"""Small expression language shared by concrete evaluation and the SMT encoding.

Having one definition means an invariant's dependencies come from the expression
itself, and concrete evaluation can cross-check the solver.

Name prefixes: "sem:" is a semantic predicate, "?" is a free outcome variable.
"""
from dataclasses import dataclass

import z3


class Expr:
    def reads(self):
        raise NotImplementedError

    def eval(self, env):
        raise NotImplementedError

    def z3(self, ctx):
        raise NotImplementedError


@dataclass(frozen=True)
class Var(Expr):
    name: str

    def reads(self):
        return frozenset({self.name})

    def eval(self, env):
        return env[self.name]

    def z3(self, ctx):
        return ctx[self.name]


@dataclass(frozen=True)
class Const(Expr):
    value: object

    def reads(self):
        return frozenset()

    def eval(self, env):
        return self.value

    def z3(self, ctx):
        return z3.BoolVal(self.value) if isinstance(self.value, bool) else z3.IntVal(self.value)


class _Nary(Expr):
    def __init__(self, *args):
        self.args = args

    def reads(self):
        return frozenset().union(*(a.reads() for a in self.args))


class Not(_Nary):
    def eval(self, env):
        return not self.args[0].eval(env)

    def z3(self, ctx):
        return z3.Not(self.args[0].z3(ctx))


class And(_Nary):
    def eval(self, env):
        return all(a.eval(env) for a in self.args)

    def z3(self, ctx):
        return z3.And(*[a.z3(ctx) for a in self.args])


class Or(_Nary):
    def eval(self, env):
        return any(a.eval(env) for a in self.args)

    def z3(self, ctx):
        return z3.Or(*[a.z3(ctx) for a in self.args])


class Le(_Nary):
    def eval(self, env):
        return self.args[0].eval(env) <= self.args[1].eval(env)

    def z3(self, ctx):
        return self.args[0].z3(ctx) <= self.args[1].z3(ctx)


class Add(_Nary):
    def eval(self, env):
        return self.args[0].eval(env) + self.args[1].eval(env)

    def z3(self, ctx):
        return self.args[0].z3(ctx) + self.args[1].z3(ctx)


class Ite(_Nary):
    def eval(self, env):
        return self.args[1].eval(env) if self.args[0].eval(env) else self.args[2].eval(env)

    def z3(self, ctx):
        return z3.If(self.args[0].z3(ctx), self.args[1].z3(ctx), self.args[2].z3(ctx))
