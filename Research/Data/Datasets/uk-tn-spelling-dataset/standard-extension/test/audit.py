"""Validate TEST structure and screen text overlap using only the Python standard library."""
import argparse
import bz2
import csv
import hashlib
import xml.etree.ElementTree as ET
import collections
import json
import pathlib
import re
import unicodedata


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def tokens(text):
    return tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))


def grams(words):
    return {words[i:i + 8] for i in range(len(words) - 7)}


def check_nodes(nodes, start, end):
    assert isinstance(nodes, list) and nodes
    cursor = start
    for node in nodes:
        a, b = node["start"], node["end"]
        assert type(a) is int and type(b) is int and a == cursor and a < b <= end
        assert ("form" in node) != ("children" in node)
        if "form" in node:
            assert node["form"] in {"NUM", "WORD", "SYMBOL", "SPACE"}
        else:
            check_nodes(node["children"], a, b)
        cursor = b
    assert cursor == end


def node_at(nodes, path):
    assert isinstance(path, list) and path
    for index in path:
        assert type(index) is int and 0 <= index < len(nodes)
        node = nodes[index]
        nodes = node.get("children", [])
    return node


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def project_wiki(raw):
    assert not any(x in raw for x in ("{{", "}}", "<", ">", "&", "{|", "|}", "[http", "__", "~"))
    def link(match):
        parts = match.group(1).split("|")
        assert len(parts) <= 2 and ":" not in parts[0] and parts[-1]
        return parts[-1]
    text = re.sub(r"\[\[([^\[\]]+)\]\]", link, raw)
    text = text.replace(chr(39) * 3, "").replace(chr(39) * 2, "")
    assert not any(x in text for x in ("[", "]", "{", "}", "|"))
    return unicodedata.normalize("NFC", " ".join(text.split()))


def verify_wiki_dump(path, natural):
    if not natural:
        return
    expected = {r["source"]["archive_sha256"] for r in natural}
    assert len(expected) == 1
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    assert h.hexdigest() in expected, "wiki archive checksum mismatch"
    pending = {r["source"]["document_id"].split(":")[1]: r for r in natural}
    assert len(pending) == len(natural), "duplicate wiki page"
    ns = "{http://www.mediawiki.org/xml/export-0.11/}"
    with bz2.open(path, "rb") as f:
        for _, page in ET.iterparse(f, events=("end",)):
            if page.tag != ns + "page":
                continue
            page_id = page.findtext(ns + "id")
            if page_id in pending:
                record = pending.pop(page_id)
                source = record["source"]
                revision = page.find(ns + "revision")
                assert revision is not None
                assert revision.findtext(ns + "id") == source["document_id"].split(":")[2]
                raw = revision.findtext(ns + "text") or ""
                excerpt = raw[source["raw_wikitext_char_start"]:source["raw_wikitext_char_end"]]
                assert digest(excerpt) == source["raw_text_sha256"], record["id"]
                assert project_wiki(excerpt) == record["text"], record["id"]
            page.clear()
            if not pending:
                break
    assert not pending, "wiki pages not found"
    print(f"Wiki archive and {len(natural)} projected excerpts verified.")


def check_wiki_metadata(root, attribution_path, records):
    natural = [r for r in records if r.get("source", {}).get("projection_method") == "simple_wikilink_text_v1"]
    with attribution_path.open(encoding="utf-8", newline="") as f:
        entries = list(csv.DictReader(f, delimiter="\t"))
    attribution = {e["record_id"]: e for e in entries}
    assert len(attribution) == len(entries), "duplicate attribution ID"
    previous_pages = set()
    paths = [root / "standard-core/test/records/natural.jsonl"]
    paths += list((root / "standard-core/natural-supplement").glob("*.jsonl"))
    for path in paths:
        for r in rows(path):
            doc = r.get("source", {}).get("document_id", "")
            if isinstance(doc, str) and doc.startswith("ukwiki:"):
                previous_pages.add(doc.split(":")[1])
    pages = set()
    for r in natural:
        source = r["source"]
        _, page, revision = source["document_id"].split(":")
        assert page not in previous_pages and page not in pages, r["id"]
        pages.add(page)
        assert source["split_group_id"] == "ukwiki:" + page
        assert source["formatted_text_sha256"] == digest(r["text"])
        assert 0 <= source["raw_wikitext_char_start"] < source["raw_wikitext_char_end"]
        e = attribution[r["id"]]
        assert (e["page_id"], e["revision_id"]) == (page, revision)
        assert e["revision_url"] == f"https://uk.wikipedia.org/w/index.php?oldid={revision}"
        assert e["history_url"] == f"https://uk.wikipedia.org/w/index.php?curid={page}&action=history"
    print(f"Wiki attribution and distinct page groups checked: {len(natural)}.")
    return natural


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[2])
    parser.add_argument("--test-dir", "--draft", dest="test_dir", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent)
    parser.add_argument("--against", type=pathlib.Path, action="append", default=[],
                        help="Additional exposure JSONL with text, input, or raw_text fields")
    parser.add_argument("--coverage", action="store_true", help="Print counts by scenario")
    parser.add_argument("--targeted-quota", type=int,
                        help="Require exactly this many targeted synthetic records per scenario")
    parser.add_argument("--min-targeted", type=int,
                        help="Require at least this many targeted synthetic records per scenario")
    parser.add_argument("--attribution", type=pathlib.Path, help="Override wiki attribution TSV")
    parser.add_argument("--wiki-dump", type=pathlib.Path, help="Verify excerpts against the original .bz2 archive")
    args = parser.parse_args()
    if args.targeted_quota is not None and args.targeted_quota < 0:
        parser.error("--targeted-quota must be nonnegative")
    if args.min_targeted is not None and args.min_targeted < 0:
        parser.error("--min-targeted must be nonnegative")
    root, test_dir = args.root, args.test_dir
    scenarios = json.loads((root / "standard-extension/scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    classes = set(json.loads((root / "standard-extension/scenarios.json").read_text(encoding="utf-8"))["classes"])
    modes = {"CARDINAL", "ORDINAL", "FRACTIONAL", "SEPARATOR_BASED", "NATURAL", "DIGIT_BY_DIGIT",
             "GROUPED_DIGITS", "MONETARY_UNITS", "CALENDAR_DATE", "CLOCK_TIME", "EXPAND",
             "SPELL_LETTERS", "READ_AS_WORD", "READ_SYMBOL", "KEEP"}
    records = list(rows(test_dir / "records.jsonl"))
    complex_records = [r for r in records if r.get("source", {}).get("kind") == "ai_assisted_complex_candidate"]
    complex_ids = {r["id"] for r in complex_records}
    assert all(len(r["spans"]) >= 2 for r in complex_records), "complex record needs multiple spans"
    natural = check_wiki_metadata(root, args.attribution or root / "references/ukwiki-attribution.tsv", records)
    if args.wiki_dump:
        verify_wiki_dump(args.wiki_dump, natural)
    by_id = {r["id"]: r for r in records}
    assert len(by_id) == len(records), "duplicate record ID"
    exact_test = collections.defaultdict(list)
    gram_test = collections.defaultdict(list)
    positive_pairs = set()
    targeted_pairs = set()
    positive_forms = set()
    annotated_forms = set()
    complex_forms = set()
    main_forms = set()
    for r in records:
        is_complex = r["id"] in complex_ids
        text = r["text"]
        words = tokens(text)
        assert words
        if is_complex:
            assert unicodedata.normalize("NFC", text) == text, r["id"]
        exact_test[words].append(r["id"])
        for gram in grams(words):
            gram_test[gram].append(r["id"])
        cursor = 0
        for s in r["spans"]:
            a, b = s["start"], s["end"]
            assert type(a) is int and type(b) is int and cursor <= a < b <= len(text), r["id"]
            cursor = b
            annotated_forms.add((s["class"], text[a:b]))
            assert s["class"] in classes and s["targets"], r["id"]
            if "components" in s:
                check_nodes(s["components"], a, b)
            if s["class"] == "DATE" and re.fullmatch(r"FY\d{4}", text[a:b]):
                assert all(t.get("reading_mode") == "CALENDAR_DATE" for t in s["targets"]), r["id"]
            if s["class"] == "ELECTRONIC" and "example" in text[a:b].lower() and len(s["targets"]) > 1:
                for alternative in s["targets"][1:]:
                    spelled = re.search(r"(?<!\S)(і )?(?:ікс|екс) ей ем пі ел і(?!\S)", alternative["text"])
                    if spelled:
                        assert spelled.group(1), (r["id"], "missing initial e in example")
            for t in s["targets"]:
                assert isinstance(t["text"], str) and t["text"]
                assert not ("reading_mode" in t and "reading_steps" in t)
                if "reading_mode" in t:
                    assert t["reading_mode"] in modes
                if t.get("reading_mode") == "KEEP":
                    assert t["text"] == text[a:b]
                if "reading_steps" in t:
                    assert t["reading_steps"] and "components" in s
                    intervals = []
                    for step in t["reading_steps"]:
                        assert step["reading_mode"] in modes
                        node = node_at(s["components"], step["path"])
                        assert node.get("form") != "SPACE"
                        intervals.append((node["start"], node["end"]))
                    ordered = sorted(intervals)
                    assert all(x[1] <= y[0] for x, y in zip(ordered, ordered[1:]))
                if t.get("reading_mode") == "GROUPED_DIGITS":
                    grouping = t["parameters"]["grouping"]
                    if grouping["strategy"] == "CUSTOM":
                        assert all(type(n) is int and 1 <= n <= 3 for n in grouping["groups"])
                        assert sum(grouping["groups"]) == sum(c.isdigit() for c in text[a:b])
            ids = s.get("coverage_ids", [])
            assert len(ids) == len(set(ids))
            for sid in ids:
                scenario = scenarios[sid]
                assert s["class"] == scenario["class"]
                assert s.get("locale", "uk-UA") in scenario["locales"]
                if "reading_policy" in s:
                    assert s["reading_policy"]["profile"] in scenario["profiles"]
                positive_pairs.add((r["id"], sid))
                if r.get("source", {}).get("kind") == "ai_assisted_targeted_candidate":
                    targeted_pairs.add((r["id"], sid))
                positive_forms.add((s["class"], text[a:b]))
            form = (s["class"], text[a:b])
            if is_complex:
                complex_forms.add(form)
                features = s.get("features", [])
                allowed = {"GROUPED", "SIGNED", "SCALED", "RANGE", "SHARED_UNIT", "LEADING_ZEROS",
                           "TRAILING_ZEROS", "ROMAN", "ALPHANUMERIC", "MIXED_SCRIPT", "SCIENTIFIC_NOTATION",
                           "COMPOUND_UNIT", "MULTIDIMENSIONAL", "RATIO", "APPROXIMATE", "TOLERANCE",
                           "BOUNDED", "NESTED"}
                assert isinstance(features, list) and len(features) == len(set(features))
                assert set(features) <= allowed, (r["id"], features)
                if "reading_policy" in s:
                    policy = s["reading_policy"]
                    assert policy["profile"] in {"NATURAL_READING", "EXACT_READING"}
                    constraints = policy["constraints"]
                    assert len(constraints) == len(set(constraints))
                    assert set(constraints) <= {"PRESERVE_PRECISION", "PRESERVE_STRUCTURE",
                                                "SIMPLIFY_VALUE", "EXPAND_VALUE"}
            else:
                main_forms.add(form)
        for match in re.finditer(r"(?<!\w)(?:США|ЮНЕСКО|ISO)(?!\w)", text):
            assert any(s["start"] <= match.start() and match.end() <= s["end"]
                       for s in r["spans"]), ("unannotated context form", r["id"], match.group())
        if is_complex:
            remainder = text
            for s in reversed(r["spans"]):
                remainder = remainder[:s["start"]] + remainder[s["end"]:]
            assert not re.search(r"\d", remainder), ("unannotated digit", r["id"])
    assert all(len(ids) == 1 for ids in exact_test.values()), "duplicate normalized TEST text"
    controls = collections.Counter()
    seen_links = set()
    for link in rows(test_dir / "coverage-links.jsonl"):
        rid, sid, kind = link["record_id"], link["scenario_id"], link["kind"]
        assert rid in by_id and sid in scenarios and kind in {"contrast", "negative"}
        assert isinstance(link.get("reason"), str) and link["reason"]
        assert (rid, sid, kind) not in seen_links
        seen_links.add((rid, sid, kind))
        if kind == "negative":
            assert not by_id[rid]["spans"]
        else:
            assert by_id[rid]["spans"]
        controls[kind, sid] += 1
    linked_ids = {rid for rid, _, _ in seen_links}
    assert all(r["id"] in complex_ids or r["id"] in linked_ids or any(s.get("coverage_ids") for s in r["spans"]) for r in records)
    positives = collections.Counter(sid for _, sid in positive_pairs)
    targeted = collections.Counter(sid for _, sid in targeted_pairs)
    distribution = collections.Counter(targeted[sid] for sid in scenarios)
    print("Targeted synthetic records per scenario: " +
          ", ".join(f"{n} → {count} scenarios" for n, count in sorted(distribution.items())))
    if args.min_targeted is not None:
        too_few = [f"{sid}={targeted[sid]}" for sid in sorted(scenarios) if targeted[sid] < args.min_targeted]
        if too_few:
            raise SystemExit("Targeted minimum not met: " + ", ".join(too_few))
    if args.targeted_quota is not None:
        mismatches = [f"{sid}={targeted[sid]}" for sid in sorted(scenarios)
                      if targeted[sid] != args.targeted_quota]
        if mismatches:
            raise SystemExit("Targeted quota mismatch: " + ", ".join(mismatches))
    if args.coverage:
        print("scenario\tpositive\tcontrast\tnegative")
        for sid in sorted(scenarios):
            print(f"{sid}\t{positives[sid]}\t{controls['contrast', sid]}\t{controls['negative', sid]}")
    print(f"Records: {len(records)}; positive scenarios: {len(positives)}/{len(scenarios)}")
    span_counts = collections.Counter(len(r["spans"]) for r in complex_records)
    print(f"Complex records (included): {len(complex_records)}; spans per record: {dict(sorted(span_counts.items()))}")
    natural_scenarios = {sid for r in records if r.get("source", {}).get("kind") == "natural_wiki_candidate"
                         for s in r["spans"] for sid in s.get("coverage_ids", [])}
    print(f"Natural records: {len(natural)}; natural scenarios: {len(natural_scenarios)}/{len(scenarios)}")
    shared_forms = complex_forms & main_forms
    print(f"Complex class/surface pairs also in non-complex records: {len(shared_forms)}")
    for cls, surface in sorted(shared_forms):
        print(f"  {cls} | {surface}")
    print(f"Contrast links: {sum(v for (k, _), v in controls.items() if k == 'contrast')}; "
          f"negative links: {sum(v for (k, _), v in controls.items() if k == 'negative')}")
    print(f"Scenarios with contrast: {sum((('contrast', sid) in controls) for sid in scenarios)}; "
          f"with negative: {sum((('negative', sid) in controls) for sid in scenarios)}")
    overlapping = {rid for ids in gram_test.values() if len(ids) > 1 for rid in ids}
    print(f"TEST records sharing an 8-token sequence with another TEST record: {len(overlapping)}")
    if overlapping:
        print("  " + ", ".join(sorted(overlapping)))
    defaults = [root / "standard-extension/dev.jsonl", root / "standard-core/dev.jsonl",
                root / "standard-core/dev-synthetic.jsonl"]
    defaults += sorted((root / "standard-core/test/records").glob("*.jsonl"))
    defaults += sorted((root / "standard-core/natural-supplement").glob("*.jsonl"))
    found = bool(overlapping)
    for index, path in enumerate(defaults + args.against, 1):
        exact_hits, gram_hits, count, skipped = set(), set(), 0, 0
        form_hits, annotated_hits, complex_hits = set(), set(), set()
        for r in rows(path):
            text = next((r[k] for k in ("text", "input", "raw_text") if isinstance(r.get(k), str)), None)
            if text is None:
                skipped += 1
                continue
            count += 1
            if index == 1:
                for span in r.get("spans", []):
                    form = (span.get("class"), text[span["start"]:span["end"]])
                    if form in positive_forms:
                        form_hits.add(form)
                    if form in annotated_forms:
                        annotated_hits.add(form)
                    if form in complex_forms:
                        complex_hits.add(form)
            words = tokens(text)
            exact_hits.update(exact_test.get(words, []))
            for gram in grams(words):
                gram_hits.update(gram_test.get(gram, []))
        print(f"Comparison {index} ({path.name}): {count} texts, {skipped} skipped; "
              f"exact={len(exact_hits)}, shared_8={len(gram_hits)}")
        if index == 1:
            print(f"Positive class/surface pairs also in Extension DEV: {len(form_hits)}")
            print(f"All annotated class/surface pairs also in Extension DEV: {len(annotated_hits)}")
            print(f"Complex class/surface pairs also in Extension DEV: {len(complex_hits)}")
            for cls, surface in sorted(complex_hits):
                print(f"  {cls} | {surface}")
        if exact_hits or gram_hits:
            found = True
            print("  " + ", ".join(sorted(exact_hits | gram_hits)))
    if found:
        raise SystemExit("Overlap requires review.")
    print("Structural checks passed. Text checks do not establish semantic or historical independence.")


if __name__ == "__main__":
    main()
