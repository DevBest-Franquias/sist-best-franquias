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

  // Painel de filtros: flutua por cima do conteúdo (que fica centralizado). Em tela larga começa aberto
  // e pode ser recolhido (lembrado neste navegador); em tela menor abre pelo botão "Filtros".
  const dock = document.querySelector("[data-filter-dock]");
  const toggle = document.querySelector("[data-filter-toggle]");
  if (dock && toggle) {
    const wide = window.matchMedia("(min-width: 1100px)");
    const KEY = "filtros.recolhido";
    const remember = (value) => { try { localStorage.setItem(KEY, value ? "1" : "0"); } catch (e) { /* sem storage */ } };
    const collapsed = () => { try { return localStorage.getItem(KEY) === "1"; } catch (e) { return false; } };
    const setOpen = (open, save) => {
      dock.classList.toggle("is-open", open);
      document.body.classList.toggle("filter-dock-open", open);
      toggle.setAttribute("aria-expanded", open);
      if (save && wide.matches) remember(!open);
    };
    setOpen(wide.matches && !collapsed(), false);
    wide.addEventListener("change", () => setOpen(wide.matches && !collapsed(), false));
    toggle.addEventListener("click", () => setOpen(!dock.classList.contains("is-open"), true));
    dock.querySelector("[data-filter-close]").addEventListener("click", () => setOpen(false, true));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !wide.matches) setOpen(false, false); });
    document.addEventListener("click", (event) => {
      if (!wide.matches && dock.classList.contains("is-open") && !dock.contains(event.target)
          && !toggle.contains(event.target)) setOpen(false, false);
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

  if (!document.querySelector(".chart-tooltip")) return;
  const tipBox = () => document.querySelector(".chart-tooltip");  // a tela pode ter sido trocada sem recarregar (v2.js)
  function show(target) {
    const tip = tipBox();
    if (!tip) return;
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
    if (target) show(target); else if (tipBox()) tipBox().hidden = true;
  });
  document.addEventListener("focusin", (event) => {
    const target = event.target.closest("[data-tip]");
    if (target) show(target);
  });
  window.addEventListener("scroll", () => { if (tipBox()) tipBox().hidden = true; }, { passive: true });
})();
