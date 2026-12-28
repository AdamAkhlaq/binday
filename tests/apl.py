"""Works out what an APL document says, using just enough of APL's expression language
for our documents. It checks wording and dates, not layout."""

import math
import re

TOKEN = re.compile(r"\d+(?:\.\d+)?|'[^']*'|\w+|[=<>!]=|&&|\|\||[^\s\w]")
MATH = {"min": min, "floor": math.floor, "ceil": math.ceil}


def expressions(node) -> list[str]:
    """Every ${...} in a document, without the wrapping."""
    if isinstance(node, dict):
        return [e for value in node.values() for e in expressions(value)]
    if isinstance(node, list):
        return [e for value in node for e in expressions(value)]
    return re.findall(r"\$\{(.*?)\}", node) if isinstance(node, str) else []


def visible_text(node: dict, context: dict) -> list[str]:
    context = dict(context)
    for bind in node.get("bind", []):
        context[bind["name"]] = evaluate(bind["value"], context)
    if evaluate(node.get("display", "normal"), context) == "none":
        return []
    text = evaluate(node["text"], context) if "text" in node else None
    below = [line for child in children(node, context) for line in visible_text(*child)]
    return ([text] if text else []) + below


def children(node: dict, context: dict) -> list[tuple[dict, dict]]:
    """Each child with what it can read. A `data` array repeats the one child."""
    if "data" in node:
        rows = evaluate(node["data"], context)
        return [(node["item"], {**context, "data": row}) for row in rows]
    single = [node["item"]] if "item" in node else []
    return [(child, context) for child in (*node.get("items", []), *single)]


def evaluate(value: str, context: dict):
    if not value.startswith("${"):
        return value
    return _Expression(value[2:-1], context).result()


class _Expression:
    def __init__(self, text: str, context: dict):
        self.tokens = [*TOKEN.findall(text), None]
        self.context = context

    def result(self):
        value = self.ternary()
        assert self.tokens == [None], f"Can't read {self.tokens}"
        return value

    def take(self, *options: str) -> str | None:
        return self.tokens.pop(0) if self.tokens[0] in options else None

    def expect(self, token: str) -> None:
        assert self.take(token), f"Expected {token} before {self.tokens}"

    def ternary(self):
        condition = self.either()
        if not self.take("?"):
            return condition
        yes = self.ternary()
        self.expect(":")
        no = self.ternary()
        return yes if _truthy(condition) else no

    def either(self):
        value = self.comparison()
        while self.take("||"):
            other = self.comparison()
            value = value if _truthy(value) else other
        return value

    def comparison(self):
        left = self.sum()
        operator = self.take("==", ">=", ">")
        if not operator:
            return left
        right = self.sum()
        if operator == "==":
            return left == right
        if left is None or right is None:
            return False
        return left >= right if operator == ">=" else left > right

    def sum(self):
        value = self.product()
        while operator := self.take("+", "-"):
            other = self.product()
            if isinstance(value, str) or isinstance(other, str):
                value = f"{value}{other}"
            elif value is None or other is None:
                # Both sides of a ternary are worked out, even the one not used.
                value = None
            else:
                value = value + other if operator == "+" else value - other
        return value

    def product(self):
        value = self.member()
        while operator := self.take("*", "/"):
            other = self.member()
            value = value * other if operator == "*" else value / other
        return value

    def member(self):
        value = self.primary()
        while operator := self.take(".", "[", "("):
            if operator == ".":
                value = _property(value, self.tokens.pop(0))
            elif operator == "[":
                index = self.ternary()
                self.expect("]")
                value = value[index] if value and index < len(value) else None
            else:
                arguments = [self.ternary()]
                while self.take(","):
                    arguments.append(self.ternary())
                self.expect(")")
                value = None if None in arguments else value(*arguments)
        return value

    def primary(self):
        if self.take("("):
            value = self.ternary()
            self.expect(")")
            return value
        if self.take("-"):
            return -self.primary()
        token = self.tokens.pop(0)
        if token[0] == "'":
            return token[1:-1]
        if token[0].isdigit():
            return float(token) if "." in token else int(token)
        if token == "null":
            return None
        return MATH if token == "Math" else self.context[token]


def _property(value, name: str):
    if isinstance(value, list) and name == "length":
        return len(value)
    return value.get(name) if value else None


def _truthy(value) -> bool:
    return value is not None and value not in (False, 0, "")
