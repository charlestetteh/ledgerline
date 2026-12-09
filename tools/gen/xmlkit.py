"""Small helpers for writing fact-dictionary XML without the boilerplate.

Used by the tools/gen/*.py scripts that write rules/additions-ty2026/*.xml. The XML files are
committed; rerun a script only when its rules change.
"""
from textwrap import indent


def dep(path: str) -> str:
    return f'<Dependency path="{path}" />'


def dollar(v) -> str:
    return f"<Dollar>{v}</Dollar>"


def op(tag: str, *children: str) -> str:
    return f"<{tag}>\n" + indent("\n".join(children), "  ") + f"\n</{tag}>"


def sub(minuend: str, *subtrahends: str) -> str:
    return op("Subtract", op("Minuend", minuend), op("Subtrahends", *subtrahends))


def cmp(tag: str, left: str, right: str) -> str:
    return op(tag, op("Left", left), op("Right", right))


def switch(*cases: tuple[str, str]) -> str:
    """switch((when, then), ..., ("else", then))"""
    return op("Switch", *[op("Case", op("When", "<True />" if w == "else" else w), op("Then", t)) for w, t in cases])


def or_zero(path: str) -> str:
    """An optional entry: its value when entered, otherwise zero."""
    return switch((op("IsComplete", dep(path)), dep(path)), ("else", dollar(0)))


def rate(fraction: str, x: str) -> str:
    return op("Multiply", f"<Rational>{fraction}</Rational>", x)


def if_joint(then: str, otherwise: str = "<Dollar>0</Dollar>") -> str:
    return switch((dep("/isFilingStatusMFJ"), then), ("else", otherwise))


def fact(path: str, name: str, body: str, description: str = "", extra: str = "") -> str:
    d = f"\n  <Description>{description}</Description>" if description else ""
    e = f"\n  {extra}" if extra else ""
    return f'<Fact path="{path}">\n  <Name>{name}</Name>{d}{e}\n' + indent(body, "  ") + "\n</Fact>"


def derived(path: str, name: str, expr: str, description: str = "", extra: str = "") -> str:
    return fact(path, name, op("Derived", expr), description, extra)


def writable(path: str, name: str, kind: str = "<Dollar />", limit: str = "", description: str = "") -> str:
    if kind == "<Dollar />" and not limit:
        limit = op('Limit type="Min"', dollar(0)).replace('</Limit type="Min">', "</Limit>")
    return fact(path, name, op("Writable", *( [kind] + ([limit] if limit else []) )), description)


def module(header: str, facts: list[str]) -> str:
    body = indent("\n\n".join(facts), "    ")
    return (f'<?xml-model href="./FactDictionaryModule.rng"?>\n<!--{header}-->\n'
            f"<FactDictionaryModule>\n  <Facts>\n\n{body}\n\n  </Facts>\n</FactDictionaryModule>\n")
