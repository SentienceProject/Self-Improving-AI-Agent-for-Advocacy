#!/usr/bin/env python3
"""Normalise PDF-extracted corpus text so plain-text search works.

Writes cleaned copies to a separate directory and never touches the originals.
Every output file has exactly the same number of lines as its source, so line
references such as "TAWS L1556" stay valid in both copies.

What it fixes:
  1. Unicode ligature characters (U+FB00-FB06) -> plain letters ("ﬁ" -> "fi").
  2. Private-use characters (U+E000-F8FF) that broken PDF fonts emit in place of
     ligatures. Fonts disagree on which code point means which ligature (one
     paper uses U+E000 for both "fi" and "ff"), so each occurrence is resolved
     by dictionary: try fi/fl/ff/ffi/ffl and keep whichever forms a word seen
     elsewhere in the corpus. Unresolvable ones fall back to the most common
     resolution for that code point in that file.
  3. Private-use punctuation (curly quotes, apostrophes) via an optional
     per-file JSON map, because a dictionary can't infer punctuation.
  4. Words split across lines by a hyphen ("signifi-" / "cant"). The corpus is
     its own dictionary: a split is joined only if the joined word occurs
     elsewhere unhyphenated, kept as a hyphenated compound if that form occurs
     elsewhere ("welfare-relevant"), and otherwise left alone. URLs are skipped.
     The rejoined word is moved onto the first line so line numbers don't shift.
  5. Soft hyphens (U+00AD) are removed.

Standard library only, no network. Usage (from the workspace folder):
  python3 scripts/normalize_corpus.py                # workspace/corpus -> workspace/corpus/normalized
  python3 scripts/normalize_corpus.py --check        # verify, write nothing
  python3 scripts/normalize_corpus.py IN_DIR OUT_DIR [--map MAP.json] [--wordlist FILE]

scripts/add_paper.py and scripts/import_zotero.py run it after adding papers, so the copies stay current. A
per-paper map for private-use punctuation (item 3) is read from my/corpus-map.json when it exists:
{"<file name>": {"E006": "\u201d", ...}, "*": {...for every file}}. Copies whose original is gone are removed.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
             "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"}
CANDIDATES = ["fi", "fl", "ff", "ffi", "ffl"]
PUA = "\ue000-\uf8ff"
WORD_WITH_PUA = re.compile(rf"[A-Za-z{PUA}]*[{PUA}][A-Za-z{PUA}]*")
PLAIN_WORD = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")
LINE_END_SPLIT = re.compile(r"(\S*?)([A-Za-z]+)-$")
LINE_START = re.compile(r"^(\s*)([a-z]+)(\S*)")


SUFFIXES = ["s", "es", "ed", "d", "ing", "ly", "er", "ers", "al", "ally", "ment", "ments", "ness", "ity", "ities"]


def is_pua(ch):
    return 0xE000 <= ord(ch) <= 0xF8FF


def known(word, words):
    """True if word, or word with a common suffix swapped for a base form, is in the vocabulary."""
    w = word.lower()
    if w in words:
        return True
    for suf in SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            base = w[: -len(suf)]
            if base in words or base + "e" in words or (base.endswith("i") and base[:-1] + "y" in words):
                return True
    return False


def build_vocab(texts, wordlist=None):
    """Words and hyphenated compounds that appear mid-line in the corpus."""
    words, compounds = collections.Counter(), collections.Counter()
    for text in texts:
        prev_split = False
        for line in text.splitlines():
            line = line.rstrip()
            if prev_split:  # drop the continuation fragment ("cant" after "signifi-")
                line = line.split(None, 1)[1] if " " in line.strip() else ""
            prev_split = line.endswith("-")
            if prev_split:  # drop the fragment that a split leaves behind
                line = line.rsplit(None, 1)[0] if " " in line else ""
            line = WORD_WITH_PUA.sub(" ", line)  # broken words would add fragments like "signi"
            for tok in PLAIN_WORD.findall(line):
                tok = tok.lower()
                if "-" in tok:
                    compounds[tok] += 1
                    words.update(p for p in tok.split("-") if len(p) > 1)
                else:
                    words[tok] += 1
    if wordlist:
        for w in Path(wordlist).read_text(encoding="utf-8").split():
            words[w.lower()] += 1
    return words, compounds


def resolve_pua_ligatures(text, punct_map, words, stats):
    """Replace in-word private-use characters with the ligature that forms a word."""
    for cp, repl in punct_map.items():
        text = text.replace(chr(int(cp, 16)), repl)

    votes = collections.defaultdict(collections.Counter)
    pending = []

    def choose(token):
        positions = [i for i, ch in enumerate(token) if is_pua(ch)]
        if len(positions) != 1:
            return None
        i = positions[0]
        hits = [c for c in CANDIDATES if (token[:i] + c + token[i + 1:]).lower() in words]
        if not hits:  # allow inflected forms ("conflicting" when only "conflict" occurs)
            hits = [c for c in CANDIDATES if known(token[:i] + c + token[i + 1:], words)]
        if len(hits) == 1:
            votes[token[i]][hits[0]] += 1
            return token[:i] + hits[0] + token[i + 1:]
        return None

    def sub(m):
        token = m.group(0)
        fixed = choose(token)
        if fixed is None:
            pending.append(token)
            return token
        stats["pua_resolved_by_dictionary"] += 1
        return fixed

    text = WORD_WITH_PUA.sub(sub, text)

    # Fallback: most common resolution for that code point in this file.
    def fallback(m):
        token = m.group(0)
        out = []
        for ch in token:
            if is_pua(ch) and votes[ch]:
                out.append(votes[ch].most_common(1)[0][0])
                stats["pua_resolved_by_fallback"] += 1
            else:
                out.append(ch)
        return "".join(out)

    if pending:
        text = WORD_WITH_PUA.sub(fallback, text)

    leftover = collections.Counter(f"U+{ord(ch):04X}" for ch in text if is_pua(ch))
    stats["pua_unresolved"] = dict(leftover)
    stats["pua_mapping"] = {f"U+{ord(k):04X}": dict(v) for k, v in votes.items()}
    return text


def rejoin_hyphens(lines, words, compounds, stats):
    """Join line-end hyphen splits in place without changing the line count."""
    for i in range(len(lines) - 1):
        line = lines[i]
        m = LINE_END_SPLIT.search(line)
        if not m:
            continue
        prefix, left = m.group(1), m.group(2)
        if re.search(r"(https?:|www\.|/|@|\.\w)", prefix + left):
            stats["hyphen_skipped_url"] += 1
            continue
        n = LINE_START.match(lines[i + 1])
        if not n:
            continue
        indent, right, trail = n.groups()
        joined, compound = (left + right).lower(), f"{left}-{right}".lower()
        if compound in compounds:
            new_word = f"{left}-{right}"
            stats["hyphen_kept_compound"] += 1
        elif known(joined, words):
            new_word = left + right
            stats["hyphen_joined"] += 1
        elif (left.islower() and left in words and right in words
              and len(left) > 2 and len(right) > 2):
            new_word = f"{left}-{right}"  # both halves are words: most likely a compound
            stats["hyphen_kept_compound_guess"] += 1
        else:
            stats["hyphen_unresolved"] += 1
            continue
        lines[i] = line[:m.start(2)] + new_word + trail
        lines[i + 1] = indent + lines[i + 1][n.end():].lstrip()
    return lines


def normalise(text, punct_map, words, compounds):
    stats = collections.Counter()
    for lig, repl in LIGATURES.items():
        stats["unicode_ligatures"] += text.count(lig)
        text = text.replace(lig, repl)
    stats["soft_hyphens"] = text.count("\u00ad")
    text = text.replace("\u00ad", "")
    text = resolve_pua_ligatures(text, punct_map, words, stats)
    trailing_newline = text.endswith("\n")
    lines = rejoin_hyphens(text.split("\n"), words, compounds, stats)
    text = "\n".join(lines)
    if trailing_newline and not text.endswith("\n"):
        text += "\n"
    return text, dict(stats)


ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "workspace" / "corpus"
MY_MAP = ROOT / "my" / "corpus-map.json"
NOT_PAPERS = {"SOURCES.md", "INDEX.md", "README.md"}


def first_meta(text):
    m = re.search(r"_Extracted from (.+?), (\d+) pages\._", text[:500])
    if m:
        return m.group(1), int(m.group(2))
    m = re.search(r"^- Source: (.+)$", text[:1500], re.M)   # add_paper.py's and import_zotero.py's header
    return (m.group(1).strip().replace("|", "/")[:80], None) if m else ("?", None)


def write_index(out_dir, rows):
    lines = [
        "# Corpus index (normalised copies)",
        "",
        "Generated by `scripts/normalize_corpus.py`. Don't edit by hand; re-run the script.",
        "",
        "**Use these copies for searching and quoting.** They repair ligatures, curly quotes and line-end hyphenation",
        "so grep works; no word is changed. Line numbers match the originals exactly, so an `L1556` reference is",
        "valid in both. The originals in the parent folder contain invisible broken characters, so text copied from",
        "them can silently fail to match. When exact wording matters for a public draft, confirm the quote against",
        "the PDF, never against a summary or translation.",
        "",
        "| File | Source PDF | Pages | Ligatures fixed | Hyphen splits joined / kept as compound / left | Unresolved private-use chars |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        s = r["stats"]
        lig = s.get("unicode_ligatures", 0) + s.get("pua_resolved_by_dictionary", 0) + s.get("pua_resolved_by_fallback", 0)
        unresolved = ", ".join(f"{k}×{v}" for k, v in s.get("pua_unresolved", {}).items()) or "none"
        lines.append(f"| {r['name']} | {r['pdf']} | {r['pages'] or '?'} | {lig} | "
                     f"{s.get('hyphen_joined', 0)} / {s.get('hyphen_kept_compound', 0) + s.get('hyphen_kept_compound_guess', 0)} / "
                     f"{s.get('hyphen_unresolved', 0)} | {unresolved} |")
    lines += ["", "Per-file details (including which ligature each private-use code point resolved to) are in",
              "`normalization_report.json`."]
    (out_dir / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def refresh():
    """Bring workspace/corpus/normalized up to date after papers were added. Never raises: adding a paper
    shouldn't fail because of this. Returns a one-line note for the caller to print."""
    try:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            main([])
        return "Normalized copies updated (workspace/corpus/normalized/)."
    except (Exception, SystemExit) as e:   # noqa: BLE001
        return f"Couldn't update the normalized copies ({e}); run python3 scripts/normalize_corpus.py to see why."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("in_dir", type=Path, nargs="?", default=CORPUS)
    ap.add_argument("out_dir", type=Path, nargs="?")
    ap.add_argument("--map", type=Path, help="JSON: {filename: {\"E006\": \"\\u201d\", ...}}, or \"*\" for all files "
                    "(default: my/corpus-map.json, if it exists)")
    ap.add_argument("--wordlist", type=Path, help="optional extra word list, one word per line")
    ap.add_argument("--glob", default="*.md,*.txt", help="which files to normalise, comma-separated (default *.md,*.txt)")
    ap.add_argument("--check", action="store_true", help="verify existing output; write nothing")
    args = ap.parse_args(argv)
    if args.map is None and MY_MAP.exists():
        args.map = MY_MAP

    in_dir = args.in_dir.resolve()
    out_dir = (args.out_dir or args.in_dir / "normalized").resolve()
    if in_dir == out_dir:
        sys.exit("refusing to write into the input directory")
    files = sorted({p for g in args.glob.split(",") for p in in_dir.glob(g.strip())
                    if p.is_file() and p.name not in NOT_PAPERS})
    if not files:
        sys.exit(f"no files matching {args.glob} in {in_dir}")
    raw = {p.name: p.read_text(encoding="utf-8", newline="") for p in files}
    crlf = {name: "\r\n" in t for name, t in raw.items()}
    texts = {name: t.replace("\r\n", "\n") for name, t in raw.items()}

    if args.check:
        bad = 0
        for name, src in texts.items():
            out = out_dir / name
            if not out.exists():
                print(f"MISSING  {name}"); bad += 1; continue
            dst = out.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
            pages_src = re.findall(r"<!-- page \d+ -->", src)
            pages_dst = re.findall(r"<!-- page \d+ -->", dst)
            pua = sum(is_pua(c) for c in dst)
            ok = src.count("\n") == dst.count("\n") and pages_src == pages_dst
            print(f"{'OK   ' if ok else 'FAIL '}   {name}: lines {src.count(chr(10))}->{dst.count(chr(10))}, "
                  f"page markers {'same' if pages_src == pages_dst else 'DIFFER'}, private-use chars left {pua}")
            bad += not ok
        sys.exit(1 if bad else 0)

    punct = json.loads(args.map.read_text(encoding="utf-8")) if args.map else {}
    # Vocabulary comes from the corpus itself, after the unambiguous Unicode ligature fix.
    pre = []
    for t in texts.values():
        for lig, repl in LIGATURES.items():
            t = t.replace(lig, repl)
        pre.append(t)
    words, compounds = build_vocab(pre, args.wordlist)

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.iterdir():   # copies of papers that were removed from the corpus
        if old.is_file() and old.suffix in (".md", ".txt") and old.name not in raw and old.name not in NOT_PAPERS:
            old.unlink()
    rows, report = [], {}
    for name, text in texts.items():
        fmap = {**punct.get("*", {}), **punct.get(name, {})}
        fixed, stats = normalise(text, fmap, words, compounds)
        assert fixed.count("\n") == text.count("\n"), f"line count changed in {name}"
        if crlf[name]:
            fixed_out = fixed.replace("\n", "\r\n")
        else:
            fixed_out = fixed
        (out_dir / name).write_text(fixed_out, encoding="utf-8", newline="")
        pdf, pages = first_meta(text)
        rows.append({"name": name, "pdf": pdf, "pages": pages, "stats": stats})
        report[name] = stats
        print(f"{name}: {json.dumps({k: v for k, v in stats.items() if k != 'pua_mapping'})}")
    (out_dir / "normalization_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_index(out_dir, rows)
    print(f"\nwrote {len(rows)} files + INDEX.md + normalization_report.json to {out_dir}")


if __name__ == "__main__":
    main()
