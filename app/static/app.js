// Modal de histórico do contato (aberto ao clicar no telefone).
(function () {
  const dialog = document.getElementById("history-dialog");
  if (!dialog) return;
  const nameEl = document.getElementById("history-name");
  const subEl = document.getElementById("history-sub");
  const bodyEl = document.getElementById("history-body");

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    Object.assign(node, attrs || {});
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function render(data) {
    nameEl.textContent = data.name;
    const parts = [data.phone];
    if (data.email) parts.push(data.email);
    if (data.other_bases.length) parts.push("Também em: " + data.other_bases.join(", "));
    subEl.textContent = parts.join(" · ");
    bodyEl.replaceChildren();
    for (const channel of data.channels) {
      const col = el("div", { className: "history-col " + channel.key });
      const title = el("h4");
      title.append(el("span", {}, channel.label), el("span", {}, String(channel.total)));
      col.append(title);
      if (!channel.entries.length) {
        col.append(el("p", { className: "muted" }, "Nenhum contato"));
      } else {
        const list = el("ul");
        for (const entry of channel.entries) {
          const li = el("li");
          li.append(el("span", {}, entry.date));
          if (entry.count > 1) li.append(el("span", { className: "muted" }, entry.count + "x"));
          list.append(li);
        }
        col.append(list);
      }
      bodyEl.append(col);
    }
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-history-url]");
    if (!button) return;
    nameEl.textContent = "Carregando…";
    subEl.textContent = "";
    bodyEl.replaceChildren();
    dialog.showModal();
    try {
      const response = await fetch(button.dataset.historyUrl, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(response.status);
      render(await response.json());
    } catch (err) {
      nameEl.textContent = "Não foi possível carregar o histórico.";
    }
  });

  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close(); // clique fora fecha
  });
})();
