// Simulador de funil comercial (Gestão à Vista, nova versão).
// Mesmas contas do simulador original (artefato de 18/12/2026), agora nativo: o cenário de cada pessoa fica
// salvo no banco do sistema e o botão "Usar os números reais" preenche as taxas medidas pelo sistema atual.
(function () {
  "use strict";
  var dataEl = document.getElementById("sim-data");
  if (!dataEl) return;
  var DATA = JSON.parse(dataEl.textContent);
  var DEF = DATA.defaults;
  var REAL = DATA.real || {};
  var STAGES = [
    { id: null, nome: "Total de ligações", who: "SDR" },
    { id: "p-atd", nome: "Ligações atendidas", who: "SDR" },
    { id: "p-agd", nome: "Reuniões agendadas", who: "SDR" },
    { id: "p-rea", nome: "Reuniões realizadas", who: "Closer" },
    { id: "p-ctr", nome: "Contratos assinados", who: "Closer" },
  ];
  var WIDTH = [100, 85, 70, 56, 44];
  var csrf = (document.querySelector('meta[name="csrf-token"]') || {}).content || "";

  var $ = function (id) { return document.getElementById("sim-" + id); };
  var field = function (key) { return document.querySelector('[data-field="' + key + '"]'); };
  var toNum = function (v) { v = parseFloat(String(v).replace(",", ".")); return isFinite(v) && v > 0 ? v : 0; };
  var num = function (key) { return toNum(field(key).value); };
  var nf = function (n, d) { return n.toLocaleString("pt-BR", { maximumFractionDigits: d }); };
  var fmt = function (n) { return nf(n, n >= 100 || Number.isInteger(n) ? 0 : 1); };
  var pct = function (n) { return nf(n, n < 1 ? 2 : 1) + "%"; };
  var hm = function (m) {
    m = Math.round(m);
    var h = Math.floor(m / 60), r = m % 60;
    return h ? h + "h" + (r ? String(r).padStart(2, "0") : "") : r + " min";
  };
  var set = function (id, v) { $(id).textContent = fmt(v); };

  function fill(values) {
    Object.keys(DEF).forEach(function (k) {
      if (values[k] != null && field(k)) field(k).value = values[k];
    });
  }
  fill(DEF);
  fill(DATA.scenario || {});

  $("funnel").innerHTML = STAGES.map(function (s, i) {
    var top = WIDTH[i], bottom = WIDTH[i + 1] != null ? WIDTH[i + 1] : WIDTH[i] * 0.82;
    var inset = ((top - bottom) / (2 * top) * 100).toFixed(2);
    return '<div class="sim-seg sim-seg-' + i + '" style="width:' + top + "%;clip-path:polygon(0 0,100% 0," +
      (100 - inset) + "% 100%," + inset + '% 100%)"><div><span id="sim-q' + i + '">–</span><small>' + s.nome +
      "</small></div></div>" + (i === 2 ? '<div class="sim-hand"></div>' : "");
  }).join("");

  function funnel() {
    var q = [num("sdr") * num("cpd") * num("dias")];
    for (var i = 1; i < STAGES.length; i++) q.push(q[i - 1] * num(STAGES[i].id) / 100);
    return q;
  }

  // Um dia de trabalho: n itens, fração p de "sucesso" (tempo tS) e o resto (tempo tF)
  function load(n, p, tS, tF, jorH, ocio, fu, al) {
    al = al || 0;
    var tA = n * p * tS, tN = n * (1 - p) * tF, need = tA + tN, jor = jorH * 60;
    var avail = Math.max(0, jor - ocio - fu - al), per = p * tS + (1 - p) * tF;
    return { tA: tA, tN: tN, need: need, jor: jor, avail: avail, ocio: ocio, fu: fu, al: al,
      uso: avail ? need / avail * 100 : 0, max: per > 0 ? Math.floor(avail / per) : 0, per: per };
  }

  function paint(prefix, r) {
    var use = $(prefix + "-uso"), tag = $(prefix + "-tag");
    var level = r.uso > 100 ? "is-over" : r.uso >= 90 ? "is-limit" : "is-ok";
    use.textContent = r.avail ? nf(r.uso, 0) + "%" : "–";
    use.className = tag.className = level;
    tag.textContent = r.uso > 100 ? "Acima da capacidade" : r.uso >= 90 ? "No limite" : "Meta exequível";
    var base = Math.max(r.jor, r.ocio + r.fu + r.al + r.need) || 1;
    var w = function (x) { return (x / base * 100).toFixed(2) + "%"; };
    $(prefix + "-bar").innerHTML =
      '<i class="sim-c1" style="width:' + w(r.tA) + '"></i><i class="sim-c2" style="width:' + w(r.tN) + '"></i>' +
      '<i class="sim-c3" style="width:' + w(r.al) + '"></i><i class="sim-c4" style="width:' + w(r.fu) + '"></i>' +
      '<i class="sim-c5" style="width:' + w(r.ocio) + '"></i>' +
      (base > r.jor ? '<span class="sim-mark" style="left:' + w(r.jor) + '" title="Fim da jornada"></span>' : "");
  }

  var maxCpd = 0, prevCpd = null;

  function draw() {
    var q = funnel(), last = q[q.length - 1], days = num("dias");
    q.forEach(function (v, i) { $("q" + i).textContent = fmt(v); });
    $("hero-ctr").textContent = fmt(last);
    var formula = fmt(num("sdr")) + " SDRs × " + fmt(num("cpd")) + " contatos/dia × " + fmt(days) + " dias úteis";
    $("formula").textContent = formula;
    $("formula-hero").textContent = formula + " = " + fmt(q[0]) + " ligações";
    var conv = q[0] ? last / q[0] : 0;
    $("s-conv").textContent = pct(conv * 100);
    $("s-lpc").textContent = last > 0 ? fmt(q[0] / last) : "–";
    var worst = 1;
    for (var i = 2; i < STAGES.length; i++) if (num(STAGES[i].id) < num(STAGES[worst].id)) worst = i;
    $("s-gar").textContent = pct(num(STAGES[worst].id));
    $("s-gar2").textContent = STAGES[worst].nome + " (" + STAGES[worst].who + ")";

    var pA = num("p-atd") / 100, pG = num("p-agd") / 100, pR = num("p-rea") / 100, pC = num("p-ctr") / 100;

    // SDR
    var cpd = num("cpd");
    var rs = load(cpd, pA, num("tlig"), num("ttent"), num("jor"), num("ocio"), num("fu"));
    maxCpd = rs.max;
    paint("c", rs);
    $("c-txt").textContent = !rs.avail ? "Informe a jornada, o follow-up e o tempo ocioso." :
      rs.uso > 100 ? "Cada SDR precisaria de " + hm(rs.need) + " por dia, mas tem " + hm(rs.avail) +
        " produtivas. Faltam " + hm(rs.need - rs.avail) + "." :
      "Cada SDR usa " + hm(rs.need) + " das " + hm(rs.avail) + " produtivas do dia. Sobram " +
        hm(rs.avail - rs.need) + ": espaço para mais " + nf(Math.max(0, maxCpd - cpd), 0) + " contatos por dia.";
    if (prevCpd != null && cpd !== maxCpd) prevCpd = null;
    var apply = $("apply");
    apply.textContent = prevCpd != null ? "Voltar para " + fmt(toNum(prevCpd)) + " contatos por dia" :
      "Usar a capacidade máxima no funil";
    apply.disabled = prevCpd == null && cpd === maxCpd;
    set("a-cpd", cpd); set("c-max", maxCpd);
    set("a-atd", cpd * pA); set("m-atd", maxCpd * pA);
    set("a-lig", cpd * days); set("c-lig", maxCpd * days);
    set("a-atdm", cpd * pA * days); set("m-atdm", maxCpd * pA * days);
    set("a-agd", cpd * pA * pG * days); set("m-agd", maxCpd * pA * pG * days);

    // Closer
    var clo = num("clo"), perDay = clo && days ? q[2] / clo / days : 0;
    var rc = load(perDay, pR, num("treu"), num("tns"), num("jor2"), num("ocio2"), num("fu2"), num("aln") * num("tal"));
    paint("k", rc);
    var needClo = rc.avail && days ? Math.ceil(q[2] * rc.per / (rc.avail * days)) : 0;
    $("k-txt").textContent = !rc.avail ? "Informe a jornada, o follow-up e o tempo ocioso." :
      !clo ? "Informe o total de closers." :
      rc.uso > 100 ? "Cada closer precisaria de " + hm(rc.need) + " por dia, mas tem " + hm(rc.avail) +
        " produtivas. Faltam " + hm(rc.need - rc.avail) + "." :
      "Cada closer usa " + hm(rc.need) + " das " + hm(rc.avail) + " produtivas do dia. Sobram " +
        hm(rc.avail - rc.need) + ": espaço para mais " + nf(Math.max(0, rc.max - perDay), 1) +
        " reuniões agendadas por dia.";
    set("k-agd", perDay); set("km-agd", rc.max);
    set("k-rea", perDay * pR); set("km-rea", rc.max * pR);
    set("k-ream", perDay * pR * days); set("km-ream", rc.max * pR * days);
    set("k-aln", num("aln")); set("km-aln", num("aln"));
    set("k-ctr", perDay * pR * pC * days); set("km-ctr", rc.max * pR * pC * days);
    $("k-need").textContent = rc.avail && days ? fmt(needClo) : "–";

    // Meta reversa
    var goal = num("meta"), calls = conv > 0 ? Math.ceil(goal / conv) : 0, capacity = cpd * days;
    $("s-meta").textContent = conv > 0 ? fmt(calls) : "–";
    $("s-sdr").textContent = conv > 0 && capacity > 0 ? fmt(Math.ceil(calls / capacity)) : "–";
    var held = pC > 0 ? Math.ceil(goal / pC) : 0;
    $("s-meta2").textContent = pC > 0 ? fmt(held) : "–";
    $("s-clo").textContent = pC > 0 && pR > 0 && rc.avail && days ?
      fmt(Math.ceil(held / pR * rc.per / (rc.avail * days))) : "–";
  }

  // Salva o cenário no banco um instante depois da última mudança
  var timer = 0;
  function scheduleSave() {
    clearTimeout(timer);
    timer = setTimeout(function () {
      var body = {};
      Object.keys(DEF).forEach(function (k) {
        var v = parseFloat(String(field(k).value).replace(",", "."));
        if (isFinite(v) && v >= 0) body[k] = v;
      });
      fetch(DATA.save, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
        body: JSON.stringify(body),
      }).then(function (r) {
        $("msg").textContent = r.ok ? "Cenário salvo." : "Não foi possível salvar o cenário agora.";
      }, function () { $("msg").textContent = "Sem conexão: o cenário não foi salvo."; });
    }, 700);
  }

  function changed() { draw(); scheduleSave(); }

  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[data-field]")) changed();
  });
  $("apply").addEventListener("click", function () {
    if (prevCpd != null) { field("cpd").value = prevCpd; prevCpd = null; }
    else { prevCpd = field("cpd").value; field("cpd").value = maxCpd; }
    changed();
  });
  $("reset").addEventListener("click", function () {
    fill(DEF); prevCpd = null; changed(); $("msg").textContent = "Exemplo restaurado.";
  });
  var useReal = $("use-real");
  if (useReal) useReal.addEventListener("click", function () {
    fill(REAL); prevCpd = null; changed(); $("msg").textContent = "Números reais do time aplicados.";
  });
  $("copy").addEventListener("click", function () {
    var q = funnel();
    var lines = ["Funil comercial: prospecção ativa por ligação (base fria)", "SDR: " + $("formula").textContent]
      .concat(STAGES.map(function (s, i) {
        return i ? s.nome + " [" + s.who + "]: " + fmt(q[i]) + " (" + pct(num(s.id)) + " da etapa anterior)" :
          s.nome + " no mês [SDR]: " + fmt(q[0]);
      }))
      .concat([
        "Conversão geral: " + $("s-conv").textContent,
        "SDR: uso da jornada " + $("c-uso").textContent + " (" + $("c-tag").textContent + "); capacidade máxima " +
          $("c-max").textContent + " contatos/dia",
        "Closer: uso da jornada " + $("k-uso").textContent + " (" + $("k-tag").textContent + "); closers necessários: " +
          $("k-need").textContent,
      ]);
    var text = lines.join("\n");
    var done = function () { $("msg").textContent = "Resumo copiado."; };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { $("msg").textContent = "Não foi possível copiar aqui."; });
    } else {
      $("msg").textContent = "Não foi possível copiar aqui.";
    }
  });
  draw();
})();
