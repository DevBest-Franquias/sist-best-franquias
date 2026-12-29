// Formulário de qualificação da COF: uma etapa por vez, perguntas que dependem de outra resposta, máscaras e
// rascunho guardado neste aparelho até o envio. A validação de verdade é a do servidor; aqui só a das obrigatórias.
(function () {
  var form = document.querySelector("[data-cp-form]");
  if (!form) return;
  var csrf = document.querySelector('meta[name="csrf-token"]').content;
  var steps = Array.prototype.slice.call(form.querySelectorAll(".cp-step"));
  var total = Number(form.dataset.total);
  var progress = form.querySelector("[data-cp-progress]");
  var bars = progress ? progress.querySelectorAll(".cp-progress-bars span") : [];
  var draftKey = form.dataset.draft;
  var current = 0;

  // A abertura é registrada pelo navegador (não conta pré-visualizações automáticas de links).
  var editor = form.dataset.editor === "1";  // prévia dentro do editor do formulário: nada sai daqui
  if (window.COF_ABERTO) {
    try { fetch(window.COF_ABERTO, {method: "POST", keepalive: true, headers: {"X-CSRFToken": csrf}}); } catch (e) {}
  }

  // --- máscaras ---
  function digits(v) { return (v || "").replace(/\D/g, ""); }
  var masks = {
    cpf: function (v) {
      var d = digits(v).slice(0, 11);
      if (d.length <= 3) return d;
      if (d.length <= 6) return d.slice(0, 3) + "." + d.slice(3);
      if (d.length <= 9) return d.slice(0, 3) + "." + d.slice(3, 6) + "." + d.slice(6);
      return d.slice(0, 3) + "." + d.slice(3, 6) + "." + d.slice(6, 9) + "-" + d.slice(9);
    },
    telefone: function (v) {
      var d = digits(v).slice(0, 11);
      if (d.length <= 2) return d.length ? "(" + d : "";
      if (d.length <= 6) return "(" + d.slice(0, 2) + ") " + d.slice(2);
      if (d.length <= 10) return "(" + d.slice(0, 2) + ") " + d.slice(2, 6) + "-" + d.slice(6);
      return "(" + d.slice(0, 2) + ") " + d.slice(2, 7) + "-" + d.slice(7);
    },
    cep: function (v) { var d = digits(v).slice(0, 8); return d.length > 5 ? d.slice(0, 5) + "-" + d.slice(5) : d; },
    numero: function (v) { return (v || "").replace(/[^\d.,-]/g, ""); }
  };
  form.querySelectorAll("[data-mask]").forEach(function (input) {
    var fn = masks[input.dataset.mask];
    if (input.value) input.value = fn(input.value);
    input.addEventListener("input", function () { input.value = fn(input.value); });
  });

  // --- perguntas condicionais ---
  function answer(name) {
    var checked = form.querySelectorAll('[name="' + name + '"]:checked');
    if (checked.length) return Array.prototype.map.call(checked, function (i) { return i.value; });
    var field = form.querySelector('[name="' + name + '"]');
    return field && field.type !== "radio" && field.type !== "checkbox" && field.value ? [field.value] : [];
  }
  function questionOf(name) {
    var field = form.querySelector('[name="' + name + '"]');
    return field ? field.closest(".cp-q") : null;
  }
  function visible(q, depth) {
    if (!q) return false;
    if (!q.dataset.cond) return true;
    if ((depth || 0) > 50) return false;
    return visible(questionOf(q.dataset.cond), (depth || 0) + 1) && answer(q.dataset.cond).indexOf(q.dataset.condOpcao) >= 0;
  }
  function applyConditions() {
    form.querySelectorAll(".cp-q[data-cond]").forEach(function (q) { q.hidden = !visible(q); });
  }

  // --- rascunho neste aparelho ---
  function saveDraft() {
    if (!draftKey) return;
    var data = {step: current, fields: {}};
    form.querySelectorAll("input, select, textarea").forEach(function (f) {
      if (!f.name || f.name === "csrf_token" || f.name === "formulario_id" || f.name === "tempos" || f.name === "aceite") return;
      if (f.type === "radio" || f.type === "checkbox") {
        if (f.checked) (data.fields[f.name] = data.fields[f.name] || []).push(f.value);
      } else if (f.value) data.fields[f.name] = f.value;
    });
    try { localStorage.setItem(draftKey, JSON.stringify(data)); } catch (e) {}
  }
  function loadDraft() {
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem(draftKey) || "null"); } catch (e) {}
    if (!saved || !saved.fields) return 0;
    form.querySelectorAll("input, select, textarea").forEach(function (f) {
      if (!(f.name in saved.fields)) return;
      var v = saved.fields[f.name];
      if (f.type === "radio" || f.type === "checkbox") f.checked = [].concat(v).indexOf(f.value) >= 0;
      else f.value = v;
    });
    return typeof saved.step === "number" && saved.step >= 0 && saved.step <= total ? saved.step : 0;
  }

  // --- tempo em cada etapa (2.0.0-alfa.207) ---
  // Só conta com a página na tela, e continua de onde parou se a pessoa sair e voltar neste aparelho.
  var timesKey = draftKey ? draftKey + "-tempos" : "", version = form.querySelector('[name="formulario_id"]').value;
  var times = [], last = Date.now(), beats = 0;
  try {
    var kept = JSON.parse(localStorage.getItem(timesKey) || "null");
    if (kept && kept.f === version && kept.t && kept.t.length === total + 1) times = kept.t;
  } catch (e) {}
  while (times.length < total + 1) times.push(0);
  function saveTimes() {
    if (timesKey) try { localStorage.setItem(timesKey, JSON.stringify({f: version, t: times})); } catch (e) {}
  }
  function beat(leaving) {
    var now = Date.now(), delta = now - last;
    last = now;
    // um salto grande é o aparelho em repouso, não leitura
    if ((!document.hidden || leaving === true) && delta > 0 && delta < 5000) times[current] += delta / 1000;
  }
  setInterval(function () { beat(); if (++beats % 5 === 0 && !document.hidden) saveTimes(); }, 1000);
  document.addEventListener("visibilitychange", function () { beat(document.hidden); saveTimes(); });
  window.addEventListener("pagehide", function () { beat(); saveTimes(); });

  // --- etapas ---
  function show(n, scroll) {
    beat();
    current = n;
    saveTimes();
    steps.forEach(function (s) { s.classList.toggle("is-on", Number(s.dataset.step) === n); });
    if (progress) {
      progress.hidden = n === 0;
      var step = steps[n];
      progress.querySelector("[data-cp-progress-title]").textContent = step ? step.dataset.title || "" : "";
      progress.querySelector("[data-cp-progress-count]").textContent = n + "/" + total;
      Array.prototype.forEach.call(bars, function (b, i) {
        b.className = i < n - 1 ? "done" : (i === n - 1 ? "now" : "");
      });
    }
    if (scroll) form.scrollIntoView({behavior: "smooth", block: "start"});
    saveDraft();
  }
  function missing(q) {
    var kind = q.dataset.required;
    if (kind === "endereco") {
      var empty = Array.prototype.some.call(q.querySelectorAll("[data-part-required]"), function (i) { return !i.value.trim(); });
      var uf = q.querySelector("select");
      return empty || (uf && !uf.value);
    }
    var fields = q.querySelectorAll("input, select, textarea");
    if (!fields.length) return false;
    if (fields[0].type === "radio" || fields[0].type === "checkbox") return !q.querySelector("input:checked");
    return !fields[0].value.trim();
  }
  function checkStep(step) {
    var first = null;
    step.querySelectorAll(".cp-q").forEach(function (q) {
      var err = q.querySelector("[data-cp-error]");
      var bad = !q.hidden && q.dataset.required && missing(q);
      if (bad) { err.textContent = "Resposta obrigatória."; q.classList.add("cp-q-error"); first = first || q; }
      else if (err.textContent === "Resposta obrigatória.") { err.textContent = ""; q.classList.remove("cp-q-error"); }
    });
    var alert = step.querySelector("[data-cp-alert]");
    alert.hidden = !first;
    alert.textContent = first ? "Confira as respostas destacadas para continuar." : "";
    if (first) {
      first.scrollIntoView({behavior: "smooth", block: "center"});
      var input = first.querySelector("input, select, textarea");
      if (input) input.focus({preventScroll: true});
    }
    return !first;
  }

  form.classList.add("cp-steps");
  form.addEventListener("click", function (ev) {
    var btn = ev.target.closest("[data-go]");
    if (!btn) return;
    var step = btn.closest(".cp-step");
    if (btn.hasAttribute("data-check") && !checkStep(step)) return;
    show(Number(btn.dataset.go), true);
  });
  form.addEventListener("change", function (ev) {
    applyConditions();
    var q = ev.target.closest(".cp-q");
    if (q && q.classList.contains("cp-q-error") && !missing(q)) {
      q.classList.remove("cp-q-error");
      q.querySelector("[data-cp-error]").textContent = "";
    }
    saveDraft();
  });
  form.addEventListener("input", function () { saveDraft(); });
  form.addEventListener("submit", function (ev) {
    var step = steps[current];
    if (!checkStep(step)) { ev.preventDefault(); return; }
    var aceite = form.querySelector('[name="aceite"]');
    if (aceite && !aceite.checked) {
      ev.preventDefault();
      var alert = step.querySelector("[data-cp-alert]");
      alert.hidden = false;
      alert.textContent = "Para enviar, marque a declaração no fim da página.";
      return;
    }
    if (editor) {
      ev.preventDefault();
      var aviso = step.querySelector("[data-cp-alert]");
      aviso.hidden = false;
      aviso.textContent = "Prévia: tudo certo, mas nada foi enviado.";
      return;
    }
    // Perguntas ocultas não vão para o servidor (ele as descartaria de qualquer jeito).
    form.querySelectorAll(".cp-q[hidden] input, .cp-q[hidden] select, .cp-q[hidden] textarea").forEach(function (f) { f.disabled = true; });
    beat();
    saveTimes();
    form.querySelector('[name="tempos"]').value = JSON.stringify(times.map(Math.round));
    var submit = form.querySelector("[data-cp-submit]");
    setTimeout(function () { submit.disabled = true; submit.lastChild.textContent = "Enviando..."; }, 0);
  });

  var posted = form.dataset.posted === "1";
  var start = posted ? Number(form.dataset.start) || total : loadDraft();

  // --- endereço pelo CEP (2.0.0-alfa.213): preenche rua, bairro, cidade e UF, que continuam editáveis ---
  form.querySelectorAll('.cp-address [data-part="cep"]').forEach(function (cep) {
    var box = cep.closest(".cp-address"), hint = box.querySelector("[data-cep-hint]"), first = hint.textContent;
    var last = cep.value.replace(/\D/g, ""), turn = 0;  // o que já estava preenchido não é buscado de novo
    function say(text, kind) { hint.textContent = text; hint.className = "cp-addr-hint" + (kind ? " " + kind : ""); }
    cep.addEventListener("input", function () {
      var digits = cep.value.replace(/\D/g, "");
      if (digits === last) return;
      last = digits;
      var mine = ++turn;
      if (digits.length !== 8) { say(first); return; }
      var parts = ["logradouro", "bairro", "cidade", "uf"].map(function (name) {
        var field = box.querySelector('[data-part="' + name + '"]');
        return {name: name, field: field, before: field.value};
      });
      say("Buscando o endereço...");
      fetch(form.dataset.cepUrl.replace("00000000", digits), {headers: {Accept: "application/json"}}).then(function (r) {
        if (mine !== turn) return null;
        if (r.status === 404) { say("CEP não encontrado. Confira o número ou preencha o endereço.", "is-warn"); return null; }
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (data) {
        if (!data || mine !== turn) return;
        parts.forEach(function (p) {
          // o que a pessoa mudou enquanto a busca corria fica como ela deixou
          if (p.field.value === p.before) p.field.value = data.endereco[p.name] || "";
        });
        var whole = !!data.endereco.logradouro;
        say(whole ? "Endereço preenchido. Confira e complete com o número." : "Cidade preenchida. Complete com a rua, o bairro e o número.", "is-ok");
        cep.dispatchEvent(new Event("change", {bubbles: true}));  // guarda o rascunho e tira o erro
        if (document.activeElement === cep) box.querySelector('[data-part="' + (whole ? "numero" : "logradouro") + '"]').focus();
      }).catch(function () {
        if (mine === turn) say("Não deu para buscar o CEP agora. Preencha o endereço.", "is-warn");
      });
    });
  });
  applyConditions();
  show(start, false);
})();
