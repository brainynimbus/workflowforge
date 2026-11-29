"""Syntax and context checks for GitHub Actions expressions, without evaluation."""

import re
from typing import Any

# Tokenize quoted literals before delimiters, including doubled single quotes.
_TOKEN = re.compile(
    r"\s+|'(?:''|[^'])*+'|-?(?:0[xX][0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)"
    r"|[A-Za-z_][A-Za-z0-9_-]*|&&|\|\||==|!=|<=|>=|[.!<>()\[\],*]"
)
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_NUMBER = re.compile(r"-?(?:0[xX][0-9a-fA-F]+|[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)")
_WRAPPED = re.compile(r"\$\{\{((?:'(?:''|[^'])*+'|[^'}]|\}(?!\}))*+)\}\}")
_PRECEDENCE = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4}
_FUNCTIONS = {
    "contains": (2, 2),
    "startswith": (2, 2),
    "endswith": (2, 2),
    "format": (1, None),
    "join": (1, 2),
    "tojson": (1, 1),
    "fromjson": (1, 1),
    "case": (3, None),
}
STATUS_FUNCTIONS = frozenset({"always", "cancelled", "success", "failure"})
EARLY_CONTEXTS = frozenset({"github", "needs", "vars", "inputs"})
JOB_CONTEXTS = EARLY_CONTEXTS | {"strategy", "matrix"}
STEP_CONTEXTS = JOB_CONTEXTS | {"job", "runner", "env", "secrets", "steps"}


class _SyntaxError(ValueError):
    """An expression error without user-supplied literal contents."""


def _tokens(body: str) -> list[str]:
    result = []
    offset = 0
    while offset < len(body):
        match = _TOKEN.match(body, offset)
        if match is None:
            raise _SyntaxError("invalid expression token")
        token = match.group()
        if not token.isspace():
            result.append(token)
        offset = match.end()
    return result


class _Parser:
    def __init__(
        self, tokens: list[str], contexts: frozenset[str], functions: frozenset[str]
    ):
        self.tokens = tokens
        self.contexts = contexts
        self.functions = functions
        self.position = 0

    def peek(self) -> str:
        return self.tokens[self.position] if self.position < len(self.tokens) else ""

    def take(self) -> str:
        token = self.peek()
        if not token:
            raise _SyntaxError("unexpected end of expression")
        self.position += 1
        return token

    def expect(self, token: str) -> None:
        if self.take() != token:
            raise _SyntaxError("unexpected expression token")

    def parse(self, minimum: int = 1, depth: int = 0) -> None:
        if depth > 50:
            raise _SyntaxError("expression nesting exceeds offline validation limit")
        token = self.take()
        lowered = token.casefold()
        if token == "!":  # nosec B105 - expression operator
            self.parse(5, depth + 1)
        elif token == "(":  # nosec B105 - expression delimiter
            self.parse(depth=depth + 1)
            self.expect(")")
        elif _IDENTIFIER.fullmatch(token):
            if self.peek() == "(":
                self.call(lowered, depth)
            elif (
                lowered not in {"true", "false", "null"}
                and lowered not in self.contexts
            ):
                raise _SyntaxError("unsupported expression context")
        elif not (token.startswith("'") or _NUMBER.fullmatch(token)):
            raise _SyntaxError("expected expression operand")
        while self.peek() in (".", "["):
            if self.take() == ".":
                prop = self.take()
                if prop != "*" and not _IDENTIFIER.fullmatch(prop):
                    raise _SyntaxError("invalid property name")
            else:
                if self.peek() == "*":
                    self.take()
                else:
                    self.parse(depth=depth + 1)
                self.expect("]")
        while _PRECEDENCE.get(self.peek(), 0) >= minimum:
            precedence = _PRECEDENCE[self.take()]
            self.parse(precedence + 1, depth + 1)

    def call(self, name: str, depth: int) -> None:
        if name in _FUNCTIONS:
            lower, upper = _FUNCTIONS[name]
        elif name in self.functions:
            lower, upper = (1, 255) if name == "hashfiles" else (0, 0)
        else:
            raise _SyntaxError("unsupported expression function")
        self.expect("(")
        count = 0
        if self.peek() != ")":
            while True:
                self.parse(depth=depth + 1)
                count += 1
                if self.peek() != ",":
                    break
                self.take()
        self.expect(")")
        if (
            count < lower
            or (upper is not None and count > upper)
            or (name == "case" and count % 2 == 0)
        ):
            raise _SyntaxError("invalid expression function argument count")


def _validate_body(
    body: str, contexts: frozenset[str], functions: frozenset[str]
) -> str | None:
    if len(body) > 21000:
        return "expression exceeds offline validation length limit"
    try:
        parser = _Parser(_tokens(body), contexts, functions)
        parser.parse()
        if parser.peek():
            raise _SyntaxError("unexpected trailing expression token")
    except _SyntaxError as exc:
        return str(exc)
    return None


def validate_expression(
    value: Any,
    path: str,
    *,
    contexts: frozenset[str],
    functions: frozenset[str] = frozenset(),
    mode: str = "interpolation",
) -> list[str]:
    """Validate wrapped expressions or an implicit if condition.

    Runtime values and resulting types depend on GitHub and are not evaluated.
    Diagnostics never include the expression or its literal contents.
    """
    if mode == "condition" and type(value) is bool:
        return []
    if not isinstance(value, str):
        return [f"{path} must be a string expression"]
    value = value.strip() if mode != "interpolation" else value
    if mode in {"condition", "expression"}:
        match = _WRAPPED.fullmatch(value)
        if match is not None:
            bodies = [match.group(1)]
        elif mode == "condition" and "${{" not in value:
            bodies = [value]
        else:
            return [f"{path} must be a complete expression"]
    else:
        bodies = []
        offset = 0
        while (start := value.find("${{", offset)) != -1:
            match = _WRAPPED.match(value, start)
            if match is None:
                return [f"{path} contains an unterminated expression"]
            bodies.append(match.group(1))
            offset = match.end()
    errors = []
    for body in bodies:
        error = _validate_body(body, contexts, functions)
        if error:
            errors.append(f"{path}: {error}")
    return errors
