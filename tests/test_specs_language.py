"""Language and numerical preservation checks for the specification set."""

import json
import re
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "specs"
FIXTURE = ROOT / "tests/fixtures/specs_baseline.json"

# Common Spanish function words that are not ordinary English words or math
# identifiers. Single-letter variables (y, e, o, a) and English collisions such
# as "no" and "al" (from "et al.") are deliberately absent.
SPANISH_FUNCTION_WORDS = {
    "de", "la", "el", "que", "los", "las", "del", "por", "con", "para",
    "una", "un", "se", "en", "es", "son", "lo", "su", "sus", "como", "más",
    "pero", "sin", "entre", "cada", "desde", "hasta", "sobre", "este", "esta",
    "estos", "estas", "ese", "esa", "si", "le", "ya",
}

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*(?:[eE][+-−]?\d+)?")
LATEX_RE = re.compile(r"\$\$?[^$\n]+\$\$?")


def _without_fences(text):
    lines = text.splitlines(keepends=True)
    out = []
    inside = False
    fence = None
    for line in lines:
        match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if match:
            token = match.group(1)[0]
            length = len(match.group(1))
            if not inside:
                inside = True
                fence = (token, length)
                out.append("\n" * line.count("\n"))
                continue
            if (
                token == fence[0]
                and length >= fence[1]
                and line.strip().strip(token) == ""
            ):
                inside = False
                fence = None
                out.append("\n" * line.count("\n"))
                continue
        out.append("\n" * line.count("\n") if inside else line)
    return "".join(out)


def _fenced_blocks(text):
    blocks = []
    lines = text.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        match = re.match(r"^\s*(`{3,}|~{3,})", lines[index])
        if not match:
            index += 1
            continue
        token = match.group(1)[0]
        length = len(match.group(1))
        end = index + 1
        while end < len(lines):
            closing = re.match(
                r"^\s*(" + re.escape(token) + r"{%d,})\s*$" % length, lines[end]
            )
            if closing:
                end += 1
                break
            end += 1
        blocks.append("".join(lines[index:end]))
        index = end
    return blocks


def _code_spans(text):
    text = _without_fences(text)
    spans = []
    index = 0
    length = len(text)
    while index < length:
        if text[index] != "`":
            index += 1
            continue
        start = index
        while start < length and text[start] == "`":
            start += 1
        run = start - index
        scan = start
        while scan < length:
            if text[scan] != "`":
                scan += 1
                continue
            end = scan
            while end < length and text[end] == "`":
                end += 1
            if end - scan == run:
                spans.append(text[start:scan])
                index = end
                break
            scan = end
        else:
            index = start
    return spans


def _without_code_spans(text):
    spans = _code_spans(text)
    result = []
    index = 0
    length = len(text)
    while index < length:
        if text[index] != "`":
            result.append(text[index])
            index += 1
            continue
        start = index
        while start < length and text[start] == "`":
            start += 1
        run = start - index
        scan = start
        while scan < length:
            if text[scan] != "`":
                scan += 1
                continue
            end = scan
            while end < length and text[end] == "`":
                end += 1
            if end - scan == run:
                result.append(" ")
                index = end
                break
            scan = end
        else:
            result.append(text[index])
            index += 1
    return "".join(result)


def _is_prose_span(span):
    stripped = span.strip()
    if not stripped:
        return True
    if stripped.startswith("- [ ] "):
        return True
    if re.search(r"\s", stripped) and stripped.endswith("."):
        return True
    if re.search(r"<[^>]+>", stripped):
        return True
    if re.match(r"^\d+ - [A-Za-zÁ-ÿ]+$", stripped):
        return True
    if (
        stripped.startswith("(")
        and stripped.endswith(")")
        and "," in stripped
        and not re.search(r"[=*+^]", stripped)
        and not re.search(r"\d", stripped)
        and not re.search(r"[/*]", stripped)
    ):
        return True
    if (
        stripped.startswith("(")
        and stripped.endswith(")")
        and "," in stripped
        and " " in stripped
        and not re.search(r"[=*+^]", stripped)
        and not re.search(r"\d", stripped)
    ):
        return True
    if " " in stripped and not re.search(r"[0-9=*/_^+*]", stripped):
        return True
    return False


def _prose_for_language(text):
    text = _without_fences(text)
    text = _without_code_spans(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\]\([^)]*\)", "] ", text)
    text = re.sub(r"«[^»]*»", " ", text)
    text = re.sub(r"\bet al\.", " ", text)
    text = re.sub(r"\bde Hoog\b", " ", text, flags=re.IGNORECASE)
    # sin(phi), sin/cos are mathematical functions, not the Spanish word.
    text = re.sub(r"\bsin(?=\s*[(/])", " ", text)
    return text


def _formula_spans(text):
    return sorted(
        [span for span in _code_spans(text) if not _is_prose_span(span)]
        + LATEX_RE.findall(text)
    )


class SpecificationLanguageTests(unittest.TestCase):
    def test_all_specification_files_are_scanned(self):
        names = sorted(path.name for path in SPECS.glob("*.md"))
        self.assertEqual(len(names), 100)
        self.assertIn("template.md", names)
        self.assertNotIn("template.es.md", names)

    def test_specs_have_no_spanish_function_words_in_prose(self):
        failures = []
        for path in sorted(SPECS.glob("*.md")):
            prose = _prose_for_language(path.read_text())
            for match in re.finditer(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", prose):
                word = match.group(0)
                if word != word.lower():
                    continue
                if word not in SPANISH_FUNCTION_WORDS:
                    continue
                context = prose[max(0, match.start() - 40): match.start() + 40]
                failures.append(f"{path.name}: {word!r} in {context!r}")
        self.assertEqual(failures, [], "Spanish function words found:\n" + "\n".join(failures))

    def test_numbers_formulas_and_code_blocks_match_baseline(self):
        baseline = json.loads(FIXTURE.read_text())["specs"]
        names = sorted(path.name for path in SPECS.glob("*.md"))
        self.assertEqual(sorted(f"specs/{name}" for name in names), sorted(baseline))

        failures = []
        for name in names:
            key = f"specs/{name}"
            text = (SPECS / name).read_text()
            actual = {
                "numbers": sorted(NUMBER_RE.findall(text)),
                "formulas": _formula_spans(text),
                "fences": sorted(_fenced_blocks(text)),
            }
            expected = baseline[key]
            for kind in ("numbers", "formulas", "fences"):
                actual_counts = Counter(actual[kind])
                expected_counts = Counter(expected[kind])
                if actual_counts == expected_counts:
                    continue
                missing = dict(expected_counts - actual_counts)
                extra = dict(actual_counts - expected_counts)
                failures.append(f"{key} {kind}: missing={missing!r} extra={extra!r}")
        self.assertEqual(failures, [], "Baseline drift:\n" + "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
