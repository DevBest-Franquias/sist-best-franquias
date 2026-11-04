// Tela "Ligações": filtros automáticos e dica (tooltip) ao passar o mouse nos gráficos.
(function () {
  const form = document.querySelector("form[data-calls-filter]");
  if (form) {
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
