// Sino do menu: abre um dropdown com as notificações novas; depois de vistas, elas somem.
(function () {
  const bell = document.querySelector("details[data-bell]");
  if (!bell) return;
  const body = bell.querySelector("[data-bell-body]");
  const csrf = document.querySelector("meta[name=csrf-token]");

  function render(items) {
    body.textContent = "";
    if (!items.length) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = "Nada novo por aqui.";
      body.appendChild(p);
      return;
    }
    items.forEach((a) => {
      const item = document.createElement(a.link ? "a" : "div");
      item.className = "bell-item bell-" + a.level + (a.read ? " is-read" : "");
      if (a.link) item.href = a.link;
      const title = document.createElement("strong");
      title.textContent = a.title;
      const detail = document.createElement("span");
      detail.textContent = a.detail || "";
      item.append(title, detail);
      body.appendChild(item);
    });
  }

  function show(items) {
    render(items);
    const keys = items.filter((a) => !a.read).map((a) => a.key);
    const badge = bell.querySelector("[data-bell-count]");
    if (badge) badge.remove();
    if (!keys.length) return;
    fetch(bell.dataset.seenUrl, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf ? csrf.content : "" },
      body: JSON.stringify({ keys }),
    });
  }

  bell.addEventListener("toggle", () => {
    if (!bell.open) return;
    if (!bell.dataset.url) {  // nova versão: a lista já veio com a tela (v2.js mantém atualizada)
      const items = JSON.parse(bell.dataset.notices || "[]");
      show(items);
      bell.dataset.notices = JSON.stringify(items.map((a) => ({ ...a, read: true })));
      return;
    }
    fetch(bell.dataset.url, { credentials: "same-origin" }).then((r) => r.json()).then((data) => show(data.alerts))
      .catch(() => { body.innerHTML = '<p class="muted">Não deu para carregar agora.</p>'; });
  });
  document.addEventListener("click", (event) => { if (bell.open && !bell.contains(event.target)) bell.open = false; });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") bell.open = false; });
})();
