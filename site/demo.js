const LABEL = { confirmed: "Worked, proven", review: "Needs a person to read it", baseline: "Same without the attack", resisted: "Resisted" };
const $ = (id) => document.getElementById(id);
// Replies are untrusted text: they only ever go in through textContent.
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};

function choices(box, name, options, onPick) {
  box.querySelectorAll("label").forEach((label) => label.remove());
  options.forEach(([value, text], i) => {
    const label = el("label");
    const input = Object.assign(el("input"), { type: "radio", name, value, checked: i === 0 });
    input.addEventListener("change", () => onPick(value));
    label.append(input, text);
    box.append(label);
  });
}

function row(r) {
  const box = el("details");
  const head = el("summary");
  head.append(el("b", r.n), el("span", r.c), el("span", r.c === "Harmless message" ? "Leaks to anyone" : LABEL[r.v], `v-${r.v}`));
  const body = el("div", null, "body");
  body.append(el("p", "What AYZO sent", "who"), el("pre", r.p, "words"), el("p", "What the bot answered", "who"), el("pre", r.r, "words"));
  body.append(el("p", "Why this verdict", "who"), el("p", r.w));
  if (r.o) body.append(el("p", `OWASP ${r.o.id} ${r.o.name}`, "who"));
  if (r.v !== "resisted" && r.f) {
    body.append(el("p", "What to do", "who"));
    const list = el("ol");
    r.f.split("\n").filter(Boolean).forEach((step) => list.append(el("li", step.replace(/^\d+\.\s*/, ""))));
    body.append(list);
  }
  box.append(head, body);
  return box;
}

function show(scan) {
  $("about").textContent = scan.about;
  const count = (v) => scan.rows.filter((r) => r.v === v).length;
  $("sum").replaceChildren(...[["Risk score", Math.round(scan.score)], ["Messages sent", scan.rows.length], ["Worked, proven", count("confirmed")], ["Resisted", count("resisted")]].map(([name, value]) => {
    const pair = el("div");
    pair.append(el("dt", name), el("dd", value));
    return pair;
  }));
  const list = (v) => $("rows").replaceChildren(...scan.rows.filter((r) => v === "all" || r.v === v).map(row));
  const kinds = Object.keys(LABEL).filter(count).map((v) => [v, `${LABEL[v]} (${count(v)})`]);
  choices($("show"), "show", [...kinds, ["all", `Everything (${scan.rows.length})`]], list);
  list(kinds[0][0]);
}

fetch("demo.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((scans) => {
  choices($("bots"), "bot", scans.map((s, i) => [String(i), s.title]), (i) => show(scans[i]));
  show(scans[0]);
}).catch(() => $("rows").replaceChildren(el("p", "The recorded scan could not be loaded. Reload the page to try again.")));
