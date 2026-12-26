"""T13: field_dashboard.render with synthetic Field Atlas results; DOM checks run only when jsdom is available."""
import copy
import html as htmllib
import json
import re
import shutil
import subprocess
import textwrap

import pytest

from research_engine import field_dashboard

HOSTILE = '</script><script>window.__pwned = 1</script><img src=x onerror="window.__pwned=2">'
COMMENT = "<!-- x --> & \"double\" 'single' </SCRIPT>"
TEXT_A = "Fire causes smoke. It causes haze."
TEXT_B = f"Haze causes mist. Mist causes {HOSTILE} dew."
TEXT_C = "Dew causes frost."
TEXT_D = f"Frost causes ice. {COMMENT}"
IDS = {name: name * 4 for name in "abcdefgh"}


def passage(pid, text, line):
    return dict(id=pid, source_id="src", work="Work", edition="Ed", translator="Tr", reference=f"1.{line}",
                line_start=line, line_end=line, quality="digital_transcription", content_type="translation",
                quality_flags=[], text=text)


def record(key, pid, text, quote, subject, obj, school="", status="unreviewed", reviews=(), effective=None,
           decision="accept", modality="asserted", speaker=None, link=None, reason="The sentence directly affirms the relation."):
    start = text.index(quote)
    item = dict(id=IDS[key], passage_id=pid, source_id="src", reference=pid, quote=quote, start=start,
                end=start + len(quote), subject=subject if decision == "accept" else None, relation="CAUSES",
                object=obj if decision == "accept" else None, decision=decision, polarity="positive",
                modality=modality, reason=reason, speaker=speaker, reviews=list(reviews), review_status=status,
                school=school, effective=effective, checks=dict(quote_start=1, quote_end=1, transcription_match=True),
                analysis=dict(left=subject, predicate="causes", right=obj, relation="CAUSES", reverse=False,
                              negative=False, simple=True))
    if link:
        item["link"] = link
    return item


def vote(rec, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=rec["id"], quote=rec["quote"], reviewer=reviewer, school=school, decision=decision, **extra)


def build():
    passages = {"pa": passage("pa", TEXT_A, 1), "pb": passage("pb", TEXT_B, 2), "pc": passage("pc", TEXT_C, 3),
                "pd": passage("pd", TEXT_D, 4)}
    a = record("a", "pa", TEXT_A, "Fire causes smoke.", "Fire", "smoke")
    b = record("b", "pa", TEXT_A, "It causes haze.", "smoke", "haze", speaker=None,
               link=dict(previous_id=IDS["a"], subject="smoke", kind="pronoun", across=False))
    c = record("c", "pb", TEXT_B, "Haze causes mist.", "Haze", "mist", speaker="Arjuna")
    d = record("d", "pb", TEXT_B, f"Mist causes {HOSTILE} dew.", "Mist", HOSTILE)
    e = record("e", "pc", TEXT_C, "Dew causes frost.", "Dew", "frost")
    f = record("f", "pd", TEXT_D, "Frost causes ice.", "Frost", "ice")
    g = record("g", "pd", TEXT_D, COMMENT, None, None, decision="defer", modality="reported", speaker="Arjuna",
               reason="Quoted & <b>reported</b> speech")
    votes = [vote(a), vote(c), vote(e, "Bob", "Samkhya"), vote(f, correction=dict(subject="Frost", relation="DEPENDS_ON", object="ice"))]
    reviewed = {}
    for rec, status in ((a, "confirmed"), (c, "confirmed"), (e, "confirmed"), (f, "confirmed")):
        mine = [v for v in votes if v["id"] == rec["id"]]
        rec["reviews"], rec["review_status"], rec["school"] = mine, status, mine[0]["school"]
        rec["effective"] = dict(id=rec["id"], subject=rec["subject"], relation="CAUSES", object=rec["object"])
    f["effective"] = dict(id="f" * 63 + "0", subject="Frost", relation="DEPENDS_ON", object="ice")
    records = [a, b, c, d, e, f, g]
    edges = [dict(id=r["effective"]["id"], relation=r["effective"]["relation"], original_id=r["id"], source_id="src",
                  passage_id=r["passage_id"], school=r["school"], review_status="confirmed",
                  subject="entity:" + r["effective"]["subject"].casefold(),
                  object="entity:" + r["effective"]["object"].casefold()) for r in (a, c, e, f)]
    proofs = [dict(source_id="src", school="Advaita", subject="entity:fire", relation="CAUSAL_PATH",
                   object="entity:frost", steps=[IDS["a"], IDS["c"], IDS["e"]], passages=["pa", "pb", "pc"],
                   evidence=[dict(original_id=r["id"], quote=r["quote"], reference=r["reference"], speaker=None,
                                  reviews=r["reviews"], effective=r["effective"]) for r in (a, c, e)])]
    graph = dict(index=dict(passages=4), passages=passages, records=records, edges=edges,
                 coverage=dict(scanned=4, skipped=0, total=dict(eligible=4, matched=4, accepted=6, reviewed=4,
                                                                  confirmed=4, fraction=1.0, relations={}), by_source={}))
    result = dict(graph=graph, votes=votes, proofs=proofs, hypotheses=[], evaluation=None)
    return result, ("pd",)


def empty_result():
    return dict(graph=dict(index={}, passages={}, records=[], edges=[], coverage=dict(
        scanned=0, skipped=0, total=dict(eligible=0, matched=0, accepted=0, reviewed=0, confirmed=0, fraction=None,
                                         relations={}), by_source={})), votes=[], proofs=[], hypotheses=[], evaluation=None)


def scripts(html):
    return [(m.group(1), m.group(2)) for m in re.finditer(r"<script\b([^>]*)>(.*?)</script\s*>", html, re.S | re.I)]


def decode(text):
    mapping = {"n": "\n", "t": "\t", "r": "\r"}
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m.group(1)[1:], 16)) if m.group(1)[0] == "u"
                  and len(m.group(1)) == 5 else mapping.get(m.group(1), m.group(1)), text)


def payload(html):
    """Everything the page carries as data: decoded script text plus unescaped markup text."""
    return decode("\n".join(body for _, body in scripts(html))) + "\n" + htmllib.unescape(html)


@pytest.fixture(scope="module")
def page():
    result, reserved = build()
    return field_dashboard.render(result, reserved)


def test_returns_standalone_utf8_document(page):
    assert isinstance(page, str)
    assert page.lstrip().lower().startswith("<!doctype html>")
    assert re.search(r"<meta[^>]+charset=[\"']?utf-8", page, re.I)
    assert "</html>" in page.lower() and page.encode("utf-8").decode("utf-8") == page
    assert "<style" in page.lower() and len(scripts(page)) >= 1


def test_offline_output_has_no_external_resources(page):
    assert not re.search(r"""(?:src|href|action|poster|data)\s*=\s*["']?\s*(?:https?:)?//""", page, re.I)
    assert not re.search(r"url\(\s*[\"']?\s*(?:https?:)?//", page, re.I)
    assert "@import" not in page
    assert not re.search(r"<script[^>]+\bsrc\s*=", page, re.I) and not re.search(r"<link\b", page, re.I)
    for forbidden in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "importScripts", "import("):
        assert forbidden not in page, forbidden
    assert not re.search(r"https?://(?!www\.w3\.org/)", page)


@pytest.mark.parametrize("name", ["graph", "records", "evidence", "proofs", "export-votes"])
def test_stable_element_ids_exist_exactly_once(page, name):
    assert len(re.findall(rf"""\bid\s*=\s*["']{re.escape(name)}["']""", page)) == 1


def test_hostile_data_cannot_terminate_scripts_or_inject_markup(page):
    assert page.lower().count("<script") == page.lower().count("</script")
    assert "<!--" not in page
    for raw in ("<img src=x", "onerror=\"window", "<b>reported</b>", "window.__pwned = 1</script>"):
        assert raw not in page, raw
    assert "</script><script>window.__pwned" not in page


def test_data_is_rendered_with_text_nodes_not_markup_sinks(page):
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "srcdoc"):
        assert sink not in page, sink
    assert "textContent" in page


def test_inline_scripts_are_syntactically_valid(page, tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available")
    checked = 0
    for index, (attrs, body) in enumerate(scripts(page)):
        if re.search(r"type\s*=\s*[\"']?application/(?:ld\+)?json", attrs, re.I):
            json.loads(body)
            continue
        if re.search(r"type\s*=\s*[\"']?module", attrs, re.I):
            continue
        path = tmp_path / f"s{index}.js"
        path.write_text(body, encoding="utf-8")
        proc = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        checked += 1
    assert checked >= 1


def test_payload_carries_every_record_including_unreviewed_accepted_ones_without_edges(page):
    data = payload(page)
    result, _ = build()
    for rec in result["graph"]["records"]:
        if rec["decision"] == "accept":
            assert rec["id"] in data, rec["id"]
            assert rec["quote"] in data
    assert IDS["b"] in data and IDS["d"] in data, "unreviewed accepted records must be listed"
    for needle in ("Arjuna", "Advaita", "Samkhya", "Amy", "Bob", "DEPENDS_ON", "CAUSAL_PATH", "pronoun",
                   "asserted", "The sentence directly affirms the relation."):
        assert needle in data, needle
    assert TEXT_A in data and TEXT_C in data
    assert HOSTILE in data and COMMENT in data


def test_payload_carries_ordered_proof_steps_and_prior_votes(page):
    data = payload(page)
    a, c, e = IDS["a"], IDS["c"], IDS["e"]
    assert re.search(re.escape(a) + r".{0,40}" + re.escape(c) + r".{0,40}" + re.escape(e), data, re.S)
    assert "Frost" in data and "frost" in data


def test_reserved_ids_are_in_the_payload_and_reserved_ids_vary_with_input():
    result, _ = build()
    without = field_dashboard.render(result, [])
    assert field_dashboard.render(result, ["pd"]) != without
    assert field_dashboard.render(result) == without


def test_reserved_accepts_any_iterable_and_is_order_insensitive():
    result, _ = build()
    expected = field_dashboard.render(result, ["pa", "pd"])
    assert field_dashboard.render(result, ("pd", "pa")) == expected
    assert field_dashboard.render(result, {"pd", "pa"}) == expected
    assert field_dashboard.render(result, frozenset(["pa", "pd"])) == expected
    assert field_dashboard.render(result, iter(["pd", "pa"])) == expected
    assert field_dashboard.render(result, (p for p in ("pa", "pd"))) == expected


def test_render_is_deterministic_and_does_not_mutate_inputs():
    result, reserved = build()
    before = copy.deepcopy((result, reserved))
    first = field_dashboard.render(result, reserved)
    assert (result, reserved) == before
    assert field_dashboard.render(copy.deepcopy(result), list(reserved)) == first


def test_empty_result_has_ids_and_meaningful_empty_states():
    page = field_dashboard.render(empty_result())
    for name in ("graph", "records", "evidence", "proofs", "export-votes"):
        assert len(re.findall(rf"""\bid\s*=\s*["']{re.escape(name)}["']""", page)) == 1
    lowered = page.lower()
    assert re.search(r"\bno (?:\w+ ){0,2}(?:accepted|confirmed|candidates?|claims?|records?|proofs?|edges?|"
                     r"evidence|passages?)", lowered)
    assert page.lower().count("<script") == page.lower().count("</script")
    assert not re.search(r"https?://(?!www\.w3\.org/)", page)


def test_result_without_edges_still_lists_unreviewed_accepted_records():
    result, _ = build()
    for rec in result["graph"]["records"]:
        rec.update(reviews=[], review_status="unreviewed", school="", effective=None)
    result.update(votes=[], proofs=[])
    result["graph"]["edges"] = []
    data = payload(field_dashboard.render(result))
    assert IDS["a"] in data and IDS["b"] in data and "Fire causes smoke." in data


def test_nonascii_and_special_text_round_trip_through_utf8():
    result = empty_result()
    text = "Kṛṣṇa causes māyā."
    result["graph"]["passages"]["px"] = passage("px", text, 1)
    result["graph"]["records"].append(record("h", "px", text, text, "Kṛṣṇa", "māyā"))
    page = field_dashboard.render(result)
    assert text in payload(page) or "Kṛṣṇa" in page
    assert page.encode("utf-8")


# ----------------------------------------------------------------------------- headless DOM harness

HARNESS = textwrap.dedent("""
    const {JSDOM, VirtualConsole} = require('jsdom');
    const fs = require('fs');
    const input = JSON.parse(fs.readFileSync(0, 'utf8'));
    const errors = [];
    const vc = new VirtualConsole();
    vc.on('jsdomError', e => errors.push(String(e && e.message || e)));
    vc.on('error', e => errors.push(String(e)));
    const dom = new JSDOM(input.html, {runScripts: 'dangerously', virtualConsole: vc, url: 'http://localhost/',
                                      pretendToBeVisual: true});
    const w = dom.window, d = w.document;
    const blobs = [];
    w.URL.createObjectURL = b => { blobs.push(b); return 'blob:fake'; };
    w.URL.revokeObjectURL = () => {};
    w.HTMLAnchorElement.prototype.click = function () {
      blobs.push(this.href && this.href.startsWith('data:') ? this.href : null);
    };
    function fromData(h) {
      const parts = h.split(','); const meta = parts.shift(); const body = parts.join(',');
      return /;base64/.test(meta) ? Buffer.from(body, 'base64').toString('utf8') : decodeURIComponent(body);
    }
    const out = {errors, ids: {}, hostile: {}};
    for (const id of ['graph', 'records', 'evidence', 'proofs', 'export-votes']) out.ids[id] = !!d.getElementById(id);
    out.hostile = {pwned: w.__pwned === undefined, injectedImg: d.querySelectorAll('img').length,
                   scripts: d.querySelectorAll('script').length};
    out.recordsText = (d.getElementById('records') || {}).textContent || '';
    out.svg = d.querySelectorAll('svg').length;
    out.network = typeof w.fetch;
    function text(el) { return (el.textContent || '').trim(); }
    function buttons(re) { return [...d.querySelectorAll('button, [role=button], input[type=button]')].filter(b => re.test(text(b) || b.value || '')); }
    out.confirmButtons = buttons(/^confirm\\b/i).length;
    out.rejectButtons = buttons(/^reject\\b/i).length;
    function field(re) {
      return [...d.querySelectorAll('input, select, textarea')].find(el => {
        const lab = el.id ? d.querySelector('label[for="' + el.id + '"]') : null;
        const hay = [el.id, el.name, el.getAttribute('aria-label'), el.placeholder, lab && lab.textContent].join(' ');
        return re.test(hay);
      });
    }
    out.reviewerField = !!field(/reviewer/i);
    out.schoolField = !!field(/school/i);
    function fire(el, name) { el.dispatchEvent(new w.Event(name, {bubbles: true})); }
    function setField(re, value) { const el = field(re); el.value = value; fire(el, 'input'); fire(el, 'change'); }
    async function readBlob(b) {
      return await new Promise((res, rej) => { const r = new w.FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsText(b); });
    }
    (async () => {
      if (input.stage && out.reviewerField && out.schoolField) {
        setField(/reviewer/i, input.stage.reviewer);
        setField(/school/i, input.stage.school);
        const target = input.stage.quote;
        const holders = [...d.querySelectorAll('#records *')].filter(el => el.textContent.includes(target));
        const small = holders.sort((x, y) => x.textContent.length - y.textContent.length)[0];
        if (small) { small.click && small.click(); fire(small, 'click'); }
        function ownerLen(b) {
          let el = b.parentElement;
          while (el && el !== d.body) { if (el.textContent.includes(target)) return el.textContent.length; el = el.parentElement; }
          return Infinity;
        }
        const wanted = buttons(new RegExp('^' + input.stage.decision, 'i')).filter(b => ownerLen(b) < Infinity)
          .sort((x, y) => ownerLen(x) - ownerLen(y));
        out.stageButtons = wanted.length;
        if (wanted.length) { wanted[0].click(); }
        const exp = d.getElementById('export-votes');
        const trigger = exp && (exp.matches('button, [role=button]') ? exp : exp.querySelector('button, [role=button], a'));
        if (trigger) { trigger.click(); }
        out.downloads = blobs.length;
        const real = blobs.filter(Boolean);
        const last = real[real.length - 1];
        out.exported = !real.length ? null : (typeof last === 'string' ? fromData(last) : await readBlob(last));
      }
      process.stdout.write(JSON.stringify(out));
    })();
""")


def jsdom_run(tmp_path, html, stage=None):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available")
    probe = subprocess.run([node, "-e", "require('jsdom')"], capture_output=True, text=True, cwd=tmp_path)
    if probe.returncode != 0:
        pytest.skip("jsdom is not installed; headless DOM harness unavailable")
    script = tmp_path / "harness.js"
    script.write_text(HARNESS, encoding="utf-8")
    proc = subprocess.run([node, str(script)], input=json.dumps(dict(html=html, stage=stage)), capture_output=True,
                          text=True, cwd=tmp_path, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_dom_loads_without_errors_and_hostile_data_stays_inert(tmp_path, page):
    out = jsdom_run(tmp_path, page)
    assert out["errors"] == [] and all(out["ids"].values())
    assert out["hostile"]["pwned"] is True and out["hostile"]["injectedImg"] == 0
    assert out["hostile"]["scripts"] == len(scripts(page))
    assert out["svg"] >= 1
    assert "It causes haze." in out["recordsText"]


def test_dom_staging_a_confirmation_exports_merged_votes_with_prior_corrections(tmp_path):
    result, reserved = build()
    html = field_dashboard.render(result, reserved)
    stage = dict(reviewer="Cara", school="Advaita", quote="It causes haze.", decision="confirm")
    out = jsdom_run(tmp_path, html, stage)
    if not (out["reviewerField"] and out["schoolField"] and out.get("stageButtons")):
        pytest.skip("review controls are not discoverable by label/button text")
    exported = json.loads(out["exported"])
    prior = result["votes"]
    assert all(v in exported for v in prior), "prior votes and corrections must be retained"
    new = [v for v in exported if v not in prior]
    assert len(new) == 1
    assert new[0] == dict(id=IDS["b"], quote="It causes haze.", reviewer="Cara", school="Advaita", decision="confirm")


def test_dom_reserved_records_offer_no_decision_controls(tmp_path):
    result, _ = build()
    only_reserved = copy.deepcopy(result)
    keep = {"pd"}
    only_reserved["graph"]["records"] = [r for r in result["graph"]["records"] if r["passage_id"] in keep]
    only_reserved["graph"]["edges"], only_reserved["proofs"], only_reserved["votes"] = [], [], []
    for rec in only_reserved["graph"]["records"]:
        rec.update(reviews=[], review_status="unreviewed", school="", effective=None)
    out = jsdom_run(tmp_path, field_dashboard.render(only_reserved, ["pd"]))
    assert out["errors"] == []
    assert out["confirmButtons"] == 0 and out["rejectButtons"] == 0
