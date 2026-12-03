// Munim approval desk: filter entries by decision; approve/reject money actions (kept in this browser only, nothing is sent).
(() => {
  const strings = JSON.parse(document.getElementById("desk-strings").textContent);
  const filters = document.querySelectorAll("[data-filter]");
  filters.forEach((b) => b.addEventListener("click", () => {
    filters.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    document.querySelectorAll(".entry").forEach((e) => {
      e.hidden = b.dataset.filter !== "all" && e.dataset.decision !== b.dataset.filter;
    });
  }));

  const key = (id) => "munim-desk:" + id;
  const show = (li, state) => {
    const out = li.querySelector(".ap-state");
    li.dataset.state = state || "";
    li.querySelectorAll("[data-act=approved],[data-act=rejected]").forEach((b) => { b.hidden = !!state; });
    li.querySelector(".undo").hidden = !state;
    out.hidden = !state;
    out.textContent = state ? strings[state] : "";
  };
  document.querySelectorAll("[data-ap]").forEach((li) => {
    let saved = null;
    try { saved = localStorage.getItem(key(li.dataset.ap)); } catch (_) { /* storage blocked: choices last for this view */ }
    show(li, saved);
    li.addEventListener("click", (ev) => {
      const act = ev.target.closest("button")?.dataset.act;
      if (!act) return;
      const state = act === "undo" ? null : act;
      try { state ? localStorage.setItem(key(li.dataset.ap), state) : localStorage.removeItem(key(li.dataset.ap)); } catch (_) { /* ignore */ }
      show(li, state);
      li.querySelector(state ? ".undo" : "[data-act=approved]").focus();
    });
  });
})();
