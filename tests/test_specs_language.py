"""Check English specifications against their frozen numeric and code snapshots."""

import json
import re
import tokenize
import unittest
from collections import Counter
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "specs"
FIXTURE = ROOT / "tests/fixtures/specs_baseline.json"
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*(?:[eE][+\-−]?\d+)?|[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
# A unary sign starts a literal at a prose boundary. A hyphen after a word or
# digit can instead be a separator in a compound, date, or numeric range.
SIGNED_NUMBER_RE = re.compile(
    r"(?<![\w.+\-−])([+\-−](?:\d+(?:[.,]\d+)*|[.,]\d+)(?:[eE][+\-−]?\d+)?)"
)
FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*(\w*)[^\n]*\n.*?^[ \t]*\1[ \t]*(?:\n|$)", re.M | re.S)
URL_RE = re.compile(r"https?://[^\s`<>)}\]]+|(?<=\]\()[^\s`)]+")
TAG_RE = re.compile(r'<a id="[^"]+"></a>')
WORD_RE = re.compile(r"[^\W\d]\w*")
SPANISH_WORDS = set(
    "de la el que los las del por con para una un se en es son lo su sus como "
    "más pero sin entre cada desde hasta sobre este esta estos estas ese esa si "
    "le ya días día infinito entonces donde todo todos".split()
)
# Exact names, units, and notation that also contain a Spanish function word.
LANGUAGE_ALLOWLIST = re.compile(r"\b(?:de Hoog|de Ghetto|De Ghetto|El-Banbi|El-Maraghi)\b|\bsin(?=\s*[(\/])")
TOKEN_ALLOWLIST = {"TODO", "SI", "SU", "si_units_required"}

LATEX_RE = re.compile(r"\$\$?[^$\n]+\$\$?")
# An atom starts at a word, number, or bracketed expression. Compact arithmetic
# permits adjoining operands so the whole relation can be tokenized. Spaced
# comparison operators also occur in prose (for example, "b >= 0").
NUMERIC_ATOM = r"\d+(?:[.,]\d+)*(?:[eE][+\-−]?\d+)?(?!\w)"
ATOM = rf"(?:{NUMERIC_ATOM}|[\w∞πΦΣ±][\w.∞πΦΣ]*|[\[(][\w.∞πΦΣ±−+*/^()[\],]+[\])])"
RELATION = r"(?:<=|>=|==|!=|[=≤≥<>≠≈≃])"
OP = rf"(?:{RELATION}|\*\*|->|[±−+*/^×÷→])"
OPERAND = rf"{ATOM}(?:\([^\s]*?\))?"
COMPACT_FORMULA_RE = re.compile(
    rf"{OPERAND}(?:{OP}[+\-−]?{OPERAND})+"
)
SPACED_RELATION_RE = re.compile(
    rf"{OPERAND}(?:[ \t]*{RELATION}[ \t]*[+\-−]?{OPERAND})+"
)
FORMULA_TOKEN_RE = re.compile(r"\*\*|<=|>=|==|!=|->|[^\W\d]\w*|\d+(?:[.,]\d+)*(?:[eE][+\-−]?\d+)?|[^\s]")
INLINE_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)
# The equals and minus symbols are meaningful; this list normalizes typography
# for equivalent comparisons and Unicode minus only.
EQUIVALENT = {"<=": "≤", ">=": "≥", "!=": "≠", "−": "-"}


def _public_api_names():
    names = set()
    for path in (ROOT / "src/wellkit").rglob("*.py"):
        if path.relative_to(ROOT / "src/wellkit").parts[0].startswith("_"):
            if path.name != "__init__.py":
                continue
        names.update(
            token.string
            for token in tokenize.generate_tokens(StringIO(path.read_text()).readline)
            if token.type == tokenize.NAME and "_" in token.string
        )
    return names


def _prose(text):
    return URL_RE.sub(" ", TAG_RE.sub(" ", FENCE_RE.sub("\n", text)))


def _spanish_words(text, public_api_names):
    prose = LANGUAGE_ALLOWLIST.sub(" ", _prose(text))
    for match in WORD_RE.finditer(prose):
        token = match.group()
        if token in TOKEN_ALLOWLIST or ("_" in token and token in public_api_names):
            continue
        for word in token.casefold().split("_"):
            if word in SPANISH_WORDS:
                context = prose[max(0, match.start() - 30):match.end() + 30]
                yield f"{word!r} in {context!r}"


def _formula_tokens(expression):
    return " ".join(EQUIVALENT.get(token, token) for token in FORMULA_TOKEN_RE.findall(expression))


def _math_atom(token):
    token = token.rstrip(".")
    return bool(re.fullmatch(r"[A-Za-zα-ωΑ-Ω]|(?:0|[1-9]\d*)(?:[.,]\d+)?(?:[eE][+\-−]?\d+)?", token)
                or "_" in token or re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]", token))


def _is_inline_formula(span):
    stripped = span.strip()
    if stripped.startswith(("- [ ]", "invalid_<")) or ".<" in stripped:
        return False
    if re.fullmatch(r"[\w.\-/]+(?:\.md|\.py|\.json)", stripped):
        return False
    if re.search(r"[=≤≥<>≠≈≃−±^*×÷]", stripped):
        return True
    if stripped.startswith("integral "):
        return True
    tokens = FORMULA_TOKEN_RE.findall(stripped)
    return (
        any(op in tokens for op in ("/", "+", "-"))
        and (all(_math_atom(token) or token in "/+-()." for token in tokens)
             or ("/" in tokens and any("_" in token for token in tokens)))
    )


def _is_prose_formula(expression, compact):
    if re.search(RELATION, expression):
        if compact:
            return True
        parts = re.split(RELATION, expression)
        return all(_math_atom(part.strip()) or "(" in part for part in parts)
    if re.search(r"[−^*±×÷]", expression):
        return True
    tokens = FORMULA_TOKEN_RE.findall(expression)
    return (
        not all(re.fullmatch(r"\d+(?:[.,]\d+)*|[/+→]", token) for token in tokens)
        and ("/" not in tokens or not any(re.fullmatch(r"\d+(?:[.,]\d+)?", token) for token in tokens))
        and all(_math_atom(token) or token in "/+-().→" for token in tokens)
    )


def _formulas(text):
    prose = _prose(text)
    formulas = [_formula_tokens(match.group()) for match in LATEX_RE.finditer(prose)]
    prose = LATEX_RE.sub(" ", prose)
    for match in INLINE_RE.finditer(prose):
        if _is_inline_formula(match[2]):
            formulas.append(_formula_tokens(match[2]))
    prose = INLINE_RE.sub(" ", prose)
    formulas.extend(
        _formula_tokens(match.group().rstrip("."))
        for match in COMPACT_FORMULA_RE.finditer(prose)
        if _is_prose_formula(match.group(), compact=True)
    )
    formulas.extend(
        _formula_tokens(match.group().rstrip("."))
        for match in SPACED_RELATION_RE.finditer(prose)
        if re.search(r"[ \t]", match.group()) and _is_prose_formula(match.group(), compact=False)
    )
    return sorted(formulas)


def _fence_code(match):
    fence = match.group()
    if match[2] != "python":
        return fence
    lines = fence.splitlines(keepends=True)
    body = "".join(lines[1:-1])
    # Remove comment text only. The marker, whitespace, lines, indentation and
    # all other Python tokens remain compared byte-for-byte.
    for token in tokenize.generate_tokens(StringIO(body).readline):
        if token.type == tokenize.COMMENT:
            line, column = token.start
            source = lines[line]
            lines[line] = source[:column + 1] + source[len(source.rstrip("\r\n")):]
    return "".join(lines)


def _snapshot(text):
    return {
        "numbers": sorted(NUMBER_RE.findall(URL_RE.sub(" ", text))),
        "signed_numbers": sorted(
            literal.replace("−", "-") for literal in SIGNED_NUMBER_RE.findall(_prose(text))
        ),
        "formulas": _formulas(text),
        "fences": [_fence_code(match) for match in FENCE_RE.finditer(text)],
    }


class SpecificationLanguageTests(unittest.TestCase):
    def test_all_specification_files_are_scanned(self):
        names = sorted(path.name for path in SPECS.glob("*.md"))
        self.assertEqual(len(names), 127)
        self.assertIn("template.md", names)
        self.assertNotIn("template.es.md", names)

    def test_specs_have_no_spanish_function_words_in_prose(self):
        api_names = _public_api_names()
        failures = [
            f"{path.name}: {failure}"
            for path in sorted(SPECS.glob("*.md"))
            for failure in _spanish_words(path.read_text(), api_names)
        ]
        self.assertEqual(failures, [], "Spanish function words found:\n" + "\n".join(failures))

    def test_language_check_detects_uppercase_spanish(self):
        self.assertTrue(list(_spanish_words("ESTE ES EL RESULTADO DE LA PRUEBA.", set())))

    def test_language_check_detects_spanish_in_backticks(self):
        self.assertTrue(list(_spanish_words("`este es el resultado`", set())))

    def test_language_check_detects_spanish_in_guillemets(self):
        self.assertTrue(list(_spanish_words("«este es el resultado»", set())))

    def test_formula_check_detects_prose_operator_mutation(self):
        path = SPECS / "decline-rate-time-refinement.md"
        baseline = json.loads(FIXTURE.read_text())["specs"][f"specs/{path.name}"]
        original = path.read_text()
        mutated = original.replace("q_observed−q0", "q_observed+q0", 1)
        self.assertEqual(_snapshot(original)["formulas"], baseline["formulas"])
        self.assertNotEqual(_snapshot(mutated)["formulas"], baseline["formulas"])

    def test_number_check_detects_bare_sign_flip_in_prose(self):
        path = SPECS / "workflow-controls.md"
        baseline = json.loads(FIXTURE.read_text())["specs"][f"specs/{path.name}"]
        original = path.read_text()
        mutated = original.replace("−60", "+60", 1)
        self.assertEqual(_snapshot(original), baseline)
        mutated_snapshot = _snapshot(mutated)
        self.assertNotEqual(mutated_snapshot.pop("signed_numbers"), baseline.pop("signed_numbers"))
        self.assertEqual(mutated_snapshot, baseline)

    def test_numbers_formulas_and_code_blocks_match_baseline(self):
        baseline = json.loads(FIXTURE.read_text())["specs"]
        files = sorted(SPECS.glob("*.md"))
        self.assertEqual([f"specs/{path.name}" for path in files], sorted(baseline))
        failures = []
        for path in files:
            key = f"specs/{path.name}"
            for kind, values in _snapshot(path.read_text()).items():
                expected = baseline[key][kind]
                if values != expected:
                    missing = list((Counter(expected) - Counter(values)).elements())
                    extra = list((Counter(values) - Counter(expected)).elements())
                    failures.append(f"{key} {kind}: missing={missing!r} extra={extra!r}")
        self.assertEqual(failures, [], "Baseline drift:\n" + "\n".join(failures))
