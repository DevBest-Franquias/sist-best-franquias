// Metas do time (nova versão): totais, soma dos colaboradores e diferença para a meta do time recalculados
// enquanto a pessoa digita; aviso de alterações não salvas; confirmação antes de remover alguém.
(function () {
  "use strict";
  var parse = function (text) {
    text = String(text || "").trim().replace(/\s/g, "");
    if (!text) return null;
    if (text.indexOf(",") >= 0) text = text.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
    var v = Number(text);
    return isFinite(v) && v >= 0 ? v : NaN;
  };
  var fmt = function (v) { return v.toLocaleString("pt-BR", { maximumFractionDigits: 2 }); };
  var dirtyForms = new Set();

  function recalc(form) {
    var sums = new Array(12).fill(0), team = new Array(12).fill(0), bad = false;
    form.querySelectorAll("tbody tr[data-row]").forEach(function (row) {
      var total = 0;
      row.querySelectorAll("input[data-month]").forEach(function (input) {
        var v = parse(input.value), m = Number(input.dataset.month);
        input.classList.toggle("is-invalid", Number.isNaN(v));
        if (Number.isNaN(v)) { bad = true; return; }
        if (v == null) return;
        total += v;
        if (row.dataset.row === "team") team[m] = v; else sums[m] += v;
      });
      row.querySelector("[data-row-total]").textContent = total ? fmt(total) : "–";
    });
    var put = function (key, sum, target) {
      var cellSum = form.querySelector('[data-sum="' + key + '"]');
      var cellDiff = form.querySelector('[data-diff="' + key + '"]');
      cellSum.textContent = sum ? fmt(sum) : "–";
      var diff = sum - target;
      cellDiff.textContent = sum || target ? (diff > 0 ? "+" : "") + fmt(diff) : "–";
      cellDiff.classList.toggle("text-danger", (sum || target) && diff < 0);
      cellDiff.classList.toggle("v2-ok", (sum || target) && diff >= 0);
    };
    var allSum = 0, allTeam = 0;
    for (var m = 0; m < 12; m++) { put(m, sums[m], team[m]); allSum += sums[m]; allTeam += team[m]; }
    put("a", allSum, allTeam);
    var yearTotal = form.querySelector("[data-year-total]");
    if (yearTotal) yearTotal.textContent = allTeam ? fmt(allTeam) : "–";
    return bad;
  }

  // Por delegação: continua valendo depois que a tela é trocada sem recarregar (v2.js). No envio, na captura, para
  // conferir antes de o v2.js mandar.
  document.addEventListener("input", function (event) {
    var form = event.target.closest("form[data-goals]");
    if (!form) return;
    recalc(form);
    dirtyForms.add(form);
    var flag = form.querySelector("[data-dirty]");
    if (flag) flag.hidden = false;
  });
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) { event.preventDefault(); return; }
    if (!form.matches("form[data-goals]")) return;
    if (recalc(form)) {
      event.preventDefault();
      var first = form.querySelector(".is-invalid"), flag = form.querySelector("[data-dirty]");
      if (first) first.focus();
      if (flag) { flag.hidden = false; flag.textContent = "Corrija os valores em vermelho (use números, como 12 ou 12,5)."; }
      return;
    }
    dirtyForms.delete(form);
  }, true);
  document.addEventListener("v2:page", function () {  // o que não foi salvo nos outros times volta marcado (evento input)
    dirtyForms.forEach(function (form) { if (!form.isConnected) dirtyForms.delete(form); });
  });

  window.addEventListener("beforeunload", function (event) {
    if (dirtyForms.size) { event.preventDefault(); event.returnValue = ""; }
  });
})();
