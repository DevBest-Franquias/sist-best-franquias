// Tabelas no celular: cada célula recebe o nome da coluna (data-label) e a linha vira um cartão,
// sem rolagem lateral (ver .table.is-stacked no style.css).
window.stackTables = function (root) {
  (root || document).querySelectorAll("table.table:not([data-no-stack])").forEach((table) => {
    const heads = [...table.querySelectorAll("thead th")];
    if (!heads.length) return;
    const labels = [];
    heads.forEach((th) => {
      const text = th.textContent.replace(/\s+/g, " ").trim();
      for (let i = 0; i < (th.colSpan || 1); i++) labels.push(i === 0 ? text : "");
    });
    table.querySelectorAll("tbody tr").forEach((tr) => {
      let column = 0;
      [...tr.children].forEach((td) => {
        if (td.colSpan > 1 && td.colSpan >= labels.length) { column += td.colSpan; return; }  // linha "nenhum resultado"
        if (!td.hasAttribute("data-label")) td.setAttribute("data-label", labels[column] || "");
        column += td.colSpan || 1;
      });
    });
    table.classList.add("is-stacked");
  });
};
window.stackTables();
