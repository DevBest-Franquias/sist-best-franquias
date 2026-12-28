// Modal de histórico do contato (aberto ao clicar no telefone).
(function () {
  if (!document.getElementById("history-dialog")) return;
  let nameEl, subEl, bodyEl, basesEl, iconTemplate;  // procurados a cada abertura: a tela pode ter sido trocada (v2.js)

  function channelIcon(key) {
    const source = iconTemplate && iconTemplate.content.querySelector('[data-channel="' + key + '"] svg');
    return source ? source.cloneNode(true) : document.createTextNode("");
  }

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    Object.assign(node, attrs || {});
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function render(data) {
    nameEl.textContent = data.name;
    subEl.textContent = [data.phone, data.email].filter(Boolean).join(" · ");
    basesEl.replaceChildren();
    if (data.other_bases.length) {
      basesEl.append(el("span", { className: "muted" }, "Também em:"));
      for (const name of data.other_bases) basesEl.append(el("span", { className: "badge" }, name));
    }
    bodyEl.replaceChildren();
    for (const channel of data.channels) {
      const col = el("div", { className: "history-col" });
      const title = el("h4");
      const name = el("span");
      name.append(channelIcon(channel.key), el("span", {}, channel.label));
      title.append(name, el("span", { className: "count" + (channel.total ? "" : " count-zero") }, String(channel.total)));
      col.append(title);
      if (!channel.entries.length) {
        col.append(el("p", { className: "muted" }, "Nenhum contato"));
      } else {
        const list = el("ul");
        for (const entry of channel.entries) {
          const li = el("li");
          li.append(el("span", {}, entry.date));
          if (entry.count > 1) li.append(el("span", { className: "muted" }, entry.count + " contatos"));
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
    const dialog = document.getElementById("history-dialog");
    nameEl = document.getElementById("history-name");
    subEl = document.getElementById("history-sub");
    bodyEl = document.getElementById("history-body");
    basesEl = document.getElementById("history-bases");
    iconTemplate = document.getElementById("channel-icons");
    nameEl.textContent = "Carregando…";
    subEl.textContent = "";
    basesEl.replaceChildren();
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

})();

// Filtros da tabela de contatos: aplicam sozinhos, sem botão "Filtrar".
(function () {
  document.addEventListener("v2:page", setup);
  setup();
  // Fecha a lista ao clicar fora
  document.addEventListener("click", (event) => {
    document.querySelectorAll("form[data-auto-filter] details.multiselect[open]").forEach((details) => {
      if (!details.contains(event.target)) details.open = false;
    });
  });
  function setup() {
  const form = document.querySelector("form[data-auto-filter]");
  if (!form) return;
  const search = form.querySelector("input[name=q]");
  const checkboxes = form.querySelectorAll("input[name=status], input[name=ddd], input[name=prioridade]");
  const menus = Array.from(form.querySelectorAll("details.multiselect"));
  const exclusive = { nao_contatados: "contatados", contatados: "nao_contatados" };

  function submit() {
    // Busca vazia não vai na URL; a página volta para a 1
    if (search && !search.value.trim()) search.disabled = true;
    const open = menus.findIndex((d) => d.open);
    try { sessionStorage.setItem("filters-open", open >= 0 ? String(open) : ""); } catch (e) {}
    if (window.bpRefresh) {  // na nova versão, filtra sem recarregar a página
      const query = new URLSearchParams(new FormData(form)).toString();
      window.bpRefresh(location.pathname + (query ? "?" + query : ""));
    } else form.submit();
  }

  checkboxes.forEach((box) => box.addEventListener("change", () => {
    const other = exclusive[box.value];
    if (box.checked && other) {
      const otherBox = form.querySelector(`input[name=status][value=${other}]`);
      if (otherBox) otherBox.checked = false;
    }
    submit();
  }));

  // Busca: filtra depois que a pessoa para de digitar
  let timer;
  if (search) {
    search.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        try { sessionStorage.setItem("filters-focus-search", "1"); } catch (e) {}
        submit();
      }, 600);
    });
    form.addEventListener("submit", () => clearTimeout(timer));
    // Depois de recarregar, o cursor volta para o fim da busca
    let refocus = false;
    try { refocus = sessionStorage.getItem("filters-focus-search") === "1"; sessionStorage.removeItem("filters-focus-search"); } catch (e) {}
    if (refocus) {
      search.focus();
      const end = search.value.length;
      search.setSelectionRange(end, end);
    }
  }

  // Mantém a lista aberta depois de marcar uma opção
  try {
    const open = sessionStorage.getItem("filters-open");
    if (open && menus[parseInt(open, 10)]) menus[parseInt(open, 10)].open = true;
    sessionStorage.removeItem("filters-open");
  } catch (e) {}
  }
})();

// Volta para a mesma posição da página depois de filtrar, paginar, editar ou excluir
(function () {
  const KEY = "scroll:" + location.pathname;
  try {
    const saved = sessionStorage.getItem(KEY);
    if (saved !== null) {
      sessionStorage.removeItem(KEY);
      history.scrollRestoration = "manual";
      window.scrollTo(0, parseInt(saved, 10) || 0);
    }
  } catch (e) {}
  document.addEventListener("v2:page", () => { try { sessionStorage.removeItem(KEY); } catch (e) {} });
  function remember() { try { sessionStorage.setItem(KEY, String(window.scrollY)); } catch (e) {} }
  document.addEventListener("submit", remember, true);
  document.addEventListener("click", (event) => {
    if (event.target.closest(".pagination a, .multiselect-clear")) remember();
  }, true);
  // Os filtros automáticos chamam form.submit(), que não dispara "submit"
  const original = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () { remember(); return original.call(this); };
})();

// Modal de edição do contato
(function () {
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-edit-contact]");
    const dialog = document.getElementById("edit-contact-dialog");
    if (!button || !dialog) return;
    const form = dialog.querySelector("form");
    form.action = button.dataset.action;
    document.getElementById("edit-contact-title").textContent = button.dataset.name;
    form.full_name.value = button.dataset.name;
    form.phone.value = button.dataset.phone;
    form.email.value = button.dataset.email;
    dialog.showModal();
    form.full_name.focus();
  });
})();

// Enviar leads ao Pipedrive: total por SDR e "mesmo número para todos"
(function () {
  document.addEventListener("v2:page", setup);
  setup();
  function setup() {
  const form = document.querySelector("[data-push-form]");
  if (!form) return;
  const inputs = [...form.querySelectorAll("[data-push-qty]")];
  const total = form.querySelector("[data-push-total]");
  const update = () => {
    const sum = inputs.reduce((n, i) => n + (parseInt(i.value, 10) || 0), 0);
    total.textContent = sum;
    total.classList.toggle("text-danger", sum > 100);
  };
  inputs.forEach((i) => i.addEventListener("input", update));
  form.querySelector("[data-push-fill]").addEventListener("click", () => {
    const each = parseInt(form.querySelector("[data-push-each]").value, 10) || 0;
    inputs.forEach((i) => { i.value = each; });
    update();
  });
  update();
  }
})();
