"""
Query understanding for repository-grounded RAG.

Turns a free-form developer question into a structured profile (identifiers, file hints, distinctive
keywords, intent) so retrieval can combine semantic search with exact symbol lookup and keyword search.
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional

from app.rag.embeddings import tokenize_code_text

# Words that carry no repository-specific meaning. Kept deliberately broad: a question whose only
# remaining terms are generic should be treated as a broad/overview question, not a specific lookup.
STOPWORDS = {
    "the", "and", "for", "with", "how", "what", "where", "which", "when", "why", "who", "does", "did",
    "this", "that", "these", "those", "from", "into", "are", "can", "you", "your", "was", "were", "has",
    "have", "had", "its", "there", "their", "them", "then", "than", "also", "any", "all", "not", "but",
    "explain", "show", "tell", "about", "describe", "give", "list", "find", "see", "use", "used", "using",
    "project", "repository", "repo", "codebase", "code", "source", "file", "files", "work", "works",
    "working", "implement", "implemented", "implementation", "implements", "defined", "define", "defines",
    "definition", "located", "location", "configured", "configure", "configuration", "handled", "handle",
    "handles", "handling", "responsible", "provide", "provides", "support", "supports", "should", "would",
    "could", "inside", "within", "between", "across", "overall", "main", "primary", "following", "given",
    "like", "line", "lines", "exact", "exactly", "actual", "actually", "one", "two", "each", "per", "via",
    "make", "makes", "made", "get", "gets", "set", "sets", "need", "needs", "start", "first", "understand",
    "retrieve", "retrieves", "retrieving", "architected", "identifying", "identification", "defining", "according",
}

GENERIC_CODE_WORDS = {
    "function", "functions", "class", "classes", "method", "methods", "module", "modules",
    "package", "packages", "variable", "variables", "object", "objects", "type", "types",
    "call", "calls", "calling", "invoked", "invoke", "invoking", "invocation",
}

EXACT_LOCATION_RE = re.compile(
    r"\b(where|which file|what file|defined|definition|declared|located|implemented in|exact|line number|"
    r"which line|find the|locate|show me the (?:code|source)|source (?:code )?of)\b",
    re.IGNORECASE,
)
ARCHITECTURE_RE = re.compile(
    r"\b(architecture|overview|structure|high[- ]level|design|how is .* organi[sz]ed|main components|"
    r"modules? (?:interact|relate|connect|depend)|relationship|depends? on|dependenc)",
    re.IGNORECASE,
)
DOCUMENTATION_RE = re.compile(r"\b(readme|documentation|docs?|docstring|changelog|install|getting started|usage)\b", re.IGNORECASE)
ERROR_RE = re.compile(r"\b(error|exception|raise|raises|fail|failure|abort|invalid|usageerror|handling errors?)\b", re.IGNORECASE)
CONFIG_RE = re.compile(r"\b(config|configur|setting|option|environment variable|env var|default|pyproject|setup)\b", re.IGNORECASE)

BACKTICK_RE = re.compile(r"`([^`\n]{1,80})`")
CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_\.]*)\(\)")
SNAKE_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
CAMEL_RE = re.compile(r"\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b")
DOTTED_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b")
# "the echo function", "Command class", "function echo", "class Command"
KIND_BEFORE_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s+(?:function|method|class|decorator|command|exception)\b")
KIND_AFTER_RE = re.compile(r"\b(?:function|method|class|decorator|exception)\s+([A-Za-z_][A-Za-z0-9_]*)\b")
FILE_RE = re.compile(r"[\w./\\-]+\.(?:py|md|ts|tsx|js|jsx|go|java|c|cc|cpp|h|hpp|json|ya?ml|toml|rst|txt)\b", re.IGNORECASE)
MODULE_RE = re.compile(r"\b([a-z_][a-z0-9_]*)\s+module\b", re.IGNORECASE)
MODULE_AFTER_RE = re.compile(r"\bmodule\s+`?([a-z_][a-z0-9_]*)`?\b", re.IGNORECASE)
EXECUTION_FLOW_RE = re.compile(
    r"\b(execution flow|control flow|call flow|call graph|how does .* work|how is .* implemented|"
    r"how .* works|what does .* do|what happens when .*|step[- ]by[- ]step|"
    r"trace .*|methods? called|lifecycle|workflow|invoked|invocation)\b",
    re.IGNORECASE,
)


@dataclass
class QueryProfile:
    raw: str
    keywords: List[str] = field(default_factory=list)
    identifiers: List[str] = field(default_factory=list)
    file_hints: List[str] = field(default_factory=list)
    intent: str = "general"
    wants_definition: bool = False
    wants_execution_flow: bool = False
    mentions_tests: bool = False
    is_broad: bool = False
    kind_hint: Optional[str] = None  # "class" | "function" | None (what kind of symbol the user asked for)

    @property
    def search_terms(self) -> List[str]:
        """Terms used for lexical search: identifier sub-tokens plus distinctive keywords (deduplicated)."""
        seen = set()
        out: List[str] = []
        for term in self.keywords:
            if term not in seen:
                seen.add(term)
                out.append(term)
        return out


def stem(token: str) -> str:
    """Very light stemmer so 'parsing'/'parsed'/'parses' meet 'parse' without an NLP dependency."""
    t = token.lower()
    if len(t) > 5 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 6 and t.endswith("ing"):
        t = t[:-3]
        if len(t) > 3 and t[-1] == t[-2]:
            t = t[:-1]
        return t
    if len(t) > 5 and t.endswith("ed"):
        return t[:-2]
    if len(t) > 4 and t.endswith("es"):
        return t[:-2]
    if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def _clean_identifier(raw: str) -> str:
    ident = raw.strip().strip("`'\".,;:!?()[]{}")
    return ident


def _is_identifier_like(token: str) -> bool:
    if not token or len(token) < 2:
        return False
    if token.lower() in STOPWORDS or token.lower() in GENERIC_CODE_WORDS:
        return False
    return bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_\.]*", token))


def extract_identifiers(question: str) -> List[str]:
    found: List[str] = []

    def add(raw: str) -> None:
        ident = _clean_identifier(raw)
        if _is_identifier_like(ident) and ident not in found:
            found.append(ident)

    for m in BACKTICK_RE.finditer(question):
        text = m.group(1).strip()
        if FILE_RE.fullmatch(text):
            continue
        add(text.rstrip("()"))
    for m in CALL_RE.finditer(question):
        add(m.group(1))
    for m in KIND_AFTER_RE.finditer(question):
        add(m.group(1))
    for m in KIND_BEFORE_RE.finditer(question):
        word = m.group(1)
        # "the echo function" -> echo, but skip determiners and generic words
        if word.lower() not in STOPWORDS and word.lower() not in {"a", "an", "of", "in", "each"}:
            add(word)
    for pattern in (SNAKE_RE, CAMEL_RE, DOTTED_RE):
        for m in pattern.finditer(question):
            if FILE_RE.fullmatch(m.group(0)):
                continue
            add(m.group(0))

    # Capitalised words that are not sentence-initial are likely class names ("the Command class", "Context").
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", question)
    for idx, word in enumerate(words):
        if idx > 0 and word[0].isupper() and word.lower() not in STOPWORDS and word.lower() not in GENERIC_CODE_WORDS:
            add(word)
    return found


def extract_file_hints(question: str) -> List[str]:
    hints: List[str] = []
    for m in FILE_RE.finditer(question):
        hint = m.group(0).replace("\\", "/").strip("./")
        if hint and hint not in hints:
            hints.append(hint)
    for pattern in (MODULE_RE, MODULE_AFTER_RE):
        for m in pattern.finditer(question):
            stem_name = m.group(1).lower()
            if stem_name in STOPWORDS or stem_name in GENERIC_CODE_WORDS:
                continue
            hint = f"{stem_name}.py"
            if hint not in hints:
                hints.append(hint)
    return hints


def detect_intent(question: str) -> str:
    if EXACT_LOCATION_RE.search(question):
        return "exact_location"
    if ARCHITECTURE_RE.search(question):
        return "architecture"
    if DOCUMENTATION_RE.search(question):
        return "documentation"
    if ERROR_RE.search(question):
        return "error_handling"
    if CONFIG_RE.search(question):
        return "configuration"
    return "general"


def extract_keywords(question: str) -> List[str]:
    tokens = tokenize_code_text(question)
    seen = set()
    out: List[str] = []
    for tok in tokens:
        if len(tok) <= 2 or tok in STOPWORDS or tok in GENERIC_CODE_WORDS or stem(tok) in GENERIC_CODE_WORDS:
            continue
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def detect_kind_hint(question: str, identifiers: List[str]) -> Optional[str]:
    """What kind of symbol is the user asking about? Exceptions and CamelCase names imply classes."""
    q = question.lower()
    has_class = bool(re.search(r"\b(class|exception|error type)\b", q))
    has_func = bool(re.search(r"\b(function|method|decorator|callable)\b", q))
    if has_class and not has_func:
        return "class"
    if has_func and not has_class:
        return "function"
    return None


def analyze_query(question: str) -> QueryProfile:
    identifiers = extract_identifiers(question)
    file_hints = extract_file_hints(question)
    keywords = extract_keywords(question)
    intent = detect_intent(question)
    kind_hint = detect_kind_hint(question, identifiers)
    wants_execution_flow = bool(EXECUTION_FLOW_RE.search(question))
    # Identifier sub-tokens are already in `keywords` because tokenize_code_text splits camel/snake case.
    wants_definition = bool(identifiers) and (
        intent == "exact_location"
        or wants_execution_flow
        or bool(re.search(r"\b(class|function|method|decorator|exception)\b", question, re.IGNORECASE))
    )
    mentions_tests = bool(re.search(r"\b(test|tests|pytest|testing|fixture)\b", question, re.IGNORECASE))
    # Broad = nothing specific to look up (pure architecture/overview question or no distinctive terms at all)
    is_broad = not identifiers and (intent == "architecture" or not keywords)
    return QueryProfile(
        raw=question,
        keywords=keywords,
        identifiers=identifiers,
        file_hints=file_hints,
        intent=intent,
        wants_definition=wants_definition,
        wants_execution_flow=wants_execution_flow,
        mentions_tests=mentions_tests,
        is_broad=is_broad,
        kind_hint=kind_hint,
    )
