// Modal "Arquivos": lista as planilhas originais de uma base, com botão de baixar.
(function () {
  if (!document.getElementById("files-dialog")) return;
  let title, list, icons;  // procurados a cada abertura: a tela pode ter sido trocada sem recarregar (v2.js)

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  const icon = (name) => icons.querySelector(`[data-icon=${name}] svg`).cloneNode(true);

  function formatSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
    return (bytes / 1024 / 1024).toFixed(1).replace(".", ",") + " MB";
  }

  function render(data) {
    title.textContent = data.base;
    list.replaceChildren();
    if (!data.files.length) {
      list.append(el("li", "file-empty", "Nenhuma planilha guardada. As importações feitas antes desta função não guardaram o arquivo original."));
      return;
    }
    for (const file of data.files) {
      const item = el("li", "file-item");
      const info = el("div", "file-info");
      info.append(el("strong", "", file.name));
      const meta = [file.date, file.by && "por " + file.by, file.imported.toLocaleString("pt-BR") + " contatos novos de " +
        file.total_rows.toLocaleString("pt-BR") + " linhas", formatSize(file.size)].filter(Boolean).join(" · ");
      info.append(el("span", "muted", meta));
      const download = el("a", "btn btn-sm");
      download.href = file.url;
      download.append(icon("download"), document.createTextNode("Baixar"));
      const fileIcon = el("span", "file-icon");
      fileIcon.append(icon("file"));
      item.append(fileIcon, info, download);
      list.append(item);
    }
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-files-url]");
    if (!button) return;
    event.preventDefault();
    const dialog = document.getElementById("files-dialog");
    title = document.getElementById("files-title");
    list = document.getElementById("files-list");
    icons = document.getElementById("file-icons").content;
    title.textContent = "Carregando…";
    list.replaceChildren();
    dialog.showModal();
    try {
      const response = await fetch(button.dataset.filesUrl, { headers: { Accept: "application/json" } });
      if (!response.ok) throw new Error(response.status);
      render(await response.json());
    } catch (err) {
      title.textContent = "Não foi possível carregar os arquivos.";
    }
  });

})();
