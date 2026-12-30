/* Movimento da nova versão (2.0.0-alfa.153), igual em todas as telas:
   - quadros: o card acompanha o mouse, os outros abrem espaço e ele pousa no lugar;
   - listas e cards deslizam até a posição nova quando a tela é atualizada ou filtrada, e barras e círculos vão do valor
     antigo para o novo;
   - a marca dos seletores desliza de uma opção para a outra, também quando a opção abre outra página.
   Quem pede menos movimento no aparelho (sem motion-ok no <html>) vê tudo trocar sem animação. */
(function () {
  "use strict";
  var root = document.documentElement, EASE = "cubic-bezier(.2, .7, .2, 1)";
  function moving() { return root.classList.contains("motion-ok"); }
  function list(where, sel) { return Array.prototype.slice.call(where.querySelectorAll(sel)); }

  // ---------------------------------------------------------------- arrastar cards entre as colunas de um quadro
  // Quadro [data-drag-board], coluna [data-col], onde os cards ficam [data-drop], card [data-drag].
  // Painel de implantação: o card vai para qualquer semana e fica na ordem do prazo (data-order).
  // Funis: data-go diz as etapas permitidas ("tentativa perdido:perdido"); depois dos dois-pontos, a janela da ficha
  // que a etapa pede (motivo da perda, agendamento, ganho). data-hold: por que o card não anda agora.
  var drag = null, late = false;
  function board() { return document.querySelector("[data-drag-board]"); }
  function colOf(card) { var c = card.closest("[data-col]"); return c && c.dataset.col; }
  function colName(key) { return board().querySelector('[data-col="' + key + '"] .v2-col-head strong').firstChild.textContent.trim(); }
  function ways(card) {  // null: qualquer coluna
    if (!("go" in card.dataset)) return null;
    var map = {};
    card.dataset.go.split(" ").forEach(function (g) { if (g) { var p = g.split(":"); map[p[0]] = p[1] || ""; } });
    return map;
  }
  function note(text) { if (window.bpToast) window.bpToast([{ text: text, kind: "error" }]); else window.alert(text); }
  function count(col, change) {
    var el = col.querySelector(".v2-col-count"), empty = col.querySelector("[data-empty]");
    var n = parseInt(el.textContent.replace(/\D/g, ""), 10);
    if (!isNaN(n)) el.textContent = Math.max(n + change, 0).toLocaleString("pt-BR");
    if (empty) empty.hidden = !!col.querySelector("[data-drag]");
  }
  // põe o card na coluna; before: volta exatamente para onde estava. Os vizinhos deslizam
  function place(card, key, before) {
    var to = board().querySelector('[data-col="' + key + '"]'), was = card.closest("[data-col]");
    if (!to || to === was) return;
    var target = to.querySelector("[data-drop]");
    var others = list(board(), "[data-drag], .v2-deal").filter(function (c) { return c !== card; });
    var tops = moving() ? others.map(function (c) { return c.getBoundingClientRect().top; }) : null;
    if (before === undefined) {
      before = card.dataset.order === undefined ? target.firstChild
        : list(target, "[data-drag]").filter(function (c) { return c.dataset.order > card.dataset.order; })[0] || target.querySelector("[data-empty]");
    }
    target.insertBefore(card, before);
    count(was, -1);
    count(to, 1);
    if (tops) others.forEach(function (c, i) {
      var dy = tops[i] - c.getBoundingClientRect().top;
      if (dy) c.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }], { duration: 260, easing: EASE });
    });
  }
  function reload() {
    if (drag && drag.on) { late = true; return; }  // já há outro card na mão: atualiza quando ele pousar
    late = false;
    window.bpRefresh(location.pathname + location.search);
  }
  function save(card, home) {
    var key = colOf(card), map = ways(card);
    if (key === home.key) return;
    function back(text) {
      if (card.isConnected) place(card, home.key, home.next && home.next.isConnected ? home.next : null);
      note(text);
    }
    if (!map) {  // painel de implantação
      var form = card.querySelector("[data-onb-move]");
      form.elements.semana.value = key;
      fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok || r.redirected) throw new Error(r.status); })  // redirecionou: sem permissão ou sessão encerrada
        .catch(function () { form.elements.semana.value = home.key; back("Não foi possível mover o card. Ele voltou para a semana " + home.key + "."); });
      return;
    }
    if (map[key]) { location.assign(card.dataset.ficha + "#" + map[key]); return; }  // a etapa pede dados: abre a janela na ficha
    var data = new URLSearchParams({ csrf_token: board().dataset.csrf, etapa: key });
    fetch(card.dataset.move, { method: "POST", body: data, credentials: "same-origin", headers: { "X-Modal-Form": "1" } })
      .then(function (r) {
        if (!r.ok || (r.headers.get("Content-Type") || "").indexOf("application/json") !== 0) throw new Error(r.status);
        return r.json();
      })
      .then(function (answer) { if (answer.errors) back(answer.errors.join(" ")); else reload(); })
      .catch(function () { back("Não foi possível mover o card. Ele voltou para " + colName(home.key) + "."); });
  }
  function mark(col) {
    list(document, "[data-drag-board] .is-over").forEach(function (c) { if (c !== col) c.classList.remove("is-over"); });
    if (col) col.classList.add("is-over");
  }
  function start(e) {
    var r = drag.card.getBoundingClientRect(), ghost = drag.card.cloneNode(true);
    drag.on = true;
    drag.dx = drag.x - r.left;
    drag.dy = drag.y - r.top;
    drag.map = ways(drag.card);
    ghost.classList.add("v2-ghost");
    ghost.setAttribute("aria-hidden", "true");
    ghost.inert = true;
    ghost.style.width = r.width + "px";
    ghost.style.height = r.height + "px";
    document.body.appendChild(ghost);
    drag.ghost = ghost;
    drag.card.classList.add("is-dragging");
    root.classList.add("is-card-drag");
    if (drag.map) list(board(), "[data-col]").forEach(function (c) { c.classList.toggle("is-off", c.dataset.col !== drag.from.key && !(c.dataset.col in drag.map)); });
    drag.px = e.clientX; drag.py = e.clientY; drag.last = drag.px; drag.tilt = 0;
    drag.frame = requestAnimationFrame(paint);
  }
  function paint() {
    if (!drag || !drag.on) return;
    var g = drag, box = board() && board().getBoundingClientRect();
    if (!box || !g.card.isConnected) { finish(true); return; }  // a tela foi trocada no meio do caminho
    // inclina para o lado do movimento e volta a ficar reto quando o mouse para
    g.tilt += (Math.max(-3, Math.min(3, (g.px - g.last) * .35)) - g.tilt) * .18;
    g.last = g.px;
    g.ghost.style.transform = "translate(" + (g.px - g.dx) + "px," + (g.py - g.dy) + "px)" +
      (moving() ? " scale(1.03) rotate(" + g.tilt.toFixed(2) + "deg)" : "");
    // perto da borda, o quadro rola sozinho
    if (g.px < box.left + 40) board().scrollLeft -= 12; else if (g.px > box.right - 40) board().scrollLeft += 12;
    var under = document.elementFromPoint(g.px, g.py), col = under && under.closest("[data-drag-board] [data-col]");
    var free = !!col && (!g.map || col.dataset.col === g.from.key || col.dataset.col in g.map);
    g.no = col && !free ? col.dataset.col : "";
    mark(free ? col : null);
    var key = free ? col.dataset.col : g.from.key;  // fora das colunas ou em etapa que não pode, volta para onde estava
    if (key !== colOf(g.card)) place(g.card, key, key === g.from.key ? g.from.next : undefined);
    g.frame = requestAnimationFrame(paint);
  }
  function finish(cancel) {
    var g = drag;
    drag = null;
    if (!g || !g.on) return;
    cancelAnimationFrame(g.frame);
    root.classList.remove("is-card-drag");
    mark(null);
    list(document, "[data-drag-board] .is-off").forEach(function (c) { c.classList.remove("is-off"); });
    function done() { g.ghost.remove(); g.card.classList.remove("is-dragging"); }
    if (!g.card.isConnected) { done(); return; }
    if (cancel) place(g.card, g.from.key, g.from.next);
    else {
      if (g.no) note(g.card.getAttribute("data-why-" + g.no) || g.card.dataset.hold || "Daqui o lead não vai direto para " + colName(g.no) + ".");
      save(g.card, g.from);
    }
    if (late) reload();
    if (!moving()) { done(); return; }
    g.card.scrollIntoView({ block: "nearest", inline: "nearest" });
    var r = g.card.getBoundingClientRect();
    var land = g.ghost.animate([{ transform: g.ghost.style.transform || "none" },
                                { transform: "translate(" + r.left + "px," + r.top + "px) scale(1) rotate(0deg)" }],
                               { duration: 260, easing: EASE, fill: "forwards" });
    land.onfinish = land.oncancel = done;
  }
  document.addEventListener("pointerdown", function (e) {
    var card = e.target.closest && e.target.closest("[data-drag-board] [data-drag]");
    if (!card || e.button !== 0 || e.pointerType === "touch" || e.target.closest("select, button, input, [data-onb-move]")) return;
    if (card.closest(".is-picking")) return;  // escolhendo cards para devolver à base
    drag = { card: card, x: e.clientX, y: e.clientY, from: { key: colOf(card), next: card.nextSibling }, on: false };
  });
  document.addEventListener("dragstart", function (e) {  // o card dos funis é um link: o navegador não pode arrastar o link
    if (e.target.closest && e.target.closest("[data-drag-board] [data-drag]")) e.preventDefault();
  });
  document.addEventListener("pointermove", function (e) {
    if (!drag) return;
    if (!drag.on) {
      if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
      start(e);
    }
    drag.px = e.clientX; drag.py = e.clientY;
  });
  document.addEventListener("pointerup", function () {
    if (!drag) return;
    if (drag.on) {  // soltar não é clicar: o card não abre
      var stop = function (e) { e.preventDefault(); e.stopPropagation(); };
      window.addEventListener("click", stop, { capture: true, once: true });
      setTimeout(function () { window.removeEventListener("click", stop, true); }, 0);
      cancelAnimationFrame(drag.frame);
      paint();  // vale a coluna de onde o mouse foi solto
    }
    finish(false);
  });
  document.addEventListener("pointercancel", function () { finish(true); });
  window.addEventListener("blur", function () { finish(true); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && drag && drag.on) { e.preventDefault(); finish(true); } });
  document.addEventListener("change", function (e) {
    var form = e.target.closest("[data-onb-move]");
    if (!form) return;
    var card = form.closest("[data-drag]"), home = { key: colOf(card), next: card.nextSibling };
    place(card, e.target.value);
    save(card, home);
  });
  // ficha aberta por um card solto numa etapa que pede dados: a janela já vem aberta
  (function () {
    var id = /^#(perdido|ganho|agendar)$/.exec(location.hash);
    var open = id && document.querySelector('main [data-dialog-open="' + id[1] + '"]');
    if (!open) return;
    history.replaceState(history.state, "", location.pathname + location.search);
    open.click();
  })();

  // ---------------------------------------------------------------- a tela mudou: cada item desliza até o lugar novo
  var ITEMS = ".v2-deal, .base-card, .bp-arow, tbody tr", GROW = '[style*="width"], [style*="left"]', RING = ".onb-ring .on";
  var before = null;
  function keyOf(el) {
    var link = el.dataset.lead ? null : el.matches("a[href]") ? el : el.querySelector("a[href], input[type=checkbox][value]");
    var id = el.dataset.lead || el.id || (link && (link.getAttribute("href") || link.value));
    // o endereço de volta (voltar=) muda com o dia do calendário ou o filtro, mas o item é o mesmo (2.0.0-alfa.196)
    return id && el.tagName + el.classList[0] + id.replace(/([?&])voltar=[^&#]*/, "$1");
  }
  function near(r) { return r.height > 0 && r.bottom > -200 && r.top < innerHeight + 200; }
  function look(area) {
    var seen = {}, found = {};
    list(area, ITEMS).slice(0, 400).forEach(function (el) {
      var key = keyOf(el);
      if (!key) return;
      seen[key] = (seen[key] || 0) + 1;
      if (seen[key] > 1) key += "~" + seen[key];
      found[key] = { el: el, r: el.getBoundingClientRect() };
    });
    return found;
  }
  function sizes(area) {
    return list(area, GROW).map(function (el) { return { el: el, tag: el.tagName + el.classList[0], w: el.style.width, l: el.style.left }; });
  }
  function rings(area) { return list(area, RING).map(function (el) { return { el: el, d: el.getAttribute("stroke-dasharray") }; }); }
  document.addEventListener("v2:swap", function (e) {
    before = moving() ? { items: look(e.detail.area), sizes: sizes(e.detail.area), rings: rings(e.detail.area) } : null;
  });
  function settle(area) {
    var old = before;
    before = null;
    if (!old) return;
    var now = look(area), had = Object.keys(old.items).length;
    Object.keys(now).forEach(function (key) {
      var a = old.items[key], b = now[key];
      if (!near(b.r)) return;
      if (!a) {
        if (had) b.el.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 240, easing: EASE });
        return;
      }
      var dx = a.r.left - b.r.left, dy = a.r.top - b.r.top;
      if (Math.abs(dx) + Math.abs(dy) < 1 || !a.r.height || !near(a.r)) return;
      b.el.animate([{ transform: "translate(" + dx + "px," + dy + "px)" }, { transform: "none" }], { duration: 320, easing: EASE });
    });
    // barras e círculos: só quando a tela tem os mesmos de antes, na mesma ordem
    function pairs(was, is, same) {
      if (was.length !== is.length || !was.every(function (x, i) { return same(x, is[i]); })) return [];
      return is.map(function (x, i) { return [was[i], x]; });
    }
    pairs(old.sizes, sizes(area), function (x, y) { return x.tag === y.tag; }).forEach(function (p) {
      var from = {}, to = {};
      if (p[0].w && p[1].w && p[0].w !== p[1].w) { from.width = p[0].w; to.width = p[1].w; }
      if (p[0].l && p[1].l && p[0].l !== p[1].l) { from.left = p[0].l; to.left = p[1].l; }
      if (to.width || to.left) p[1].el.animate([from, to], { duration: 420, easing: EASE });
    });
    pairs(old.rings, rings(area), function () { return true; }).forEach(function (p) {
      if (p[0].d !== p[1].d) p[1].el.animate([{ strokeDasharray: p[0].d }, { strokeDasharray: p[1].d }], { duration: 420, easing: EASE });
    });
  }
  document.addEventListener("v2:shown", function (e) { settle(e.detail.area); });
  document.addEventListener("v2:live", function (e) { settle(e.detail.area); });

  // ---------------------------------------------------------------- seletores: a marca desliza até a opção escolhida
  var SEGS = ".bp-seg, .bp-hchips, .bp-ctabs, .v2-fe-abas, .v2-me-seg, .segmented-links, .tabs, .seg";
  var ON = ".on, .is-active, [aria-selected=true], [aria-pressed=true]", KEPT = "v2-marca";
  function name(seg) { return seg.className.split(" ")[0] + "|" + (seg.getAttribute("aria-label") || ""); }
  function spot(seg) {
    var on = seg.querySelector(ON), a = on && on.getBoundingClientRect(), b = seg.getBoundingClientRect();
    return a && a.width ? { left: a.left - b.left, top: a.top - b.top, width: a.width, el: on } : null;
  }
  function slide(seg, was) {
    var now = spot(seg);
    if (!now || (Math.abs(now.left - was.left) < 1 && Math.abs(now.top - was.top) < 1)) return false;
    try {
      now.el.animate([{ transform: "translate(" + (was.left - now.left) + "px," + (was.top - now.top) + "px)", width: was.width + "px" },
                      { transform: "none", width: now.width + "px" }], { duration: 320, easing: EASE, pseudoElement: "::before" });
    } catch (err) { /* navegador sem animação de pseudo-elemento: a marca só troca de lugar */ }
    return true;
  }
  document.addEventListener("click", function (e) {
    var seg = e.target.closest && e.target.closest(SEGS), pick = e.target.closest && e.target.closest("a, button"), was = seg && spot(seg);
    if (!was || !pick || !moving() || pick === was.el || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    var id = name(seg), at = list(document, SEGS).indexOf(seg);
    if (pick.matches("a[href]")) {  // a opção abre outra página: ela continua o movimento de onde ele parou
      try { sessionStorage.setItem(KEPT, JSON.stringify({ id: id, left: was.left, top: was.top, width: was.width, at: Date.now() })); } catch (err) {}
      return;
    }
    function follow() {  // a tela de comissões desenha o seletor de novo
      var fresh = seg.isConnected ? seg : list(document, SEGS)[at];
      return !!fresh && name(fresh) === id && slide(fresh, was);
    }
    requestAnimationFrame(function () { if (!follow()) setTimeout(follow, 160); });
  }, true);
  (function () {
    var kept = null;
    try { kept = JSON.parse(sessionStorage.getItem(KEPT) || "null"); sessionStorage.removeItem(KEPT); } catch (err) {}
    if (!kept || Date.now() - kept.at > 8000 || !moving()) return;
    var seg = list(document, SEGS).filter(function (s) { return name(s) === kept.id; })[0];
    if (seg) slide(seg, kept);
  })();
})();
