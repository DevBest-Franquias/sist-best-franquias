// Tela "Ligações": filtros automáticos e dica (tooltip) ao passar o mouse nos gráficos.
(function () {
  // Ao refiltrar, a página volta para onde estava (e não para o topo)
  const SCROLL_KEY = "filtro-scroll:" + location.pathname;
  function keepScroll() {
    try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify({ y: window.scrollY, at: Date.now() })); } catch (e) { /* sem storage */ }
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "null");
    sessionStorage.removeItem(SCROLL_KEY);
    if (saved && Date.now() - saved.at < 30000) {
      if ("scrollRestoration" in history) history.scrollRestoration = "manual";
      const go = () => window.scrollTo(0, saved.y);
      go();
      window.addEventListener("load", go, { once: true });
    }
  } catch (e) { /* sem storage */ }
  document.addEventListener("click", (event) => { if (event.target.closest("[data-keep-scroll]")) keepScroll(); });

  // Painel de filtros: fixo à direita em tela larga; em tela menor abre pelo botão "Filtros"
  const dock = document.querySelector("[data-filter-dock]");
  const toggle = document.querySelector("[data-filter-toggle]");
  if (dock && toggle) {
    document.body.classList.add("has-filter-dock");
    const setOpen = (open) => { dock.classList.toggle("is-open", open); toggle.setAttribute("aria-expanded", open); };
    toggle.addEventListener("click", () => setOpen(!dock.classList.contains("is-open")));
    dock.querySelector("[data-filter-close]").addEventListener("click", () => setOpen(false));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") setOpen(false); });
    document.addEventListener("click", (event) => {
      if (dock.classList.contains("is-open") && !dock.contains(event.target) && !toggle.contains(event.target)) setOpen(false);
    });
  }

  const form = document.querySelector("form[data-calls-filter]");
  if (form) {
    form.addEventListener("submit", keepScroll);
    // "Um dia" e "Período" mostram as datas; as datas dos outros modos não vão na URL
    const pickers = form.querySelectorAll("[data-period-show]");
    function sync() {
      const mode = (form.querySelector("input[name=periodo]:checked") || {}).value;
      pickers.forEach((el) => {
        el.hidden = el.dataset.periodShow !== mode;
        el.querySelectorAll("input").forEach((input) => { input.disabled = el.hidden; });
      });
      return mode;
    }
    form.addEventListener("change", (event) => {
      const target = event.target;
      if (target.name === "periodo") {
        const mode = sync();
        if (mode === "custom" || mode === "dia") return;  // escolhe a data antes de filtrar
      }
      keepScroll();
      form.submit();
    });
    document.addEventListener("click", (event) => {
      form.querySelectorAll("details.multiselect[open]").forEach((d) => { if (!d.contains(event.target)) d.open = false; });
    });
  }

  const tip = document.querySelector(".chart-tooltip");
  if (!tip) return;
  function show(target) {
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    const box = target.getBoundingClientRect();
    const width = tip.offsetWidth;
    let left = box.left + box.width / 2 - width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
    tip.style.left = left + "px";
    tip.style.top = Math.max(8, box.top - tip.offsetHeight - 8) + "px";
  }
  document.addEventListener("mouseover", (event) => {
    const target = event.target.closest("[data-tip]");
    if (target) show(target); else tip.hidden = true;
  });
  document.addEventListener("focusin", (event) => {
    const target = event.target.closest("[data-tip]");
    if (target) show(target);
  });
  window.addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });
})();
