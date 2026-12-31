"""Evacuation Policy DSL for Aeolian Shield.

A small, line-oriented domain-specific language that lets a planner state
evacuation policy declaratively -- which routes to close, which shelters to
open, when to add ferry capacity or raise an alert, and which routing /
allocation strategies to use -- without touching simulation code.  It is
the "custom logic / programmability" component of the project: behaviour is
configured by a policy document, not hard-coded in the engine.

Pipeline (classic interpreter structure, standard library only):

1. **Lexer** -- hand-written scanner producing tokens with line/column.
2. **Parser** -- recursive-descent parser producing an AST of dataclasses
   (:class:`Comparison`, :class:`And`, :class:`Or`, :class:`Not`,
   :class:`Rule`, :class:`ActionTemplate`, :class:`PolicyDocument`).
   Syntax errors raise :class:`PolicyError` with accurate line/column.
3. **Semantic validation** -- :func:`validate_policy` returns a list of
   problems (unknown route/shelter ids, unknown hazard kinds or strategy
   names, out-of-range thresholds/weights, ...); an empty list is valid.
4. **Interpreter** -- :class:`PolicyRuntime` tree-walks the AST against a
   per-tick context dict.  Rules are *edge-triggered*: a rule fires when
   its condition transitions false -> true (including the first evaluation
   if it is already true) and can fire again after becoming false.
   No ``eval``/``exec``, no I/O, fully deterministic.

Example::

    POLICY ash_response
    WHEN hazard.ash_fall >= 0.70 THEN CLOSE route r-south-port
    WHEN tick >= 3 THEN OPEN shelter west-hall
    WHEN unassigned > 500 THEN ALERT warning "many unassigned"
    PRIORITISE vulnerable FIRST
    ALLOCATE BY capacity_balanced WHERE accessible = true
    ROUTE BY safest WITH hazard_weight 2.0 congestion_weight 0.5

Grammar (EBNF; keywords are case-insensitive, one statement per line,
``#`` starts a comment, identifiers may contain hyphens/underscores)::

    policy            ::= { blank_line | comment_line } header
                          { statement_line }
    header            ::= "POLICY" identifier
    statement_line    ::= ( rule | prioritise | allocate | route_directive )
                          [ ";" ] [ comment ]
    rule              ::= "WHEN" condition "THEN" action
                          { ( "," | ";" | "AND" ) action }
    condition         ::= or_expr
    or_expr           ::= and_expr { "OR" and_expr }
    and_expr          ::= not_expr { "AND" not_expr }
    not_expr          ::= "NOT" not_expr | primary
    primary           ::= "(" condition ")" | comparison
    comparison        ::= operand comparison_op operand
    comparison_op     ::= ">=" | "<=" | ">" | "<" | "=" | "!="
    operand           ::= metric | number
    metric            ::= "tick" | "unassigned" | "waiting" | "evacuated"
                        | "sheltered" | "ferried" | "vulnerable_coverage"
                        | "hazard.intensity" | "hazard." hazard_kind
                        | "congestion." route_id
                        | "shelter_load." shelter_id
    hazard_kind       ::= "ash_fall" | "lava_flow" | "gas_plume"
                        | "tsunami_alert" | "tsunami"   (* alias *)
    action            ::= ( "OPEN" | "CLOSE" ) ( "route" route_id
                        | "shelter" shelter_id )
                        | "ADD" "FERRY" [ "CAPACITY" ] integer
                        | "ALERT" alert_level [ string ]
    alert_level       ::= "info" | "watch" | "warning" | "emergency"
    prioritise        ::= ( "PRIORITISE" | "PRIORITIZE" )
                          "vulnerable" "FIRST"
    allocate          ::= "ALLOCATE" "BY" allocation_strategy
                          [ "WHERE" "accessible" "=" boolean ]
    allocation_strategy ::= "nearest" | "capacity_balanced"
                        | "vulnerable_first"
    route_directive   ::= "ROUTE" "BY" routing_strategy
                          [ "WITH" weight { [ "AND" ] weight } ]
    routing_strategy  ::= "fastest" | "safest" | "balanced"
    weight            ::= ( "hazard_weight" | "congestion_weight" )
                          [ "=" ] number
    boolean           ::= "true" | "false"
    identifier        ::= letter { letter | digit | "_" }
                          { "-" ( letter | digit | "_" )+ }
    number            ::= [ "-" ] ( digit+ [ "." digit* ] | "." digit+ )
    integer           ::= [ "-" ] digit+
    string            ::= '"' { character | '\\"' | "\\\\" } '"'
    comment           ::= "#" { character }

Operator precedence in conditions: ``NOT`` binds tightest, then ``AND``,
then ``OR``; parentheses override.  Each directive (``PRIORITISE``,
``ALLOCATE``, ``ROUTE``) may appear at most once.

Runtime context (see :meth:`PolicyRuntime.evaluate`): a dict with keys
``tick``, ``hazard_kind``, ``hazard_intensity``, optional ``hazard``
(kind -> intensity), ``unassigned``, ``waiting``, ``evacuated``,
``sheltered``, ``ferried``, ``vulnerable_coverage`` (0..1),
``congestion`` (route_id -> ratio) and ``shelter_loads``
(shelter_id -> people currently sheltered there, so
``shelter_load.<id>`` compares people counts).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .domain import HAZARD_TYPES, AlertLevel
from .errors import ValidationError
from .strategies import ALLOCATION_STRATEGIES, ROUTING_STRATEGIES

__all__ = [
    "GRAMMAR_EBNF", "DEMO_POLICY_SOURCE",
    "PolicyError", "Operand", "Comparison", "And", "Or", "Not",
    "ActionTemplate", "RuleAction", "Rule", "PolicyDocument",
    "PolicyAction", "PolicyFiring", "PolicyRuntime",
    "parse_policy", "validate_policy",
    "ROUTING_STRATEGY_NAMES", "ALLOCATION_STRATEGY_NAMES",
    "HAZARD_KINDS", "HAZARD_KIND_ALIASES", "ALERT_LEVELS",
    "SIMPLE_METRICS", "MAX_FERRY_CAPACITY", "MAX_WEIGHT",
]

#: EBNF grammar of the DSL (also quoted in the module docstring).
GRAMMAR_EBNF = """\
policy            ::= { blank_line | comment_line } header
                      { statement_line }
header            ::= "POLICY" identifier
statement_line    ::= ( rule | prioritise | allocate | route_directive )
                      [ ";" ] [ comment ]
rule              ::= "WHEN" condition "THEN" action
                      { ( "," | ";" | "AND" ) action }
condition         ::= or_expr
or_expr           ::= and_expr { "OR" and_expr }
and_expr          ::= not_expr { "AND" not_expr }
not_expr          ::= "NOT" not_expr | primary
primary           ::= "(" condition ")" | comparison
comparison        ::= operand comparison_op operand
comparison_op     ::= ">=" | "<=" | ">" | "<" | "=" | "!="
operand           ::= metric | number
metric            ::= "tick" | "unassigned" | "waiting" | "evacuated"
                    | "sheltered" | "ferried" | "vulnerable_coverage"
                    | "hazard.intensity" | "hazard." hazard_kind
                    | "congestion." route_id
                    | "shelter_load." shelter_id
hazard_kind       ::= "ash_fall" | "lava_flow" | "gas_plume"
                    | "tsunami_alert" | "tsunami"   (* alias *)
action            ::= ( "OPEN" | "CLOSE" ) ( "route" route_id
                    | "shelter" shelter_id )
                    | "ADD" "FERRY" [ "CAPACITY" ] integer
                    | "ALERT" alert_level [ string ]
alert_level       ::= "info" | "watch" | "warning" | "emergency"
prioritise        ::= ( "PRIORITISE" | "PRIORITIZE" )
                      "vulnerable" "FIRST"
allocate          ::= "ALLOCATE" "BY" allocation_strategy
                      [ "WHERE" "accessible" "=" boolean ]
allocation_strategy ::= "nearest" | "capacity_balanced"
                    | "vulnerable_first"
route_directive   ::= "ROUTE" "BY" routing_strategy
                      [ "WITH" weight { [ "AND" ] weight } ]
routing_strategy  ::= "fastest" | "safest" | "balanced"
weight            ::= ( "hazard_weight" | "congestion_weight" )
                      [ "=" ] number
boolean           ::= "true" | "false"
identifier        ::= letter { letter | digit | "_" }
                      { "-" ( letter | digit | "_" )+ }
number            ::= [ "-" ] ( digit+ [ "." digit* ] | "." digit+ )
integer           ::= [ "-" ] digit+
string            ::= '"' { character | '\\"' | "\\\\" } '"'
comment           ::= "#" { character }
"""

#: Names taken from the domain/strategy registries so they cannot drift.
ROUTING_STRATEGY_NAMES = tuple(ROUTING_STRATEGIES)        # fastest/safest/balanced
ALLOCATION_STRATEGY_NAMES = tuple(ALLOCATION_STRATEGIES)  # nearest/capacity_balanced/vulnerable_first
HAZARD_KINDS = tuple(HAZARD_TYPES)  # ash_fall, lava_flow, gas_plume, tsunami_alert
#: ``tsunami`` is accepted as a friendly alias of the domain kind.
HAZARD_KIND_ALIASES = {"tsunami": "tsunami_alert"}
ALERT_LEVELS = tuple(level.value for level in AlertLevel)

#: Metrics that need no ``.<qualifier>`` suffix.
SIMPLE_METRICS = ("tick", "unassigned", "waiting", "evacuated",
                  "sheltered", "ferried", "vulnerable_coverage")
#: Metrics whose value is a ratio in [0, 1] (thresholds must lie in [0, 1]).
_RATIO_METRICS = ("vulnerable_coverage",)

MAX_FERRY_CAPACITY = 10_000   # ADD FERRY above this is "absurd"
MAX_WEIGHT = 10.0             # routing weights must lie in [0, 10]

_ACTION_KEYWORDS = ("OPEN", "CLOSE", "ADD", "ALERT")


# --------------------------------------------------------------------------- #
# Errors
# --------------------------------------------------------------------------- #
class PolicyError(ValidationError):
    """Syntax (or runtime-context) error in a policy document.

    Carries ``message``, ``line`` and ``column`` (both 1-based);
    ``str(error)`` includes the position, e.g.
    ``"line 3, column 14: expected THEN ..."``.
    """

    def __init__(self, message: str, line: int = 1, column: int = 1):
        self.message = str(message)
        self.line = int(line)
        self.column = int(column)
        super().__init__(
            f"line {self.line}, column {self.column}: {self.message}")


# --------------------------------------------------------------------------- #
# AST nodes
# --------------------------------------------------------------------------- #
@dataclass
class Operand:
    """One side of a comparison: a metric reference or a numeric literal.

    ``kind`` is ``"metric"`` or ``"number"``.  For metrics, ``name`` is the
    full dotted name (``"tick"``, ``"hazard.ash_fall"``,
    ``"congestion.r-central-hill"``) and ``qualifier`` the part after the
    dot (hazard kind / route id / shelter id) or ``None``.  For numbers,
    ``value`` is the float value and ``raw`` the source text.
    """
    kind: str
    name: str | None = None
    value: float | None = None
    qualifier: str | None = None
    raw: str = ""
    line: int = 1
    column: int = 1

    @property
    def is_number(self) -> bool:
        return self.kind == "number"

    @property
    def is_metric(self) -> bool:
        return self.kind == "metric"

    def __str__(self) -> str:
        return self.raw if self.is_number else (self.name or "")


@dataclass
class Comparison:
    """``operand comparison_op operand``, e.g. ``hazard.ash_fall >= 0.70``."""
    left: Operand
    operator: str
    right: Operand
    line: int = 1
    column: int = 1

    def __str__(self) -> str:
        return f"{self.left} {self.operator} {self.right}"


@dataclass
class And:
    left: object
    right: object
    line: int = 1
    column: int = 1

    def __str__(self) -> str:
        return f"({self.left} AND {self.right})"


@dataclass
class Or:
    left: object
    right: object
    line: int = 1
    column: int = 1

    def __str__(self) -> str:
        return f"({self.left} OR {self.right})"


@dataclass
class Not:
    operand: object
    line: int = 1
    column: int = 1

    def __str__(self) -> str:
        return f"(NOT {self.operand})"


@dataclass
class ActionTemplate:
    """An action as written in a rule, before it fires.

    ``kind`` is one of ``close_route``, ``open_route``, ``open_shelter``,
    ``close_shelter``, ``add_ferry``, ``alert``.  ``target`` is the
    route/shelter id (or ``None``); ``value`` is the ferry amount (int)
    or alert level (str); ``message`` is the alert text.
    """
    kind: str
    target: str | None = None
    value: object = None
    message: str = ""
    line: int = 1
    column: int = 1

    def to_dict(self) -> dict:
        return {"kind": self.kind, "target": self.target,
                "value": self.value, "message": self.message}


#: Alias: the action as it appears inside a parsed rule.
RuleAction = ActionTemplate


@dataclass
class Rule:
    """One ``WHEN <condition> THEN <action>...`` statement."""
    index: int
    condition: object               # Comparison | And | Or | Not
    actions: list = field(default_factory=list)   # list[ActionTemplate]
    condition_text: str = ""        # condition as written in the source
    line: int = 1

    def to_dict(self) -> dict:
        return {"index": self.index, "line": self.line,
                "condition": self.condition_text or str(self.condition),
                "actions": [a.to_dict() for a in self.actions]}


@dataclass
class PolicyDocument:
    """A parsed policy: header name, rules and strategy directives."""
    name: str
    source: str = ""
    rules: list = field(default_factory=list)     # list[Rule]
    routing: str | None = None                    # routing strategy name
    allocation: str | None = None                 # allocation strategy name
    hazard_weight: float | None = None
    congestion_weight: float | None = None
    prioritise_vulnerable: bool = False
    accessible_only: bool = False

    @property
    def rule_count(self) -> int:
        return len(self.rules)

    def directives(self) -> dict:
        return {"routing": self.routing,
                "allocation": self.allocation,
                "hazard_weight": self.hazard_weight,
                "congestion_weight": self.congestion_weight,
                "prioritise_vulnerable": self.prioritise_vulnerable,
                "accessible_only": self.accessible_only}

    def summary(self) -> dict:
        """Compact dict summary (no source text, no rule bodies)."""
        return {"name": self.name, "rule_count": len(self.rules),
                **self.directives()}

    def to_dict(self) -> dict:
        return {"name": self.name, "source": self.source,
                "rule_count": len(self.rules),
                "rules": [r.to_dict() for r in self.rules],
                "directives": self.directives(),
                # flat copies for callers that prefer top-level fields
                **self.directives()}


@dataclass
class PolicyAction:
    """A concrete action emitted when a rule fires at a tick."""
    kind: str                       # close_route/open_route/open_shelter/
                                    # close_shelter/add_ferry/alert
    target: str | None = None       # route/shelter id, else None
    value: object = None            # ferry amount (int) / alert level (str)
    message: str = ""               # alert message, else ""
    rule_index: int = 0
    tick: int = 0

    def to_dict(self) -> dict:
        return {"kind": self.kind, "target": self.target,
                "value": self.value, "message": self.message,
                "rule_index": self.rule_index, "tick": self.tick}


@dataclass
class PolicyFiring:
    """One edge-triggered firing of a rule at a tick."""
    tick: int
    rule_index: int
    condition_text: str
    actions: list = field(default_factory=list)   # list[PolicyAction]

    def to_dict(self) -> dict:
        return {"tick": self.tick, "rule_index": self.rule_index,
                "condition_text": self.condition_text,
                "actions": [a.to_dict() for a in self.actions]}


# --------------------------------------------------------------------------- #
# Lexer
# --------------------------------------------------------------------------- #
@dataclass
class _Token:
    type: str        # IDENT NUMBER STRING OP LPAREN RPAREN COMMA SEMI DOT
                     # NEWLINE EOF
    value: object    # str for IDENT/OP/STRING, float for NUMBER
    raw: str
    line: int
    column: int

    @property
    def upper(self) -> str:
        return self.value.upper() if self.type == "IDENT" else ""

    def describe(self) -> str:
        if self.type == "EOF":
            return "end of policy"
        if self.type == "NEWLINE":
            return "end of line"
        return repr(self.raw)


_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:-[A-Za-z0-9_]+)*")
_NUMBER_RE = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)")
_BAD_OPERATORS = ("==", "=>", "=<", "<>", "!==")


def _tokenize(text: str) -> list:
    tokens = []
    i, line, col = 0, 1, 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r":
            i += 1
            col += 1
            continue
        if ch == "\n":
            tokens.append(_Token("NEWLINE", "\n", "\n", line, col))
            i += 1
            line += 1
            col = 1
            continue
        if ch == "#":                       # comment to end of line
            while i < n and text[i] != "\n":
                i += 1
                col += 1
            continue
        if ch == '"':                       # string literal
            start_col = col
            i += 1
            col += 1
            chars = []
            closed = False
            while i < n:
                c = text[i]
                if c == "\n":
                    break
                if c == "\\" and i + 1 < n and text[i + 1] in '"\\':
                    chars.append(text[i + 1])
                    i += 2
                    col += 2
                    continue
                if c == '"':
                    closed = True
                    i += 1
                    col += 1
                    break
                chars.append(c)
                i += 1
                col += 1
            if not closed:
                raise PolicyError("unterminated string literal",
                                  line, start_col)
            value = "".join(chars)
            tokens.append(_Token("STRING", value, f'"{value}"',
                                 line, start_col))
            continue
        if ch.isalpha() or ch == "_":       # identifier / keyword
            match = _IDENT_RE.match(text, i)
            raw = match.group(0)
            tokens.append(_Token("IDENT", raw, raw, line, col))
            i = match.end()
            col += len(raw)
            continue
        if ch.isdigit() or (ch == "." and i + 1 < n
                            and text[i + 1].isdigit()) or (
                ch == "-" and i + 1 < n and (text[i + 1].isdigit() or
                (text[i + 1] == "." and i + 2 < n
                 and text[i + 2].isdigit()))):
            match = _NUMBER_RE.match(text, i)
            raw = match.group(0)
            nxt = text[match.end()] if match.end() < n else ""
            if nxt and (nxt.isalnum() or nxt in "_."):
                raise PolicyError(f"bad number starting with {raw!r}",
                                  line, col)
            tokens.append(_Token("NUMBER", float(raw), raw, line, col))
            i = match.end()
            col += len(raw)
            continue
        two = text[i:i + 2]
        if two in (">=", "<=", "!="):
            tokens.append(_Token("OP", two, two, line, col))
            i += 2
            col += 2
            continue
        if two in _BAD_OPERATORS or ch == "!":
            bad = two if two in _BAD_OPERATORS else ch
            raise PolicyError(
                f"invalid operator {bad!r} "
                "(use >=, <=, >, <, = or !=)", line, col)
        if ch in "><=":
            tokens.append(_Token("OP", ch, ch, line, col))
            i += 1
            col += 1
            continue
        single = {"(": "LPAREN", ")": "RPAREN", ",": "COMMA",
                  ";": "SEMI", ".": "DOT"}
        if ch in single:
            tokens.append(_Token(single[ch], ch, ch, line, col))
            i += 1
            col += 1
            continue
        raise PolicyError(f"unexpected character {ch!r}", line, col)
    tokens.append(_Token("EOF", "", "", line, col))
    return tokens


# --------------------------------------------------------------------------- #
# Recursive-descent parser (one statement per line)
# --------------------------------------------------------------------------- #
class _Parser:
    def __init__(self, text: str):
        self.source = text
        self.lines = text.splitlines()
        self.tokens = _tokenize(text)
        self.pos = 0
        self.document = None
        self._seen_directives = set()

    # -- token helpers ----------------------------------------------------- #
    def peek(self, offset: int = 0) -> _Token:
        idx = min(self.pos + offset, len(self.tokens) - 1)
        return self.tokens[idx]

    def advance(self) -> _Token:
        token = self.tokens[self.pos]
        if token.type != "EOF":
            self.pos += 1
        return token

    def error(self, message: str, token: _Token | None = None):
        token = token or self.peek()
        raise PolicyError(message, token.line, token.column)

    def at_keyword(self, *words: str) -> bool:
        return self.peek().upper in words

    def expect_keyword(self, word: str, context: str = "") -> _Token:
        token = self.peek()
        if token.upper != word:
            suffix = f" {context}" if context else ""
            self.error(f"expected {word}{suffix}, found "
                       f"{token.describe()}", token)
        return self.advance()

    def expect_identifier(self, what: str) -> _Token:
        token = self.peek()
        if token.type != "IDENT":
            self.error(f"expected {what}, found {token.describe()}", token)
        return self.advance()

    def skip_blank_lines(self):
        while self.peek().type == "NEWLINE":
            self.advance()

    def expect_end_of_line(self):
        token = self.peek()
        if token.type == "SEMI":
            self.advance()
            token = self.peek()
        if token.type == "NEWLINE":
            self.advance()
            return
        if token.type == "EOF":
            return
        self.error(f"unexpected {token.describe()} "
                   "(one statement per line)", token)

    # -- top level ---------------------------------------------------------- #
    def parse(self) -> PolicyDocument:
        self.skip_blank_lines()
        first = self.peek()
        if first.type == "EOF":
            raise PolicyError(
                "missing POLICY header: policy is empty", 1, 1)
        if first.upper != "POLICY":
            self.error("missing POLICY header: first statement must be "
                       f"'POLICY <name>', found {first.describe()}", first)
        self.advance()
        name = self.expect_identifier("a policy name after POLICY")
        self.document = PolicyDocument(name=name.value, source=self.source)
        self.expect_end_of_line()

        while True:
            self.skip_blank_lines()
            token = self.peek()
            if token.type == "EOF":
                break
            self.parse_statement()
            self.expect_end_of_line()
        return self.document

    def parse_statement(self):
        token = self.peek()
        word = token.upper
        if word == "POLICY":
            self.error("duplicate POLICY header: a policy document has "
                       "exactly one POLICY statement", token)
        elif word == "WHEN":
            self.parse_rule()
        elif word in ("PRIORITISE", "PRIORITIZE"):
            self.parse_prioritise()
        elif word == "ALLOCATE":
            self.parse_allocate()
        elif word == "ROUTE":
            self.parse_route_directive()
        elif token.type == "IDENT":
            self.error(f"unknown keyword {token.value!r}: expected WHEN, "
                       "PRIORITISE, ALLOCATE or ROUTE", token)
        else:
            self.error(f"expected a statement keyword (WHEN, PRIORITISE, "
                       f"ALLOCATE or ROUTE), found {token.describe()}",
                       token)

    def _claim_directive(self, name: str, token: _Token):
        if name in self._seen_directives:
            self.error(f"duplicate {name} directive", token)
        self._seen_directives.add(name)

    # -- directives ---------------------------------------------------------- #
    def parse_prioritise(self):
        start = self.advance()                       # PRIORITISE
        self._claim_directive("PRIORITISE", start)
        token = self.expect_identifier("'vulnerable' after PRIORITISE")
        if token.value.lower() != "vulnerable":
            self.error(f"expected 'vulnerable' after PRIORITISE, found "
                       f"{token.value!r}", token)
        self.expect_keyword("FIRST", "after 'PRIORITISE vulnerable'")
        self.document.prioritise_vulnerable = True

    def parse_allocate(self):
        start = self.advance()                       # ALLOCATE
        self._claim_directive("ALLOCATE", start)
        self.expect_keyword("BY", "after ALLOCATE")
        strategy = self.expect_identifier(
            "an allocation strategy after 'ALLOCATE BY'")
        self.document.allocation = strategy.value.lower()
        if self.at_keyword("WHERE"):
            self.advance()
            field_token = self.expect_identifier(
                "'accessible' after WHERE")
            if field_token.value.lower() not in ("accessible",
                                                 "accessible_only"):
                self.error("unknown ALLOCATE condition "
                           f"{field_token.value!r}: only "
                           "'accessible = true/false' is supported",
                           field_token)
            op = self.peek()
            if op.type != "OP" or op.value != "=":
                self.error("expected '=' after 'accessible', found "
                           f"{op.describe()}", op)
            self.advance()
            value = self.expect_identifier("'true' or 'false'")
            if value.value.lower() not in ("true", "false"):
                self.error("expected 'true' or 'false' after "
                           f"'accessible =', found {value.value!r}", value)
            self.document.accessible_only = value.value.lower() == "true"

    def parse_route_directive(self):
        start = self.advance()                       # ROUTE
        self._claim_directive("ROUTE", start)
        self.expect_keyword("BY", "after ROUTE")
        strategy = self.expect_identifier(
            "a routing strategy after 'ROUTE BY'")
        self.document.routing = strategy.value.lower()
        if not self.at_keyword("WITH"):
            return
        self.advance()                               # WITH
        seen_weights = set()
        while True:
            weight = self.expect_identifier(
                "'hazard_weight' or 'congestion_weight' after WITH")
            name = weight.value.lower()
            if name not in ("hazard_weight", "congestion_weight"):
                self.error(f"unknown routing weight {weight.value!r}: "
                           "expected 'hazard_weight' or "
                           "'congestion_weight'", weight)
            if name in seen_weights:
                self.error(f"duplicate {name} in ROUTE directive", weight)
            seen_weights.add(name)
            if self.peek().type == "OP" and self.peek().value == "=":
                self.advance()
            number = self.peek()
            if number.type != "NUMBER":
                self.error(f"expected a number after {name}, found "
                           f"{number.describe()}", number)
            self.advance()
            setattr(self.document, name, float(number.value))
            if self.at_keyword("AND"):
                self.advance()
                continue
            if self.peek().type == "IDENT" and \
                    self.peek().value.lower() in ("hazard_weight",
                                                  "congestion_weight"):
                continue
            break

    # -- rules --------------------------------------------------------------- #
    def parse_rule(self):
        when = self.advance()                        # WHEN
        condition = self.parse_condition()
        then = self.peek()
        if then.upper != "THEN":
            self.error("expected THEN after the WHEN condition, found "
                       f"{then.describe()}", then)
        self.advance()                               # THEN
        condition_text = self._source_slice(when, then) or str(condition)
        actions = [self.parse_action()]
        while True:                                  # extra actions
            token = self.peek()
            if token.type == "COMMA":
                self.advance()
                actions.append(self.parse_action())
            elif token.type == "SEMI" and \
                    self.peek(1).upper in _ACTION_KEYWORDS:
                self.advance()
                actions.append(self.parse_action())
            elif token.upper == "AND" and \
                    self.peek(1).upper in _ACTION_KEYWORDS:
                self.advance()
                actions.append(self.parse_action())
            else:
                break
        rule = Rule(index=len(self.document.rules), condition=condition,
                    actions=actions, condition_text=condition_text,
                    line=when.line)
        self.document.rules.append(rule)

    def _source_slice(self, when: _Token, then: _Token) -> str:
        if when.line != then.line or when.line > len(self.lines):
            return ""
        text = self.lines[when.line - 1]
        start = when.column - 1 + len("WHEN")
        return text[start:then.column - 1].strip()

    def parse_action(self) -> ActionTemplate:
        token = self.peek()
        word = token.upper
        if word in ("OPEN", "CLOSE"):
            self.advance()
            target_type = self.expect_identifier(
                "'route' or 'shelter' after " + word)
            kind_word = target_type.value.lower()
            if kind_word not in ("route", "shelter"):
                self.error(f"expected 'route' or 'shelter' after {word}, "
                           f"found {target_type.value!r}", target_type)
            target = self.expect_identifier(
                f"a {kind_word} id after '{word} {kind_word}'")
            return ActionTemplate(
                kind=f"{word.lower()}_{kind_word}", target=target.value,
                line=token.line, column=token.column)
        if word == "ADD":
            self.advance()
            self.expect_keyword("FERRY", "after ADD")
            if self.at_keyword("CAPACITY"):
                self.advance()
            number = self.peek()
            if number.type != "NUMBER":
                self.error("expected an integer ferry capacity after "
                           f"'ADD FERRY', found {number.describe()}",
                           number)
            if "." in number.raw:
                self.error("ferry capacity must be an integer, found "
                           f"{number.raw!r}", number)
            self.advance()
            return ActionTemplate(kind="add_ferry",
                                  value=int(number.value),
                                  line=token.line, column=token.column)
        if word == "ALERT":
            self.advance()
            level = self.expect_identifier(
                "an alert level (info/watch/warning/emergency) "
                "after ALERT")
            message = ""
            nxt = self.peek()
            if nxt.type == "STRING":
                message = self.advance().value
            elif nxt.type == "IDENT" and nxt.upper not in (
                    "AND", "WHEN", "ROUTE", "ALLOCATE",
                    "PRIORITISE", "PRIORITIZE", "POLICY"):
                self.error("alert message must be a quoted string, "
                           f"found {nxt.describe()}", nxt)
            return ActionTemplate(kind="alert",
                                  value=level.value.lower(),
                                  message=message,
                                  line=token.line, column=token.column)
        self.error("expected an action (OPEN/CLOSE route|shelter, "
                   f"ADD FERRY <int> or ALERT <level>), found "
                   f"{token.describe()}", token)

    # -- conditions: OR < AND < NOT < primary -------------------------------- #
    def parse_condition(self):
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while self.at_keyword("OR"):
            op = self.advance()
            right = self.parse_and()
            left = Or(left, right, line=op.line, column=op.column)
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.at_keyword("AND"):
            op = self.advance()
            right = self.parse_not()
            left = And(left, right, line=op.line, column=op.column)
        return left

    def parse_not(self):
        if self.at_keyword("NOT"):
            op = self.advance()
            return Not(self.parse_not(), line=op.line, column=op.column)
        return self.parse_primary()

    def parse_primary(self):
        token = self.peek()
        if token.type == "LPAREN":
            self.advance()
            inner = self.parse_condition()
            closing = self.peek()
            if closing.type != "RPAREN":
                self.error("expected ')' to close the parenthesised "
                           f"condition, found {closing.describe()}",
                           closing)
            self.advance()
            return inner
        return self.parse_comparison()

    def parse_comparison(self) -> Comparison:
        left = self.parse_operand()
        op = self.peek()
        if op.type != "OP":
            self.error("expected a comparison operator "
                       "(>=, <=, >, <, = or !=) after "
                       f"{left}, found {op.describe()}", op)
        self.advance()
        right = self.parse_operand()
        return Comparison(left, op.value, right,
                          line=left.line, column=left.column)

    def parse_operand(self) -> Operand:
        token = self.peek()
        if token.type == "NUMBER":
            self.advance()
            return Operand(kind="number", value=float(token.value),
                           raw=token.raw, line=token.line,
                           column=token.column)
        if token.type != "IDENT":
            self.error("expected an operand (a metric such as 'tick' or "
                       f"'hazard.ash_fall', or a number), found "
                       f"{token.describe()}", token)
        word = token.value.lower()
        if word in ("and", "or", "not", "then"):
            self.error("expected a condition, found "
                       f"{token.value!r}", token)
        self.advance()
        if word in SIMPLE_METRICS:
            return Operand(kind="metric", name=word, raw=word,
                           line=token.line, column=token.column)
        if word in ("hazard", "congestion", "shelter_load"):
            dot = self.peek()
            if dot.type != "DOT":
                hint = {"hazard": "hazard.intensity or hazard.<kind>",
                        "congestion": "congestion.<route-id>",
                        "shelter_load": "shelter_load.<shelter-id>"}[word]
                self.error(f"expected '.' after {word!r} "
                           f"(write {hint}), found {dot.describe()}", dot)
            self.advance()
            qualifier = self.expect_identifier(
                f"a qualifier after '{word}.'")
            qual = qualifier.value.lower() if word == "hazard" \
                else qualifier.value
            return Operand(kind="metric", name=f"{word}.{qual}",
                           qualifier=qual, raw=f"{word}.{qual}",
                           line=token.line, column=token.column)
        self.error(f"unknown operand {token.value!r}: expected one of "
                   + ", ".join(SIMPLE_METRICS)
                   + ", hazard.intensity, hazard.<kind>, "
                     "congestion.<route-id> or shelter_load.<shelter-id>",
                   token)


def parse_policy(text: str) -> PolicyDocument:
    """Parse policy source text into a :class:`PolicyDocument`.

    Raises :class:`PolicyError` (with ``line``/``column``) on any syntax
    error: missing/duplicate ``POLICY`` header, unknown keyword, bad
    operator or number, missing ``THEN``, unterminated string, ...
    Semantic problems (unknown ids/strategies, out-of-range values) are
    reported by :func:`validate_policy` instead.
    """
    if not isinstance(text, str):
        raise PolicyError(
            f"policy source must be text, got {type(text).__name__}", 1, 1)
    return _Parser(text).parse()


# --------------------------------------------------------------------------- #
# Semantic validation
# --------------------------------------------------------------------------- #
def _entity_ids(island, attr: str):
    """Ids of ``island.routes``/``island.shelters`` (object or dict form)."""
    if island is None:
        return None
    container = island.get(attr) if isinstance(island, dict) \
        else getattr(island, attr, None)
    if container is None:
        return set()
    if isinstance(container, dict):
        return set(container.keys())
    ids = set()
    for item in container:
        ids.add(item.get("id") if isinstance(item, dict)
                else getattr(item, "id", str(item)))
    return ids


def _canonical_hazard_kind(kind: str) -> str:
    return HAZARD_KIND_ALIASES.get(kind, kind)


def _walk_comparisons(node):
    if isinstance(node, Comparison):
        yield node
    elif isinstance(node, (And, Or)):
        yield from _walk_comparisons(node.left)
        yield from _walk_comparisons(node.right)
    elif isinstance(node, Not):
        yield from _walk_comparisons(node.operand)


def validate_policy(document: PolicyDocument, island=None) -> list:
    """Return a list of semantic problems with ``document`` ([] = valid).

    Checks strategy names, alert levels, hazard kinds, routing-weight and
    ferry-capacity ranges, and [0, 1] thresholds for ``hazard.*`` /
    ``vulnerable_coverage`` comparisons.  When ``island`` is given (an
    ``Island`` or its ``to_dict()`` form), also checks that every route /
    shelter id referenced by an action, ``congestion.<id>`` or
    ``shelter_load.<id>`` exists on the island.  Never raises for a
    well-formed :class:`PolicyDocument`; problems are returned as
    human-readable strings, prefixed with the source line when known.
    """
    problems = []

    if document.routing is not None and \
            document.routing not in ROUTING_STRATEGY_NAMES:
        problems.append(
            f"unknown routing strategy {document.routing!r} "
            f"(expected one of: {', '.join(ROUTING_STRATEGY_NAMES)})")
    if document.allocation is not None and \
            document.allocation not in ALLOCATION_STRATEGY_NAMES:
        problems.append(
            f"unknown allocation strategy {document.allocation!r} "
            f"(expected one of: {', '.join(ALLOCATION_STRATEGY_NAMES)})")
    for name in ("hazard_weight", "congestion_weight"):
        value = getattr(document, name)
        if value is not None and not (0.0 <= value <= MAX_WEIGHT):
            problems.append(
                f"{name} {value} is out of range "
                f"(must be between 0 and {MAX_WEIGHT:g})")

    route_ids = _entity_ids(island, "routes")
    shelter_ids = _entity_ids(island, "shelters")

    for rule in document.rules:
        for comparison in _walk_comparisons(rule.condition):
            for operand, other in ((comparison.left, comparison.right),
                                   (comparison.right, comparison.left)):
                if not operand.is_metric:
                    continue
                name = operand.name or ""
                if name.startswith("hazard.") and \
                        operand.qualifier != "intensity" and \
                        _canonical_hazard_kind(operand.qualifier or "") \
                        not in HAZARD_KINDS:
                    problems.append(
                        f"line {operand.line}: unknown hazard kind "
                        f"{operand.qualifier!r} (expected one of: "
                        f"{', '.join(HAZARD_KINDS)})")
                if name.startswith("congestion.") and \
                        route_ids is not None and \
                        operand.qualifier not in route_ids:
                    problems.append(
                        f"line {operand.line}: unknown route id "
                        f"{operand.qualifier!r} in congestion metric")
                if name.startswith("shelter_load.") and \
                        shelter_ids is not None and \
                        operand.qualifier not in shelter_ids:
                    problems.append(
                        f"line {operand.line}: unknown shelter id "
                        f"{operand.qualifier!r} in shelter_load metric")
                is_ratio = name.startswith("hazard.") or \
                    name in _RATIO_METRICS
                if is_ratio and other.is_number and \
                        not (0.0 <= other.value <= 1.0):
                    problems.append(
                        f"line {operand.line}: threshold {other.raw} for "
                        f"{name} is out of range (must be between 0 and 1)")

        for action in rule.actions:
            where = f"line {action.line}: "
            if action.kind in ("close_route", "open_route") and \
                    route_ids is not None and \
                    action.target not in route_ids:
                problems.append(
                    f"{where}unknown route id {action.target!r}")
            elif action.kind in ("open_shelter", "close_shelter") and \
                    shelter_ids is not None and \
                    action.target not in shelter_ids:
                problems.append(
                    f"{where}unknown shelter id {action.target!r}")
            elif action.kind == "add_ferry":
                if not isinstance(action.value, int) or \
                        action.value <= 0:
                    problems.append(
                        f"{where}ferry capacity {action.value!r} must "
                        "be a positive integer")
                elif action.value > MAX_FERRY_CAPACITY:
                    problems.append(
                        f"{where}ferry capacity {action.value} is "
                        f"implausibly large (maximum {MAX_FERRY_CAPACITY})")
            elif action.kind == "alert" and \
                    action.value not in ALERT_LEVELS:
                problems.append(
                    f"{where}unknown alert level {action.value!r} "
                    f"(expected one of: {', '.join(ALERT_LEVELS)})")
    return problems


# --------------------------------------------------------------------------- #
# Interpreter (edge-triggered, tree-walking)
# --------------------------------------------------------------------------- #
class PolicyRuntime:
    """Evaluates a parsed policy against per-tick context dicts.

    Edge-triggered semantics: each rule remembers its previous truth
    value; it fires on a false -> true transition, and on the very first
    evaluation if its condition is already true.  It will not fire again
    until the condition has been false in between.  Call :meth:`reset`
    to forget the remembered state (e.g. before a fresh simulation run).
    """

    def __init__(self, document: PolicyDocument):
        self.document = document
        self._previous = {}    # rule_index -> bool (absent = never seen)

    def reset(self):
        self._previous.clear()

    @property
    def previous_states(self) -> dict:
        return dict(self._previous)

    def evaluate(self, context: dict | None = None) -> list:
        """Return the list of :class:`PolicyFiring` for this tick.

        ``context`` keys (all optional, missing numbers default to 0):
        ``tick``, ``hazard_kind``, ``hazard_intensity``, ``hazard``
        (dict kind -> intensity), ``unassigned``, ``waiting``,
        ``evacuated``, ``sheltered``, ``ferried``,
        ``vulnerable_coverage``, ``congestion`` (route_id -> ratio;
        ``route_congestion`` also accepted) and ``shelter_loads``
        (shelter_id -> people; ``shelter_load`` also accepted).
        ``hazard.<kind>`` resolves from the ``hazard`` dict when present,
        else from ``hazard_kind``/``hazard_intensity`` when the kind
        matches, else 0.  ``hazard.intensity`` is ``hazard_intensity``
        when given, else the intensity of ``hazard_kind`` (or the maximum
        in the ``hazard`` dict).
        """
        ctx = _Context(context or {})
        firings = []
        for rule in self.document.rules:
            current = _evaluate_condition(rule.condition, ctx, rule)
            previous = self._previous.get(rule.index)
            self._previous[rule.index] = current
            if current and previous is not True:
                actions = [PolicyAction(kind=a.kind, target=a.target,
                                        value=a.value, message=a.message,
                                        rule_index=rule.index,
                                        tick=ctx.tick)
                           for a in rule.actions]
                firings.append(PolicyFiring(
                    tick=ctx.tick, rule_index=rule.index,
                    condition_text=rule.condition_text
                    or str(rule.condition),
                    actions=actions))
        return firings


class _Context:
    """Normalised view over the caller's per-tick context dict."""

    def __init__(self, raw: dict):
        if not isinstance(raw, dict):
            raise PolicyError(
                f"policy context must be a dict, got "
                f"{type(raw).__name__}", 1, 1)
        self.raw = raw
        self.tick = int(self.number("tick", 0))
        self.hazard_kind = _canonical_hazard_kind(
            str(raw.get("hazard_kind") or "").lower()) or None
        hazard = raw.get("hazard") or {}
        self.hazard = {_canonical_hazard_kind(str(k).lower()): float(v)
                       for k, v in hazard.items()} \
            if isinstance(hazard, dict) else {}
        self.congestion = raw.get("congestion") \
            or raw.get("route_congestion") or {}
        self.shelter_loads = raw.get("shelter_loads") \
            or raw.get("shelter_load") or {}

    def number(self, key: str, default: float = 0.0) -> float:
        value = self.raw.get(key, default)
        if value is None:
            return float(default)
        try:
            return float(value)
        except (TypeError, ValueError):
            raise PolicyError(
                f"context value {key!r} is not numeric: {value!r}",
                1, 1) from None

    def hazard_intensity(self) -> float:
        if self.raw.get("hazard_intensity") is not None:
            return self.number("hazard_intensity")
        if self.hazard_kind and self.hazard_kind in self.hazard:
            return self.hazard[self.hazard_kind]
        return max(self.hazard.values(), default=0.0)

    def hazard_kind_intensity(self, kind: str) -> float:
        kind = _canonical_hazard_kind(kind)
        if kind in self.hazard:
            return self.hazard[kind]
        if kind == self.hazard_kind:
            return self.hazard_intensity()
        return 0.0

    def metric_value(self, operand: Operand) -> float:
        name = operand.name or ""
        if operand.is_number:
            return float(operand.value)
        if name == "tick":
            return float(self.tick)
        if name in SIMPLE_METRICS:
            return self.number(name)
        if name == "hazard.intensity":
            return self.hazard_intensity()
        if name.startswith("hazard."):
            return self.hazard_kind_intensity(operand.qualifier or "")
        if name.startswith("congestion."):
            return float(self.congestion.get(operand.qualifier, 0.0))
        if name.startswith("shelter_load."):
            return float(self.shelter_loads.get(operand.qualifier, 0.0))
        raise PolicyError(f"unknown metric {name!r}",
                          operand.line, operand.column)


_OPERATORS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "=": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


def _evaluate_condition(node, ctx: _Context, rule: Rule) -> bool:
    if isinstance(node, Comparison):
        try:
            left = ctx.metric_value(node.left)
            right = ctx.metric_value(node.right)
        except (TypeError, ValueError) as exc:
            raise PolicyError(
                f"non-numeric value in context while evaluating "
                f"rule {rule.index}: {exc}", rule.line, 1) from None
        return _OPERATORS[node.operator](left, right)
    if isinstance(node, And):
        return _evaluate_condition(node.left, ctx, rule) and \
            _evaluate_condition(node.right, ctx, rule)
    if isinstance(node, Or):
        return _evaluate_condition(node.left, ctx, rule) or \
            _evaluate_condition(node.right, ctx, rule)
    if isinstance(node, Not):
        return not _evaluate_condition(node.operand, ctx, rule)
    raise PolicyError(f"unknown condition node {node!r}", rule.line, 1)


# --------------------------------------------------------------------------- #
# Demo policy (valid against the seed island in seed.py)
# --------------------------------------------------------------------------- #
DEMO_POLICY_SOURCE = """\
# Aeolian Shield demo policy -- synthetic training simulator only.
POLICY ash_response
WHEN hazard.ash_fall >= 0.70 THEN CLOSE route r-south-port
WHEN tick >= 3 THEN OPEN shelter west-hall
WHEN unassigned > 500 THEN ALERT warning "many unassigned"
WHEN congestion.r-central-hill >= 0.90 THEN ADD FERRY 100
WHEN shelter_load.hill-shelter >= 1600 THEN ALERT watch "hill shelter nearly full"
PRIORITISE vulnerable FIRST
ALLOCATE BY capacity_balanced WHERE accessible = true
ROUTE BY safest WITH hazard_weight 2.0 congestion_weight 0.5
"""
