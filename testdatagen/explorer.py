"""
explorer.html: the test cases in a browser, with no server and no install.

One self-contained file: filter by country, rail, result and area, read any case in plain language, see the
changed field next to its valid value, copy the values for a form or the JSON for an API call, and scan a
coverage matrix of every country and rail. Open it by double-clicking.
"""
import json
from . import describe

MAX_CASES = 9000      # beyond this the page embeds the standard tier only, to stay a reasonable size

def _case(r):
    pol = r.get("policy")
    c = {"id": r["test_id"], "k": "p" if "payment" in r else "b", "s": r["summary"], "t": r["tier"], "c": r["destination_country"],
         "n": r["country_name"], "r": r["rail"], "a": r["axis"], "ar": r["archetype"], "sc": r["scenario"], "e": r["expected_result"],
         "code": r.get("expected_reason_code", ""), "cn": r.get("expected_reason_name", ""), "st": r.get("rejection_stage", ""),
         "rb": r.get("rule_basis", ""), "cf": r.get("confidence", ""), "h": r["how_to_verify"], "m": r["mutation"], "no": r.get("notes", ""), "br": (r.get("bank_reference") or {}).get("description", ""),
         "j": {k: r[k] for k in ("payment", "beneficiary") if k in r}}
    if pol: c["pol"] = [pol["rule"], bool(pol.get("confirmed"))]
    if r.get("corridor"): c["cor"] = r["corridor"]
    life = r.get("lifecycle")
    if life: c["lf"] = {"o": life["outcome"], "q": life["status_sequence"], "ch": life.get("choreography", []), "tr": life.get("simulator_trigger", "")}
    return c

def build(records, payments, note=""):
    cases = list(records) + list(payments); trimmed = False
    if len(cases) > MAX_CASES:
        cases = [r for r in cases if r["tier"] != "full"]; trimmed = True
    data = json.dumps([_case(r) for r in cases], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    meta = {"total": len(records) + len(payments), "shown": len(cases), "trimmed": trimmed, "note": note}
    return (TEMPLATE.replace("__DATA__", data).replace("__LABELS__", json.dumps(describe.LABELS))
            .replace("__META__", json.dumps(meta)).replace("__RAILS__", json.dumps(describe.RAIL)))

def write(out, records, payments, note=""):
    path = f"{out}/explorer.html"
    with open(path, "w", encoding="utf-8") as f: f.write(build(records, payments, note))
    return path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Payments test cases</title>
<style>
:root { --bg:#f6f7f9; --panel:#ffffff; --ink:#1b1f24; --muted:#5c6670; --line:#d9dee4; --accent:#1f5fbf; --accent-ink:#ffffff;
  --pass:#17663a; --pass-bg:#dff3e6; --fail:#9b1c1c; --fail-bg:#fbe4e4; --warn:#7a4b00; --warn-bg:#fdf0cf;
  --hi:#fff3bf; --high:#cfead8; --medium:#fdf0cf; --generic:#e3e6ea; --none:transparent; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#14171b; --panel:#1d2126; --ink:#e7eaee; --muted:#9aa5b1; --line:#343b44; --accent:#7fb0ff; --accent-ink:#10141a;
    --pass:#8fe0ae; --pass-bg:#173a26; --fail:#ffb0b0; --fail-bg:#4a1d1d; --warn:#ffd98a; --warn-bg:#4a3a12;
    --hi:#5a4a10; --high:#1d4a30; --medium:#4a3a12; --generic:#30363d; }
}
* { box-sizing: border-box; }
body { margin:0; font:15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; background:var(--bg); color:var(--ink); }
header { padding:14px 18px 10px; border-bottom:1px solid var(--line); background:var(--panel); }
h1 { font-size:19px; margin:0 0 2px; } h2 { font-size:16px; margin:18px 0 6px; } h3 { font-size:14px; margin:16px 0 6px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }
.sub { color:var(--muted); font-size:13px; }
.tabs { display:flex; gap:6px; margin-top:10px; }
.tabs button { border:1px solid var(--line); background:var(--bg); color:var(--ink); padding:6px 14px; border-radius:6px; font:inherit; cursor:pointer; }
.tabs button[aria-selected="true"] { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
.filters { display:flex; flex-wrap:wrap; gap:8px; padding:10px 18px; border-bottom:1px solid var(--line); background:var(--panel); align-items:end; }
.filters label { display:flex; flex-direction:column; font-size:12px; color:var(--muted); gap:2px; }
.filters select, .filters input[type=search] { font:inherit; padding:5px 7px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); min-width:120px; }
.filters input[type=search] { min-width:220px; }
.filters .chk { flex-direction:row; align-items:center; gap:6px; color:var(--ink); font-size:13px; padding-bottom:5px; }
button.plain { font:inherit; padding:5px 10px; border:1px solid var(--line); border-radius:6px; background:var(--bg); color:var(--ink); cursor:pointer; }
button.plain:hover, .tabs button:hover { border-color:var(--accent); }
main { display:grid; grid-template-columns:minmax(300px, 40%) 1fr; height:calc(100vh - 170px); min-height:420px; }
#list { overflow:auto; border-right:1px solid var(--line); background:var(--panel); }
#detail { overflow:auto; padding:16px 20px 40px; }
.row { display:block; width:100%; text-align:left; border:0; border-bottom:1px solid var(--line); background:transparent; color:inherit; font:inherit; padding:9px 14px; cursor:pointer; }
.row:hover { background:var(--bg); } .row[aria-current="true"] { background:var(--bg); box-shadow:inset 3px 0 0 var(--accent); }
.row .id { font-family:ui-monospace, Menlo, Consolas, monospace; font-size:12px; color:var(--muted); word-break:break-all; }
.badge { display:inline-block; font-size:11px; font-weight:700; padding:1px 7px; border-radius:10px; margin-right:6px; vertical-align:1px; }
.PASS { color:var(--pass); background:var(--pass-bg); } .FAIL { color:var(--fail); background:var(--fail-bg); } .WARN { color:var(--warn); background:var(--warn-bg); }
.more { padding:12px 14px; }
.kv { display:grid; grid-template-columns:max-content 1fr; gap:4px 14px; margin:6px 0; }
.kv dt { color:var(--muted); } .kv dd { margin:0; word-break:break-word; }
table { border-collapse:collapse; width:100%; font-size:14px; } th, td { text-align:left; padding:5px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; font-size:12px; }
td.mono, .mono { font-family:ui-monospace, Menlo, Consolas, monospace; font-size:13px; word-break:break-all; white-space:pre-wrap; }
tr.changed td { background:var(--hi); }
.was { color:var(--pass); } .now { color:var(--fail); font-weight:600; }
.actions { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0 4px; }
pre { background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:10px; overflow:auto; font-size:12px; max-height:420px; }
details { margin-top:12px; } summary { cursor:pointer; color:var(--accent); }
.empty { color:var(--muted); padding:30px 18px; }
#coverage { padding:14px 18px 40px; display:none; }
#coverage table { width:auto; font-size:13px; } #coverage td.cell { cursor:pointer; text-align:center; min-width:92px; }
.c-high { background:var(--high); } .c-medium { background:var(--medium); } .c-generic { background:var(--generic); }
.legend span { display:inline-block; padding:2px 8px; border-radius:4px; margin-right:8px; font-size:12px; }
.toast { position:fixed; bottom:16px; left:50%; transform:translateX(-50%); background:var(--ink); color:var(--bg); padding:8px 14px; border-radius:6px; font-size:13px; opacity:0; transition:opacity .2s; pointer-events:none; }
.toast.on { opacity:.95; }
@media (max-width: 800px) { main { grid-template-columns:1fr; height:auto; } #list { max-height:45vh; border-right:0; border-bottom:1px solid var(--line); } .filters input[type=search] { min-width:150px; } }
</style>
</head>
<body>
<header>
  <h1>Payments test cases</h1>
  <div class="sub" id="meta"></div>
  <div class="tabs" role="tablist">
    <button role="tab" id="tab-cases" aria-selected="true">Cases</button>
    <button role="tab" id="tab-cov" aria-selected="false">Coverage by country</button>
  </div>
</header>
<div class="filters" id="filters">
  <label>Search<input type="search" id="q" placeholder="country, field, scenario, ID"></label>
  <label>Country<select id="f-c"></select></label>
  <label>Rail<select id="f-r"></select></label>
  <label>Expected<select id="f-e"></select></label>
  <label>Area<select id="f-a"></select></label>
  <label>Data set<select id="f-k"><option value="">All</option><option value="b">Beneficiary cases</option><option value="p">Payment cases</option></select></label>
  <label>Tier<select id="f-t"><option value="">All</option><option value="smoke">Smoke only</option><option value="standard">Smoke + standard</option></select></label>
  <label class="chk"><input type="checkbox" id="f-u"> Unconfirmed policy only</label>
  <button class="plain" id="reset">Reset</button>
  <span class="sub" id="count"></span>
</div>
<main id="cases">
  <div id="list" aria-label="Test cases"></div>
  <div id="detail"><p class="empty">Pick a case on the left. Every case says in plain words what it tests, what was changed from a valid case, and how to check the result.</p></div>
</main>
<section id="coverage"></section>
<div class="toast" id="toast" role="status"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
var CASES = JSON.parse(document.getElementById("data").textContent);
var LABELS = __LABELS__, META = __META__, RAILS = __RAILS__;
var AREA = {account_and_agent:"Account and bank", party:"Name and address", identification:"Identification", card:"Card number", wallet:"Wallet number",
  alias:"Alias (Pix, UPI ...)", name_match:"Name check", screening:"Sanctions screening", payment:"Payment details", corridor:"Corridor rules",
  cross_boundary:"Cross-field combinations", header:"Message header", lifecycle:"After acceptance"};
var STAGE = {schema:"Format check (schema)", business_validation:"Business validation", policy:"Platform policy", name_check:"Name check", screening:"Sanctions screening"};
var $ = function (id) { return document.getElementById(id); };
function el(tag, attrs, kids) {
  var e = document.createElement(tag), k;
  for (k in (attrs || {})) { if (k === "text") e.textContent = attrs[k]; else if (k === "cls") e.className = attrs[k]; else e.setAttribute(k, attrs[k]); }
  (kids || []).forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
  return e;
}
function label(path) { for (var i = 0; i < LABELS.length; i++) if (path.indexOf(LABELS[i][0]) >= 0) return LABELS[i][1]; return path.split("/").pop(); }
function flatten(d, pre, out) {
  out = out || {}; pre = pre || "";
  Object.keys(d).forEach(function (k) {
    var v = d[k], p = pre + k;
    if (Array.isArray(v)) out[p] = v.join(" | ");
    else if (v && typeof v === "object") {
      var ks = Object.keys(v);
      if (ks.length === 1 && (ks[0] === "Cd" || ks[0] === "Prtry")) out[p] = v[ks[0]]; else flatten(v, p + "/", out);
    } else out[p] = v;
  });
  return out;
}
function values(c) {
  var view = {}; if (c.j.payment) flatten(c.j.payment, "", view); flatten(c.j.beneficiary, "", view);
  var seen = {}; return Object.keys(view).map(function (k) {
    var l = label(k); seen[l] = (seen[l] || 0) + 1; return [seen[l] === 1 ? l : l + " " + seen[l], view[k], k];
  });
}
function show(v) { return v === null || v === undefined ? "(not present)" : v === "" ? "(empty)" : String(v); }
function toast(t) { var x = $("toast"); x.textContent = t; x.className = "toast on"; setTimeout(function () { x.className = "toast"; }, 1400); }
function copy(text, what) {
  function done() { toast(what + " copied"); }
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
  function fallback() { var t = el("textarea"); t.value = text; document.body.appendChild(t); t.select(); try { document.execCommand("copy"); done(); } catch (e) { toast("Copy failed"); } t.remove(); }
}
function options(sel, pairs, all) {
  sel.textContent = ""; sel.appendChild(el("option", {value:"", text: all}));
  pairs.forEach(function (p) { sel.appendChild(el("option", {value:p[0], text:p[1]})); });
}
function uniq(key, name) {
  var m = {}; CASES.forEach(function (c) { m[c[key]] = name ? name(c) : c[key]; });
  return Object.keys(m).map(function (k) { return [k, m[k]]; }).sort(function (a, b) { return a[1] < b[1] ? -1 : 1; });
}
options($("f-c"), uniq("c", function (c) { return c.n + " (" + c.c + ")"; }), "All countries");
options($("f-r"), uniq("r", function (c) { return RAILS[c.r]; }), "All rails");
options($("f-e"), [["PASS","Accepted (PASS)"],["FAIL","Rejected (FAIL)"],["WARN","Warning (WARN)"]], "Any result");
options($("f-a"), uniq("a", function (c) { return AREA[c.a] || c.a; }), "All areas");
$("meta").textContent = META.shown.toLocaleString() + " cases in this page" + (META.trimmed ? " (the smoke and standard tiers of " + META.total.toLocaleString() + "; the rest are in the JSON files)" : "") + (META.note ? ". " + META.note : ".");
var shown = [], limit = 300, current = null;
function match(c) {
  var q = $("q").value.trim().toLowerCase(), t = $("f-t").value;
  if ($("f-c").value && c.c !== $("f-c").value) return false;
  if ($("f-r").value && c.r !== $("f-r").value) return false;
  if ($("f-e").value && c.e !== $("f-e").value) return false;
  if ($("f-a").value && c.a !== $("f-a").value) return false;
  if ($("f-k").value && c.k !== $("f-k").value) return false;
  if (t === "smoke" && c.t !== "smoke") return false;
  if (t === "standard" && c.t === "full") return false;
  if ($("f-u").checked && !(c.pol && !c.pol[1])) return false;
  if (q) { var hay = (c.id + " " + c.s + " " + c.n + " " + c.sc + " " + c.code).toLowerCase(); return q.split(/\s+/).every(function (w) { return hay.indexOf(w) >= 0; }); }
  return true;
}
function renderList() {
  shown = CASES.filter(match); var box = $("list"); box.textContent = "";
  $("count").textContent = shown.length.toLocaleString() + " match";
  if (!shown.length) { box.appendChild(el("p", {cls:"empty", text:"No case matches these filters."})); return; }
  shown.slice(0, limit).forEach(function (c) {
    var b = el("button", {cls:"row", type:"button"}, [el("span", {cls:"badge " + c.e, text:c.e}), el("span", {text:c.s}), el("div", {cls:"id", text:c.id})]);
    if (current && current.id === c.id) b.setAttribute("aria-current", "true");
    b.addEventListener("click", function () { current = c; renderList(); renderDetail(c); });
    box.appendChild(b);
  });
  if (shown.length > limit) {
    var m = el("button", {cls:"plain", type:"button", text:"Show " + Math.min(300, shown.length - limit) + " more"});
    m.addEventListener("click", function () { limit += 300; renderList(); });
    box.appendChild(el("div", {cls:"more"}, [m]));
  }
}
function renderDetail(c) {
  var d = $("detail"); d.textContent = "";
  d.appendChild(el("h2", {}, [el("span", {cls:"badge " + c.e, text:c.e}), c.s]));
  var kv = el("dl", {cls:"kv"});
  function row(k, v) { if (v) { kv.appendChild(el("dt", {text:k})); kv.appendChild(el("dd", {text:v})); } }
  row("Test ID", c.id); row("Destination", c.n + " (" + c.c + "), " + RAILS[c.r]); row("Corridor", c.cor);
  row("Expected", c.e === "PASS" ? "Accepted" : c.e === "WARN" ? "Warning or alert" : "Rejected" + (c.code ? " with " + c.code + " " + c.cn : ""));
  row("Caught at", STAGE[c.st] || ""); row("Rule comes from", c.rb + (c.pol ? " (rule " + c.pol[0] + (c.pol[1] ? ", confirmed)" : ", not yet confirmed)") : ""));
  row("Area", AREA[c.a] || c.a); row("Confidence in the format rules", c.cf); row("Tier", c.t);
  d.appendChild(kv);
  d.appendChild(el("h3", {text:"How to verify"})); d.appendChild(el("p", {text:c.h}));
  if (c.no) { d.appendChild(el("h3", {text:"Notes"})); d.appendChild(el("p", {text:c.no})); }
  if (c.br) { d.appendChild(el("h3", {text:"Where the bank comes from"})); d.appendChild(el("p", {text:c.br})); }
  var changed = {};
  if (c.m && c.m.length) {
    d.appendChild(el("h3", {text:"What was changed from a valid case"}));
    var t = el("table", {}, [el("tr", {}, [el("th", {text:"Field"}), el("th", {text:"Valid"}), el("th", {text:"This case"})])]);
    c.m.forEach(function (m) {
      changed[m.field] = 1;
      t.appendChild(el("tr", {}, [el("td", {}, [m.label, el("div", {cls:"sub mono", text: m.field === "..." ? "" : m.field})]),
        el("td", {cls:"mono was", text: m.field === "..." ? "" : show(m.valid)}), el("td", {cls:"mono now", text: m.field === "..." ? "" : show(m.mutated)})]));
    });
    d.appendChild(t);
  }
  var vals = values(c);
  var act = el("div", {cls:"actions"});
  function btn(text, fn) { var b = el("button", {cls:"plain", type:"button", text:text}); b.addEventListener("click", fn); act.appendChild(b); }
  btn("Copy form values", function () { copy(vals.map(function (v) { return v[0] + ": " + v[1]; }).join("\n"), "Form values"); });
  btn("Copy JSON", function () { copy(JSON.stringify(c.j, null, 2), "JSON"); });
  btn("Copy test ID", function () { copy(c.id, "Test ID"); });
  d.appendChild(el("h3", {text:"Values"})); d.appendChild(act);
  var vt = el("table", {}, [el("tr", {}, [el("th", {text:"Field"}), el("th", {text:"Value"})])]);
  vals.forEach(function (v) { vt.appendChild(el("tr", changed[v[2]] ? {cls:"changed"} : {}, [el("td", {text:v[0]}), el("td", {cls:"mono", text:show(v[1])})])); });
  d.appendChild(vt);
  if (c.lf) {
    d.appendChild(el("h3", {text:"What happens after submission"}));
    d.appendChild(el("p", {text:"Outcome: " + c.lf.o.replace(/_/g, " ").toLowerCase() + ". Statuses the payer sees: " + c.lf.q.join(", ") + "." + (c.lf.tr ? " Stub token: " + c.lf.tr + "." : "")}));
    var ct = el("table", {}, [el("tr", {}, [el("th", {text:"#"}), el("th", {text:"From"}), el("th", {text:"To"}), el("th", {text:"Message"}), el("th", {text:"Status / reason"}), el("th", {text:"Sent by a stub"})])]);
    c.lf.ch.forEach(function (s) { ct.appendChild(el("tr", {}, [el("td", {text:s.step}), el("td", {text:s.from}), el("td", {text:s.to}), el("td", {text:s.message}),
      el("td", {text:[s.status, s.reason_code].filter(Boolean).join(" ")}), el("td", {text:s.mock ? "yes" : ""})])); });
    d.appendChild(ct);
  }
  d.appendChild(el("details", {}, [el("summary", {text:"ISO 20022 JSON"}), el("pre", {text:JSON.stringify(c.j, null, 2)})]));
  d.scrollTop = 0;
}
function renderCoverage() {
  var by = {}, rails = Object.keys(RAILS);
  CASES.forEach(function (c) {
    var x = by[c.c] || (by[c.c] = {n:c.n, r:{}, u:0}), y = x.r[c.r] || (x.r[c.r] = {p:0, f:0, w:0, cf:""});
    y[c.e === "PASS" ? "p" : c.e === "FAIL" ? "f" : "w"]++; if (c.k === "b" && c.cf && !y.cf) y.cf = c.cf;
    if (c.pol && !c.pol[1]) x.u++;
  });
  var box = $("coverage"); box.textContent = "";
  box.appendChild(el("p", {cls:"legend"}, ["How precisely the account and bank format rules are known: ",
    el("span", {cls:"c-high", text:"high: official format or checksum"}), el("span", {cls:"c-medium", text:"medium: documented format"}),
    el("span", {cls:"c-generic", text:"generic: BIC and free-format account"})]));
  box.appendChild(el("p", {cls:"sub", text:"Each cell shows accepted / rejected / warning cases in this page. Click a cell to list them."}));
  var t = el("table", {}, [el("tr", {}, [el("th", {text:"Country"})].concat(rails.map(function (r) { return el("th", {text:RAILS[r]}); })).concat([el("th", {text:"Cases resting on unconfirmed policy"})]))]);
  Object.keys(by).sort(function (a, b) { return by[a].n < by[b].n ? -1 : 1; }).forEach(function (cc) {
    var tr = el("tr", {}, [el("td", {text:by[cc].n + " (" + cc + ")"})]);
    rails.forEach(function (r) {
      var y = by[cc].r[r];
      var td = el("td", {cls:"cell" + (y && y.cf ? " c-" + y.cf : ""), text: y ? y.p + " / " + y.f + " / " + y.w : "-"});
      if (y) td.addEventListener("click", function () { resetFilters(); $("f-c").value = cc; $("f-r").value = r; tab(true); renderList(); });
      tr.appendChild(td);
    });
    tr.appendChild(el("td", {text: by[cc].u || ""})); t.appendChild(tr);
  });
  box.appendChild(t);
}
function resetFilters() { ["q","f-c","f-r","f-e","f-a","f-k","f-t"].forEach(function (i) { $(i).value = ""; }); $("f-u").checked = false; limit = 300; }
function tab(cases) {
  $("cases").style.display = cases ? "" : "none"; $("filters").style.display = cases ? "" : "none"; $("coverage").style.display = cases ? "none" : "block";
  $("tab-cases").setAttribute("aria-selected", cases ? "true" : "false"); $("tab-cov").setAttribute("aria-selected", cases ? "false" : "true");
  if (!cases && !$("coverage").firstChild) renderCoverage();
}
["q","f-c","f-r","f-e","f-a","f-k","f-t","f-u"].forEach(function (i) { $(i).addEventListener("input", function () { limit = 300; renderList(); }); });
$("reset").addEventListener("click", function () { resetFilters(); renderList(); });
$("tab-cases").addEventListener("click", function () { tab(true); }); $("tab-cov").addEventListener("click", function () { tab(false); });
renderList();
</script>
</body>
</html>
"""
