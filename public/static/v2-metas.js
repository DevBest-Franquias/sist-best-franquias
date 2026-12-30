// Metas e KPI’s: na grade do ano, totais, soma dos colaboradores e diferença para a meta da área enquanto a pessoa digita e
// o aviso de alterações não salvas; na janela Nova meta, os campos da área escolhida e a divisão entre os colaboradores.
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
      var total = 0, count = 0;
      row.querySelectorAll("input[data-month]").forEach(function (input) {
        var v = parse(input.value), m = Number(input.dataset.month);
        input.classList.toggle("is-invalid", Number.isNaN(v));
        if (Number.isNaN(v)) { bad = true; return; }
        if (v == null) return;
        total += v; count += 1;
        if (row.dataset.row === "team") team[m] = v; else sums[m] += v;
      });
      row.querySelector("[data-row-total]").textContent = !count ? "–" : fmt(form.hasAttribute("data-mean") ? total / count : total);
    });
    if (!form.querySelector("tfoot")) return bad;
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

  function all() { document.querySelectorAll("form[data-goals]").forEach(recalc); }
  document.addEventListener("v2:page", all);
  all();

  // Nova meta
  function newForm(el) { return el.closest && el.closest("form[data-new-goal]"); }
  function lines(form) {
    return Array.prototype.filter.call(form.querySelectorAll("fieldset [data-goal-one]"), function (i) { return !i.closest("fieldset").disabled; });
  }
  function custom(form) {
    form.querySelectorAll("fieldset[data-goal-part]").forEach(function (part) {
      var box = part.querySelector("[data-goal-custom]"), pick = part.querySelector("[data-goal-ind]");
      if (!box) return;
      box.hidden = pick.value !== "novo";
      box.querySelectorAll("input, select").forEach(function (f) { f.disabled = box.hidden; });
    });
  }
  // o objetivo já existente traz a unidade (que não muda aqui) e a descrição; em Outro objetivo a pessoa escolhe
  function objective(form) {
    var pick = form.querySelector("fieldset:not([disabled]) [data-goal-ind]"), o = pick && pick.selectedOptions[0];
    var unit = form.querySelector("[data-goal-unit]"), note = form.querySelector("[data-goal-note]"), known = !!o && o.dataset.unit !== undefined;
    if (known) unit.value = o.dataset.unit;
    unit.disabled = known;
    form.querySelector("[data-goal-unit-note]").hidden = !known;
    if (!note.value || note.value === note.dataset.filled) note.value = note.dataset.filled = known ? o.dataset.note : "";
    units(form);
  }
  // 2.0.0-alfa.265: Até só mostra do mês de De em diante. As opções saem da lista (o Safari não esconde option).
  function until(form) {
    var from = form.querySelector("[name=de]"), to = form.querySelector("[name=ate]"), chosen = to.value;
    to.textContent = "";
    Array.prototype.forEach.call(from.options, function (o) {
      if (o.value >= from.value) to.add(new Option(o.text, o.value, false, o.value === chosen));
    });
    if (chosen < from.value) to.selectedIndex = 0;
  }
  function units(form) {
    var unit = form.querySelector("[data-goal-unit]").value;
    form.querySelector("[data-goal-split]").textContent = unit === "pct" ? "Repetir para todos" : "Dividir igualmente";
    form.querySelector("[data-goal-total]").placeholder = unit === "pct" ? "Ex.: 100" : unit === "brl" ? "Ex.: 5.000" : "Ex.: 40";
  }
  function sum(form) {
    var note = form.querySelector("[data-goal-sum]"), total = 0, any = false;
    var area = parse(form.querySelector("[data-goal-total]").value);
    lines(form).concat([form.querySelector("[name=meta_outra]")]).forEach(function (i) { var v = parse(i.value); if (v != null && !isNaN(v)) { total += v; any = true; } });
    note.hidden = !any || form.querySelector("[data-goal-unit]").value === "pct";  // porcentagem não se soma
    note.textContent = "Soma dos colaboradores: " + fmt(total) + (area ? " de " + fmt(area) : "");
  }
  document.addEventListener("change", function (event) {
    var form = newForm(event.target);
    if (!form) return;
    if (event.target.matches("[data-goal-area]")) {
      form.querySelectorAll("fieldset[data-goal-part]").forEach(function (part) {
        part.hidden = part.disabled = part.dataset.goalPart !== event.target.value;
      });
    }
    if (event.target.name === "de") until(form);
    custom(form);
    if (event.target.matches("[data-goal-area], [data-goal-ind]")) objective(form); else units(form);
    sum(form);
  });
  function start() { document.querySelectorAll("form[data-new-goal]").forEach(function (form) { until(form); custom(form); objective(form); }); }
  document.addEventListener("v2:modal", start);
  start();
  document.addEventListener("input", function (event) {
    if (event.target.matches("[data-goal-one], [data-goal-total]") && newForm(event.target)) sum(newForm(event.target));
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-goal-split]");
    if (!button) return;
    var form = newForm(button), field = form.querySelector("[data-goal-total]"), total = parse(field.value), list = lines(form);
    if (!total || !list.length) { field.focus(); return; }
    if (form.querySelector("[data-goal-unit]").value === "pct") {  // 100% da área é 100% de cada um
      list.forEach(function (input) { input.value = fmt(total); });
      sum(form);
      return;
    }
    var whole = total % 1 === 0, each = whole ? Math.floor(total / list.length) : Math.round(total / list.length * 100) / 100;
    var rest = whole ? total - each * list.length : 0;  // o que sobra da divisão vai de um em um
    list.forEach(function (input, i) { input.value = fmt(each + (i < rest ? 1 : 0)); });
    sum(form);
  });

  window.addEventListener("beforeunload", function (event) {
    if (dirtyForms.size) { event.preventDefault(); event.returnValue = ""; }
  });
})();
