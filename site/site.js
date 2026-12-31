// Menu, tabs, the attack replay and copy buttons. Every page reads fine without it.
const all = (selector, from = document) => [...from.querySelectorAll(selector)];

const menu = document.querySelector(".menu");
const setMenu = (open) => {
  menu.setAttribute("aria-expanded", open);
  document.getElementById("nav").classList.toggle("open", open);
};
menu.addEventListener("click", () => setMenu(menu.getAttribute("aria-expanded") !== "true"));
document.getElementById("nav").addEventListener("click", (event) => event.target.closest("a") && setMenu(false));
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || menu.getAttribute("aria-expanded") !== "true") return;
  setMenu(false);
  menu.focus();
});

all("[data-tabs]").forEach((box) => {
  const tabs = all("[role=tab]", box);
  const pick = (tab) => tabs.forEach((t) => {
    t.setAttribute("aria-selected", t === tab);
    t.tabIndex = t === tab ? 0 : -1;
    document.getElementById(t.getAttribute("aria-controls")).hidden = t !== tab;
  });
  tabs.forEach((tab, i) => {
    tab.addEventListener("click", () => pick(tab));
    tab.addEventListener("keydown", (event) => {
      const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[event.key];
      if (to === undefined) return;
      event.preventDefault();
      const next = tabs[(to + tabs.length) % tabs.length];
      pick(next);
      next.focus();
    });
  });
});

const replay = document.querySelector(".replay");
if (replay) {
  const value = (name) => replay.querySelector(`input[name=${name}]:checked`).value;
  const update = () => all(".exchange", replay).forEach((panel) => {
    panel.hidden = panel.dataset.attack !== value("attack") || panel.dataset.bot !== value("bot");
  });
  replay.addEventListener("change", update);
  update(); // the browser may restore an earlier choice on reload
}

all(".code, .doc pre").forEach((box) => {
  const pre = box.matches("pre") ? box : box.querySelector("pre");
  let holder = box;
  if (box === pre) {
    holder = document.createElement("div");
    holder.className = "code";
    pre.replaceWith(holder);
    holder.append(pre);
  }
  const button = Object.assign(document.createElement("button"), { type: "button", className: "copy", textContent: "Copy" });
  button.setAttribute("aria-live", "polite");
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(pre.textContent.trimEnd());
      button.textContent = "Copied";
    } catch {
      button.textContent = "Press Ctrl+C";
      getSelection().selectAllChildren(pre);
    }
    setTimeout(() => { button.textContent = "Copy"; }, 2000);
  });
  holder.append(button);
});
