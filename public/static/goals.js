// Tela Metas: trocar o dia do card "Dia a dia" sem recarregar a página (só o card, com animação).
(function () {
  function load(url) {
    const card = document.querySelector("[data-day-card]");
    if (!card) return;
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
        if (!fresh) throw new Error("card");
        card.replaceWith(fresh);  // o card novo entra com a animação de entrada (barras crescendo)
        if (window.stackTables) window.stackTables(fresh);
        history.replaceState(null, "", target.pathname + target.search + "#dia");
      })
      .catch(() => { location.href = target.href; });  // se der errado, recarrega do jeito normal
  }

  document.addEventListener("click", (event) => {
    const link = event.target.closest("[data-day-card] a.dg-col");
    if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    load(link.href);
  }, true);  // antes dos outros cliques (a barra de carregamento de página não deve aparecer)
  document.addEventListener("change", (event) => {
    const select = event.target.closest("[data-day-select]");
    if (!select) return;
    const form = select.form;
    load(form.action.split("#")[0] + "?" + new URLSearchParams(new FormData(form)).toString());
  });
})();
