// Metas, visão do dia: trocar o dia atualiza só o conteúdo (com animação), sem recarregar a página.
(function () {
  function load(url) {
    const card = document.querySelector("[data-day-card]");
    if (!card) { location.href = url; return; }
    const target = new URL(url, location.href);
    const partial = new URL(card.dataset.url, location.href);
    partial.search = target.search;
    card.classList.add("is-loading");
    fetch(partial, { credentials: "same-origin" })
      .then((r) => { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then((html) => {
        const box = document.createElement("div");
        box.innerHTML = html.trim();
        const fresh = box.querySelector("[data-day-card]");
        if (!fresh) throw new Error("conteúdo");
        card.replaceWith(fresh);  // cards e colunas entram de novo com a animação
        if (window.stackTables) window.stackTables(fresh);
        const meta = fresh.querySelector("[data-day-meta]");
        if (meta) {
          const input = document.querySelector("[data-day-input]");
          if (input) input.value = meta.dataset.day;
          const prev = document.querySelector("[data-day-prev]");
          const next = document.querySelector("[data-day-next]");
          if (prev) prev.href = meta.dataset.prev;
          if (next) { next.hidden = !meta.dataset.next; next.href = meta.dataset.next || "#"; }
        }
        history.replaceState(null, "", target.pathname + target.search);
      })
      .catch(() => { location.href = target.href; });  // se der errado, recarrega do jeito normal
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-day-link]");
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey || link.hidden) return;
    event.preventDefault();
    load(link.href);
  }, true);  // antes dos outros cliques (a barra de carregamento de página não deve aparecer)
  document.addEventListener("change", (event) => {
    const input = event.target.closest("[data-day-input]");
    if (!input || !input.value) return;
    const form = input.form;
    load(form.action + "?" + new URLSearchParams(new FormData(form)).toString());
  });
})();

// Visão do dia: clicar no número de um SDR mostra só os negócios dele na lista "Negócios do dia"
document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-deal-filter]");
  if (!link) return;
  const owner = link.dataset.dealFilter;
  const rows = document.querySelectorAll("[data-deal-owner]");
  rows.forEach((row) => { row.hidden = owner !== "" && row.dataset.dealOwner !== owner; });
  const label = document.querySelector("[data-deal-filter-label]");
  if (label) {
    const name = owner ? link.closest("tr").querySelector("td").textContent.trim() : "todos os SDRs";
    label.textContent = name;
  }
});
