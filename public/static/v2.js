// Nova versão: menu lateral recolhível, seções que recolhem (no celular, gaveta que abre pelo botão do topo) e o traço da aba ativa.
(function () {
  var root = document.documentElement;

  // largura do menu: arrasta a borda. Limite: entre 208px e 22% da tela (nunca menos que 256 nem mais que 360);
  // soltar bem estreito deixa só os ícones, e arrastar de volta abre. Duplo clique volta ao tamanho padrão.
  var handle = document.querySelector("[data-side-resize]");
  var DEFAULT_W = 256, MIN_W = 208, MINI_W = 76, SNAP = 150;
  var maxW = function () { return Math.round(Math.max(DEFAULT_W, Math.min(window.innerWidth * 0.22, 360))); };
  var currentW = function () {
    var v = parseInt(getComputedStyle(root).getPropertyValue("--v2-side-saved"), 10);
    return Math.min(v || DEFAULT_W, maxW());
  };
  var setMini = function (mini) {
    if (mini === (root.dataset.side === "mini")) return;
    if (mini) root.dataset.side = "mini"; else delete root.dataset.side;
    try { localStorage.setItem("v2-side", mini ? "mini" : "open"); } catch (e) {}
    groups(); // só ícones mostra todas as telas; aberto volta aos grupos que a pessoa tinha deixado abertos
  };
  var setWidth = function (w, save) {
    w = Math.round(Math.min(Math.max(w, MIN_W), maxW()));
    root.style.setProperty("--v2-side-saved", w + "px");
    if (save) { try { localStorage.setItem("v2-side-w", String(w)); } catch (e) {} }
    return w;
  };
  var toggle = document.querySelector("[data-side-toggle]");
  var describe = function () {
    var mini = root.dataset.side === "mini";
    if (toggle) {
      toggle.title = mini ? "Abrir o menu" : "Recolher o menu";
      toggle.setAttribute("aria-label", toggle.title);
      toggle.setAttribute("aria-expanded", mini ? "false" : "true");
    }
    if (!handle) return;
    handle.setAttribute("aria-valuemin", String(MINI_W));
    handle.setAttribute("aria-valuemax", String(maxW()));
    handle.setAttribute("aria-valuenow", String(mini ? MINI_W : currentW()));
    handle.setAttribute("aria-valuetext", mini ? "Só ícones" : currentW() + " pixels");
  };
  if (toggle) toggle.addEventListener("click", function () { setMini(root.dataset.side !== "mini"); describe(); });
  if (handle) {
    var startX = 0, startW = 0, dragging = false;
    handle.addEventListener("pointerdown", function (e) {
      if (e.button !== 0) return;
      dragging = true;
      startX = e.clientX;
      startW = root.dataset.side === "mini" ? MINI_W : currentW();
      root.classList.add("is-resizing");
      handle.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    handle.addEventListener("pointermove", function (e) {
      if (!dragging) return;
      var w = startW + e.clientX - startX;
      if (w < SNAP) { setMini(true); } else { setMini(false); setWidth(w, false); }
      describe();
    });
    var stop = function () {
      if (!dragging) return;
      dragging = false;
      root.classList.remove("is-resizing");
      if (root.dataset.side !== "mini") setWidth(currentW(), true);
      describe();
    };
    handle.addEventListener("pointerup", stop);
    handle.addEventListener("pointercancel", stop);
    handle.addEventListener("dblclick", function () {
      setMini(false);
      setWidth(DEFAULT_W, true);
      describe();
    });
    handle.addEventListener("keydown", function (e) {
      var mini = root.dataset.side === "mini";
      if (e.key === "ArrowLeft") {
        if (!mini && currentW() <= MIN_W) setMini(true); else if (!mini) setWidth(currentW() - 16, true);
      } else if (e.key === "ArrowRight") {
        if (mini) setMini(false); else setWidth(currentW() + 16, true);
      } else if (e.key === "Enter" || e.key === " ") {
        setMini(!mini);
      } else { return; }
      e.preventDefault();
      describe();
    });
    window.addEventListener("resize", function () {
      if (root.dataset.side !== "mini" && currentW() > maxW()) setWidth(maxW(), false);
      describe();
    });
    setWidth(currentW(), false); // largura salva numa tela maior respeita o limite desta
    describe();
  }

  // grupos do menu lateral (SDR, Closer): sanfonas, uma aberta por vez (2.0.0-alfa.36): a do grupo da tela aberta;
  // fora deles, a última que a pessoa abriu
  var GROUP_KEY = "v2-grupos-abertos";
  var groupEls = document.querySelectorAll(".v2-nav details[data-group]");
  var restoringGroups = false;
  var openedGroups = function () {
    try { var v = JSON.parse(localStorage.getItem(GROUP_KEY) || "[]"); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  };
  function groups() {
    restoringGroups = true;
    var mini = root.dataset.side === "mini", opened = openedGroups();
    var active = Array.prototype.some.call(groupEls, function (d) { return d.classList.contains("is-active"); });
    var last = active ? null : opened[opened.length - 1];
    groupEls.forEach(function (d) { d.open = mini || d.classList.contains("is-active") || d.dataset.group === last; });
    setTimeout(function () { restoringGroups = false; }, 0);
  }
  groupEls.forEach(function (d) {
    var head = d.querySelector("summary");
    if (head) head.addEventListener("click", function (e) { if (root.dataset.side === "mini") e.preventDefault(); });
    d.addEventListener("toggle", function () {
      if (restoringGroups || root.dataset.side === "mini") return;
      var opened = d.open ? [d.dataset.group] : openedGroups().filter(function (id) { return id !== d.dataset.group; });
      try { localStorage.setItem(GROUP_KEY, JSON.stringify(opened)); } catch (e) {}
    });
  });

  // Sanfonas no sistema todo (2.0.0-alfa.36): abrir uma fecha as outras do mesmo conjunto (as irmãs dela; no menu
  // lateral, os grupos e os Dados do Pipedrive). Listas que abrem por cima (menus do topo, filtros) não são sanfonas.
  var POPUP = "[data-area-menu], [data-me-menu], [data-bell], [data-top-menu], .multiselect, .help-pop, .v2-edit-date";
  var SIDE = ".v2-nav details[data-group], details[data-legacy]";
  document.addEventListener("toggle", function (e) {
    var d = e.target;
    if (!d || d.tagName !== "DETAILS" || !d.open || d.matches(POPUP)) return;
    if (d.matches(".bp-dleft > details.bp-sec")) return; // ficha do lead (2.0.0-alfa.64): várias seções abertas juntas
    var side = d.matches(SIDE);
    if (side && root.dataset.side === "mini") return; // só ícones: os grupos ficam todos abertos
    var peers = side ? document.querySelectorAll(SIDE) : (d.parentElement ? d.parentElement.children : []);
    Array.prototype.forEach.call(peers, function (x) {
      if (x !== d && x.tagName === "DETAILS" && x.open && !x.matches(POPUP)) x.open = false;
    });
  }, true);

  // listas do topo (Configurações): fecham ao clicar fora e com Esc
  document.querySelectorAll("[data-top-menu]").forEach(function (menu) {
    document.addEventListener("click", function (e) { if (menu.open && !menu.contains(e.target)) menu.open = false; });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); }
    });
  });

  // conta da pessoa (foto no topo): fecha ao clicar fora e com Esc; Tema marca o modo em uso
  var meMenu = document.querySelector("[data-me-menu]");
  if (meMenu) {
    document.addEventListener("click", function (e) { if (meMenu.open && !meMenu.contains(e.target)) meMenu.open = false; });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && meMenu.open) { meMenu.open = false; meMenu.querySelector("summary").focus(); }
    });
    var themeButtons = meMenu.querySelectorAll("[data-theme-set]");
    var markTheme = function () {
      themeButtons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.themeSet === root.dataset.theme)); });
    };
    themeButtons.forEach(function (b) {
      b.addEventListener("click", function () {
        root.dataset.theme = b.dataset.themeSet;
        try { localStorage.setItem("theme", b.dataset.themeSet); } catch (e) {}
        markTheme();
      });
    });
    markTheme();
  }

  // lista de áreas (topo do menu lateral): fecha ao clicar fora, com Esc (o foco volta para o botão) e ao escolher uma área
  var areaMenu = document.querySelector("[data-area-menu]");
  if (areaMenu) {
    document.addEventListener("click", function (e) { if (areaMenu.open && !areaMenu.contains(e.target)) areaMenu.open = false; });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && areaMenu.open) { areaMenu.open = false; areaMenu.querySelector("summary").focus(); }
    });
    areaMenu.addEventListener("toggle", function () {
      var current = areaMenu.querySelector(".v2-area-opt.is-current") || areaMenu.querySelector(".v2-area-opt");
      if (areaMenu.open && current) current.focus();
    });
    areaMenu.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      var opts = Array.prototype.slice.call(areaMenu.querySelectorAll(".v2-area-opt"));
      var i = opts.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      opts[(i + (e.key === "ArrowDown" ? 1 : opts.length - 1)) % opts.length].focus();
    });
  }

  // celular: gaveta do menu
  var openBtn = document.querySelector("[data-menu-open]");
  var scrim = document.querySelector(".v2-scrim");
  var side = document.getElementById("v2-menu");
  var setMenu = function (open) {
    if (open) root.dataset.menu = "open"; else delete root.dataset.menu;
    if (scrim) scrim.hidden = !open;
    if (openBtn) openBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && side) { var here = side.querySelector(".v2-item.is-active") || side.querySelector(".v2-nav a, a"); if (here) here.focus({ preventScroll: true }); }
  };
  if (openBtn) openBtn.addEventListener("click", function () { setMenu(true); });
  document.querySelectorAll("[data-menu-close]").forEach(function (el) { el.addEventListener("click", function () { setMenu(false); if (openBtn) openBtn.focus(); }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && root.dataset.menu === "open") { setMenu(false); if (openBtn) openBtn.focus(); } });
  // a tela aberta fica visível no menu (menu longo)
  var current = side && side.querySelector(".v2-item.is-active");
  var list = side && side.querySelector("[data-side-scroll]");
  if (current && list && list.scrollHeight > list.clientHeight) {
    var top = current.getBoundingClientRect().top - list.getBoundingClientRect().top;
    if (top > list.clientHeight - 80) list.scrollTop = top - list.clientHeight / 2;
  }

  var tabs = document.querySelector("[data-tabs]");
  var ink = tabs && tabs.querySelector("[data-tabs-ink]");
  var active = tabs && tabs.querySelector("a.is-active");
  if (!tabs || !ink || !active) return;
  tabs.classList.add("has-ink");
  var place = function (left, width) {
    ink.style.transform = "translateX(" + left + "px)";
    ink.style.width = width + "px";
  };
  // a aba ativa fica visível mesmo com muitas abas (celular)
  if (active.offsetLeft + active.offsetWidth > tabs.clientWidth) {
    tabs.scrollLeft = active.offsetLeft - 24;
  }
  var from = null;
  try { from = JSON.parse(sessionStorage.getItem("v2-tab-from") || "null"); sessionStorage.removeItem("v2-tab-from"); } catch (e) {}
  var animate = root.classList.contains("motion-ok") && from && typeof from.left === "number";
  place(animate ? from.left : active.offsetLeft, animate ? from.width : active.offsetWidth);
  requestAnimationFrame(function () {
    requestAnimationFrame(function () {
      ink.classList.add("is-ready");
      place(active.offsetLeft, active.offsetWidth);
    });
  });
  window.addEventListener("resize", function () { place(active.offsetLeft, active.offsetWidth); });
  tabs.addEventListener("click", function (event) {
    var link = event.target.closest("a");
    if (!link || link === active) return;
    try { sessionStorage.setItem("v2-tab-from", JSON.stringify({ left: active.offsetLeft, width: active.offsetWidth })); } catch (e) {}
    place(link.offsetLeft, link.offsetWidth);  // já começa a deslizar enquanto a próxima página carrega
  });
})();

// ------------------------------------------------------------------------------------------------
// Filtros automáticos: digitar filtra (com uma pausa curta) e trocar uma lista filtra na hora.
// Só a parte de resultados ([data-live-area]) é trocada, com um "carregando"; o formulário fica
// (o cursor não sai do campo) e a animação de entrada não roda de novo.
(function () {
  if (!window.fetch || !window.DOMParser) return;
  var root = document.documentElement;
  document.addEventListener("v2:page", setup);
  setup();
  function setup() { document.querySelectorAll("form[data-live]").forEach(function (form) {
    var area = document.querySelector("[data-live-area]");
    if (!area) return;
    form.classList.add("is-live");
    var spin = document.createElement("span");
    spin.className = "v2-live-status";
    spin.setAttribute("role", "status");
    spin.innerHTML = '<span class="v2-spin" aria-hidden="true"></span><span class="v2-live-text">Carregando…</span>';
    var go = form.querySelector(".v2-filter-go");
    form.insertBefore(spin, go || null);
    var timer = null, current = null, last = null;

    function query() {
      var params = new URLSearchParams();
      new FormData(form).forEach(function (value, key) { if (value !== "") params.append(key, value); });
      return params.toString();
    }
    function run() {
      clearTimeout(timer);
      var qs = query();
      if (qs === last) { form.classList.remove("is-loading"); return; }
      last = qs;
      var url = location.pathname + (qs ? "?" + qs : "");
      if (current) current.abort();
      current = window.AbortController ? new AbortController() : null;
      form.classList.add("is-loading");
      area.classList.add("is-loading");
      area.setAttribute("aria-busy", "true");
      fetch(url, { credentials: "same-origin", signal: current && current.signal, headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          var doc = new DOMParser().parseFromString(html, "text/html");
          var fresh = doc.querySelector("[data-live-area]");
          if (!fresh) { location.href = url; return; }
          root.classList.remove("motion");  // atualização não é visita: nada de animar de novo
          area.innerHTML = fresh.innerHTML;
          var count = document.querySelector("[data-live-count]"), freshCount = doc.querySelector("[data-live-count]");
          if (count && freshCount) count.innerHTML = freshCount.innerHTML;  // contagem que fica fora da área
          history.replaceState(null, "", url);
          document.dispatchEvent(new CustomEvent("v2:live", { detail: { area: area } }));
        })
        .catch(function (err) { if (!err || err.name !== "AbortError") location.href = url; })
        .then(function () {
          form.classList.remove("is-loading");
          area.classList.remove("is-loading");
          area.removeAttribute("aria-busy");
        });
    }
    last = query();
    form.addEventListener("input", function (e) {
      if (e.target.matches("input[type=search], input[type=text]")) { clearTimeout(timer); form.classList.add("is-loading"); timer = setTimeout(run, 350); }
    });
    form.addEventListener("change", function (e) { if (e.target.matches("select")) run(); });
    form.addEventListener("submit", function (e) { e.preventDefault(); run(); });
  }); }
})();

// Seções que carregam o conteúdo ao abrir (tabela de leads por base) e a paginação dentro delas.
(function () {
  function load(body, url) {
    body.classList.add("is-loading");
    body.setAttribute("aria-busy", "true");
    return fetch(url, { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (html) { body.innerHTML = html; })
      .catch(function () { body.innerHTML = '<p class="muted">Não foi possível carregar agora. Feche e abra de novo.</p>'; })
      .then(function () { body.classList.remove("is-loading"); body.removeAttribute("aria-busy"); });
  }
  document.addEventListener("toggle", function (e) {
    var box = e.target;
    if (!box.matches || !box.matches("details[data-lazy]") || !box.open || box.dataset.loaded) return;
    box.dataset.loaded = "1";
    load(box.querySelector("[data-section-body]"), box.dataset.lazy);
  }, true);
  document.addEventListener("click", function (e) {
    var link = e.target.closest("[data-section-body] .v2-pager a");
    if (!link) return;
    e.preventDefault();
    var url = new URL(link.href, location.href);
    url.searchParams.set("parcial", "1");
    var body = link.closest("[data-section-body]");
    load(body, url.toString()).then(function () { body.closest("details").scrollIntoView({ block: "start", behavior: "smooth" }); });
  });
})();

// Direcionar em lote: marcar leads (de uma tabela ou de várias seções) e escolher o SDR.
// Por delegação, vale também para as tabelas que chegam depois (seções e filtros automáticos).
(function () {
  function update(formId) {
    var form = document.getElementById(formId);
    if (!form) return;
    var items = Array.prototype.slice.call(document.querySelectorAll('[data-bulk-item="' + formId + '"]'));
    var n = items.filter(function (i) { return i.checked; }).length;
    var all = document.querySelector('[data-bulk-all="' + formId + '"]');
    form.querySelector("[data-bulk-count]").textContent = n;
    form.querySelector("[data-bulk-go]").disabled = !n || !form.querySelector("select").value;
    form.classList.toggle("is-on", n > 0);
    if (all) { all.checked = n > 0 && n === items.length; all.indeterminate = n > 0 && n < items.length; }
  }
  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.matches("[data-bulk-all]")) {
      document.querySelectorAll('[data-bulk-item="' + t.dataset.bulkAll + '"]').forEach(function (i) { i.checked = t.checked; });
      update(t.dataset.bulkAll);
    } else if (t.matches("[data-bulk-item]")) {
      update(t.dataset.bulkItem);
    } else if (t.matches("[data-bulk] select")) {
      update(t.form.id);
    }
  });
})();

// ------------------------------------------------------------------------------------------------
// BestPipe (2.0.0-alfa.15): diálogos, janelas carregadas (concluir atividade, agendar, WhatsApp), abas da ficha,
// filtro dos registros e os campos que aparecem conforme a escolha. Tudo funciona também sem JavaScript: as
// janelas são páginas comuns e os formulários são enviados do jeito normal.
(function () {
  var modal = null;
  function shared() {
    if (modal) return modal;
    modal = document.createElement("dialog");
    modal.className = "dialog bp-dlg";
    modal.setAttribute("aria-label", "Janela");
    document.body.appendChild(modal);
    // depois de algo gravado numa janela que não troca de tela (COF gerada), fechar atualiza a tela de trás
    modal.addEventListener("close", function () { if (modal.querySelector("[data-reload-on-close]")) refresh(location.href); });
    return modal;
  }
  var opened = 0;
  function openDialog(d) {
    if (!d || !d.showModal) return;
    if (!d.open) d.showModal();
    d.dataset.openOrder = ++opened;
    var f = Array.prototype.filter.call(d.querySelectorAll("input:not([type=hidden]):not([disabled]), select:not([disabled]), textarea:not([disabled])"),
      function (x) { return x.offsetParent !== null; })[0];
    if (f && !(whenNative && f.tagName === "TEXTAREA")) f.focus();  // no celular, o teclado não cobre a janela ao abrir
  }
  var modalUrl = "";
  function load(url) {
    var d = shared(), again = d.open && url === modalUrl;  // a mesma janela com o conteúdo novo: não anima nem rola
    modalUrl = url;
    var frag = url.indexOf("#") > -1 ? url.slice(url.indexOf("#")) : "";
    fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); url = r.url || url; return r.text(); })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        var body = doc.querySelector("[data-modal-body]");
        if (!body) throw new Error("sem conteúdo");
        var at = again ? d.scrollTop : 0;
        d.className = "dialog bp-dlg" + (body.classList.contains("bp-modal-wide") ? " wide" : "");
        d.innerHTML = "";
        d.appendChild(document.importNode(body, true));
        var h = d.querySelector("h2");
        if (h) { h.id = "bp-modal-title"; d.setAttribute("aria-labelledby", "bp-modal-title"); }
        init(d);
        d.dispatchEvent(new CustomEvent("v2:modal", { bubbles: true }));
        if (again && d.open) { d.scrollTop = at; d.tabIndex = -1; d.focus({ preventScroll: true }); return; }
        openDialog(d);
        if (frag.length > 1) {  // ex.: #sessoes, a parte da janela que o link abre
          var spot = d.querySelector(frag);
          if (spot) spot.scrollIntoView({ block: "start" });
        }
      })
      .catch(function () { location.href = url; });
  }
  // janela por cima de outra, com o conteúdo que veio do sistema (2.0.0-alfa.124); ao fechar, a de baixo continua
  function over(html) {
    var d = document.createElement("dialog"), h;
    d.className = "dialog bp-dlg";
    d.innerHTML = html;
    h = d.querySelector("h2");
    if (h) { h.id = "bp-over-title"; d.setAttribute("aria-labelledby", "bp-over-title"); }
    d.addEventListener("close", function () { d.remove(); });
    document.body.appendChild(d);
    openDialog(d);
  }
  // janela aberta (2.0.0-alfa.68): a rolagem é sempre da janela, mesmo com o cursor fora dela; a tela de trás fica
  // parada (o CSS trava a página com html:has(dialog:modal))
  function topModal() {
    var top = null;
    document.querySelectorAll("dialog[open]").forEach(function (d) {
      try { if (!d.matches(":modal")) return; } catch (err) { /* navegador sem :modal */ }
      if (!top || (+d.dataset.openOrder || 0) >= (+top.dataset.openOrder || 0)) top = d;
    });
    return top;
  }
  function scroller(d) {
    if (d.scrollHeight > d.clientHeight + 1) return d;
    var all = d.querySelectorAll("*");
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY)) return el;
    }
    return null;
  }
  document.addEventListener("wheel", function (e) {
    var d = topModal();
    if (!d) return;
    var r = d.getBoundingClientRect();
    if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) return;
    e.preventDefault();
    var box = scroller(d);
    if (box) box.scrollTop += e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? box.clientHeight : 1);
  }, { passive: false });
  document.addEventListener("click", function (e) {
    var link = e.target.closest("a[data-modal]");
    if (link && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) { e.preventDefault(); load(link.href); return; }
    var open = e.target.closest("[data-dialog-open]");
    if (open) {
      var target = document.getElementById(open.dataset.dialogOpen);
      var inside = open.closest("dialog");
      // atividade em que a ação começou (2.0.0-alfa.65): vai no formulário da janela; de uma janela para outra, segue
      var slot = target && target.querySelector("input[name=atividade]");
      if (slot) {
        var from = inside && inside.querySelector("input[name=atividade]");
        slot.value = open.dataset.atividade || (from ? from.value : "");
      }
      // qualificação (2.0.0-alfa.74): "ver" abre só a leitura; Editar mostra o formulário
      var qualView = target && target.querySelector("[data-qual-view]");
      if (qualView) {
        var ver = open.dataset.qualMode === "ver";
        qualView.hidden = !ver;
        target.querySelector("[data-qual-form]").hidden = ver;
      }
      if (inside && inside !== target) inside.close();
      if (target) { e.preventDefault(); openDialog(target); }
      return;
    }
    var qualEdit = e.target.closest("[data-qual-edit]");
    if (qualEdit) {
      var qd = qualEdit.closest("dialog");
      qd.querySelector("[data-qual-view]").hidden = true;
      qd.querySelector("[data-qual-form]").hidden = false;
      var first = qd.querySelector("[data-qual-form] input:not([type=hidden]), [data-qual-form] textarea");
      if (first) first.focus();
      return;
    }
    var close = e.target.closest("[data-dialog-close]");
    if (close) { var dlg = close.closest("dialog"); if (dlg) { e.preventDefault(); dlg.close(); } return; }
    // 2.0.0-alfa.89: clicar fora não fecha a janela (só o X, Cancelar, Esc ou concluir)
    var ask = e.target.closest("button[data-confirm]");
    if (ask && !window.confirm(ask.dataset.confirm)) e.preventDefault();
  });

  // 2.0.0-alfa.89: formulário dentro de uma janela. Se o sistema recusar algo, o aviso aparece na própria janela, que
  // continua aberta e preenchida; se der certo, abre a tela de sempre. Sem JavaScript, o envio é o normal.
  function formNote(form, text, kind) {
    var old = form.querySelector(".bp-form-note");
    if (old) old.remove();
    if (!text) return;
    var box = document.createElement("div");
    box.className = "bp-hint bp-form-note" + (kind === "error" ? " err" : "");
    box.setAttribute("role", kind === "error" ? "alert" : "status");
    box.textContent = text;
    var acts = form.querySelectorAll(".form-actions, .dialog-actions, .dialog-foot"), last = acts[acts.length - 1];
    if (last) last.parentNode.insertBefore(box, last); else form.appendChild(box);
    box.scrollIntoView({ block: "nearest" });
  }
  // Aviso que aparece por cima de tudo e some sozinho (no lugar da faixa no alto, que empurrava a tela)
  var toastTimer = null;
  function toast(items) {
    var old = document.querySelector(".v2-toast");
    if (old) old.remove();
    if (!items.length) return;
    var box = document.createElement("div"), bad = items.some(function (i) { return i.kind === "error"; });
    box.className = "v2-toast";
    box.setAttribute("role", bad ? "alert" : "status");
    items.forEach(function (i) {
      var line = document.createElement("div");
      line.className = "flash flash-" + i.kind;
      line.textContent = i.text;
      box.appendChild(line);
    });
    document.body.appendChild(box);
    if (box.showPopover) { box.setAttribute("popover", "manual"); box.showPopover(); }  // por cima da janela aberta
    box.addEventListener("click", function () { box.remove(); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { box.remove(); }, bad ? 9000 : 4500);
  }
  function flashes(from) {
    return Array.prototype.map.call(from.querySelectorAll("[data-flash]"), function (f) {
      var kind = /flash-(\w+)/.exec(f.className);
      return { text: f.textContent.trim(), kind: kind ? kind[1] : "info" };
    });
  }

  // Tela sem recarregar (2.0.0-alfa.145): depois de um envio, só o miolo da tela é trocado. Ficam como estavam a
  // rolagem, as seções abertas, as abas, os filtros e o que estava sendo digitado em outros formulários, e a animação
  // de entrada não roda de novo. Tela com script próprio (depois de #v2-fim) recarrega do jeito normal.
  var NOTICE = "v2-aviso";
  function swappable(doc) {
    var end = doc.getElementById("v2-fim"), next = end && end.nextElementSibling;
    for (; next; next = next.nextElementSibling) if (next.tagName === "SCRIPT" && !next.hasAttribute("data-swap")) return false;  // data-swap: funciona depois da troca
    return !!end && !doc.querySelector("main.v2-page script:not([data-swap])");
  }
  function menuSign(doc) {  // o menu ou a pessoa mudou: a moldura também precisa ser desenhada de novo
    var side = doc.querySelector(".v2-side");
    if (!side) return "";
    return Array.prototype.map.call(side.querySelectorAll(".v2-side-scroll a, .v2-hello-text, .v2-me img"), function (x) {
      return x.getAttribute("href") || x.getAttribute("src") || x.textContent.trim();
    }).join("|");
  }
  function pathOf(el, top) {
    var path = [];
    for (; el !== top; el = el.parentElement) path.unshift(Array.prototype.indexOf.call(el.parentElement.children, el));
    return path;
  }
  function follow(path, top) {
    return path.reduce(function (el, i) { return el && el.children[i]; }, top);
  }
  function detailsKey(d) { var s = d.querySelector("summary"); return d.id || (s ? s.textContent.replace(/\s+/g, " ").replace(/\d+/g, "").trim() : ""); }
  // o mesmo endereço pode ter mais de um formulário na tela (metas de cada time): a seção com id diferencia
  function formKey(form) {
    var box = form.id ? form : form.closest("[id]");
    return form.getAttribute("action") + "#" + (box ? box.id : "");
  }
  function snapshot(main, sent) {
    var s = { y: window.scrollY, boxes: [], open: {}, typed: [], picked: [], tabs: [], chips: [] };
    main.querySelectorAll("*").forEach(function (el) {
      if (el.scrollTop || el.scrollLeft) s.boxes.push({ path: pathOf(el, main), tag: el.className, top: el.scrollTop, left: el.scrollLeft });
    });
    main.querySelectorAll("details").forEach(function (d) { (s.open[detailsKey(d)] = s.open[detailsKey(d)] || []).push(d.open); });
    main.querySelectorAll("form[method=post] textarea, form[method=post] input[type=text], form[method=post] input:not([type])").forEach(function (f) {
      if (f.form !== sent && f.name && f.value !== f.defaultValue && f.offsetParent) s.typed.push({ form: formKey(f.form), name: f.name, value: f.value });
    });
    // formulários grandes (metas): também as listas e os quadradinhos ainda não salvos
    main.querySelectorAll("form[data-keep] select, form[data-keep] input[type=checkbox]").forEach(function (f) {
      if (f.form === sent || !f.name) return;
      if (f.type === "checkbox" ? f.checked !== f.defaultChecked : f.selectedIndex > -1 && !f.options[f.selectedIndex].defaultSelected)
        s.picked.push({ form: formKey(f.form), name: f.name, value: f.type === "checkbox" ? f.checked : f.value });
    });
    main.querySelectorAll("[data-tab].on").forEach(function (b) { s.tabs.push(b.dataset.tab); });
    main.querySelectorAll("[data-hfilter] .on[data-k]").forEach(function (b) { s.chips.push(b.dataset.k); });
    return s;
  }
  function restore(main, s) {
    var seen = {};
    main.querySelectorAll("details").forEach(function (d) {
      var key = detailsKey(d), i = seen[key] = (seen[key] || 0) + 1, was = s.open[key] && s.open[key][i - 1];
      if (was !== undefined && was !== d.open) d.open = was;
    });
    s.tabs.forEach(function (k) { var b = main.querySelector('[data-tab="' + k + '"]:not(.on)'); if (b) b.click(); });
    s.chips.forEach(function (k) { var b = main.querySelector('[data-hfilter] [data-k="' + k + '"]:not(.on)'); if (b) b.click(); });
    s.typed.forEach(function (t) {
      Array.prototype.some.call(main.querySelectorAll("form[method=post]"), function (form) {
        var f = formKey(form) === t.form && form.elements[t.name];
        if (!f || !f.offsetParent) return false;
        f.value = t.value;
        f.dispatchEvent(new Event("input", { bubbles: true }));
        return true;
      });
    });
    s.picked.forEach(function (t) {
      main.querySelectorAll("form[data-keep]").forEach(function (form) {
        var f = formKey(form) === t.form && form.elements[t.name];
        if (!f) return;
        if (f.type === "checkbox") f.checked = t.value; else f.value = t.value;
        f.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
    s.boxes.forEach(function (b) {
      var el = follow(b.path, main);
      if (el && el.className === b.tag) { el.scrollTop = b.top; el.scrollLeft = b.left; }
    });
    window.scrollTo(0, s.y);
  }
  var refreshing = 0;
  function refresh(url, sent) {
    var to = new URL(url, location.href), main = document.querySelector("main.v2-page"), mine = ++refreshing;
    if (!main || to.pathname !== location.pathname || !swappable(document)) {
      if (to.pathname === location.pathname && to.search === location.search) { if (to.hash) location.hash = to.hash; location.reload(); }
      else location.assign(to.href);
      return Promise.resolve();
    }
    main.setAttribute("aria-busy", "true");
    return fetch(to.pathname + to.search, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        if (!r.ok) throw new Error(r.status);
        if (new URL(r.url).pathname !== to.pathname) { location.assign(r.url); return null; }
        return r.text();
      })
      .then(function (html) {
        if (html === null) return;
        var doc = new DOMParser().parseFromString(html, "text/html"), fresh = doc.querySelector("main.v2-page");
        if (!fresh || !swappable(doc)) throw new Error("tela");
        var notes = flashes(fresh);
        if (mine !== refreshing) { if (notes.length) toast(notes); return; }  // já há outra troca a caminho, mais nova
        if (menuSign(doc) !== menuSign(document)) {
          try { sessionStorage.setItem(NOTICE, JSON.stringify(notes)); } catch (err) {}
          location.assign(to.pathname + to.search);
          return;
        }
        fresh.querySelectorAll("[data-flash]").forEach(function (f) { f.remove(); });
        var state = snapshot(main, sent);
        document.documentElement.classList.remove("motion");
        document.title = doc.title;
        main.className = fresh.className;
        main.replaceChildren.apply(main, Array.prototype.map.call(fresh.childNodes, function (n) { return document.importNode(n, true); }));
        main.removeAttribute("aria-busy");
        try { sessionStorage.removeItem(SECS); } catch (err) {}
        history.replaceState(history.state, "", to.pathname + to.search);
        if (window.stackTables) window.stackTables(main);
        init(main);
        document.dispatchEvent(new CustomEvent("v2:page", { detail: { main: main } }));
        restore(main, state);
        toast(notes);
      })
      .catch(function () { location.assign(to.href); });
  }
  window.bpRefresh = refresh;
  try {
    var kept = JSON.parse(sessionStorage.getItem(NOTICE) || "null");
    sessionStorage.removeItem(NOTICE);
    if (kept) toast(kept);
  } catch (err) { /* sem armazenamento */ }

  function goTo(url, form) {
    var to = new URL(url, location.href);
    if (to.pathname !== location.pathname || !swappable(document)) { refresh(url); return; }
    // a etapa do cronograma volta para a própria janela, com o conteúdo novo; as outras janelas fecham
    if (/^#etapa-\d+$/.test(to.hash) && modal && modal.open && modal.contains(form)) load(modalUrl);
    else document.querySelectorAll("dialog[open]").forEach(function (d) { d.close(); });
    refresh(to.pathname + to.search, form);
  }
  function download(r) {
    var name = /filename\*?=(?:UTF-8'')?"?([^";]+)/i.exec(r.headers.get("Content-Disposition"));
    return r.blob().then(function (file) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(file);
      a.download = name ? decodeURIComponent(name[1]) : "";
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 60000);
    });
  }
  document.addEventListener("submit", function (e) {
    var form = e.target, by = e.submitter;
    var inside = !!form.closest("dialog");
    if (e.defaultPrevented || form.hasAttribute("data-full-page")) return;
    // fora de uma janela, vale para as telas que trocam sem recarregar; envio pesado segue com o aviso de "aguarde"
    if (!inside && (!form.closest("main.v2-page") || !swappable(document) || form.dataset.wait || form.target)) return;
    if (by && by.getAttribute("formtarget")) return;
    if (((by && by.getAttribute("formmethod")) || form.getAttribute("method") || "get").toLowerCase() !== "post") return;
    e.preventDefault();
    if (form.dataset.sending) return;
    var data = new FormData(form);
    if (by && by.name) data.append(by.name, by.value);
    var files = (form.getAttribute("enctype") || "").indexOf("multipart") === 0;
    var url = (by && by.getAttribute("formaction")) || form.getAttribute("action") || location.href;
    var locked = [];
    form.dataset.sending = "1";
    form.setAttribute("aria-busy", "true");
    form.querySelectorAll("button").forEach(function (b) {
      if (!b.disabled && b.type === "submit") { b.disabled = true; locked.push(b); }
    });
    if (inside) formNote(form, form.dataset.wait || "");
    var fail = function (text) {
      delete form.dataset.sending;
      form.removeAttribute("aria-busy");
      locked.forEach(function (b) { b.disabled = false; });
      if (inside) formNote(form, text, "error"); else if (text) toast([{ text: text, kind: "error" }]);
    };
    fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-Modal-Form": "1" },
                 body: files ? data : new URLSearchParams(data) })
      .then(function (r) {
        if ((r.headers.get("Content-Type") || "").indexOf("application/json") === 0) {
          return r.json().then(function (answer) {
            if (answer.errors) fail(answer.errors.join(" "));
            else if (answer.modal) load(answer.modal);  // o próximo passo abre na mesma janela
            else if (answer.dialog) { fail(""); over(answer.dialog); }  // aviso por cima; o formulário fica como está
            else if (answer.location) goTo(answer.location, form);
            else fail("Não deu para concluir. Tente de novo.");
          });
        }
        if (r.status === 413) { fail("Arquivo grande demais. Envie um arquivo menor ou divida a planilha."); return null; }
        if (!r.ok && (inside || r.status >= 500 || (r.headers.get("Content-Type") || "").indexOf("text/html") !== 0)) { fail("Não deu para concluir. Copie o que preencheu, recarregue a página e tente de novo."); return null; }
        if (/^attachment/i.test(r.headers.get("Content-Disposition") || "")) { fail(""); return download(r); }
        // resposta com a tela pronta (ex.: resultado da importação)
        return r.text().then(function (html) { document.open(); document.write(html); document.close(); });
      })
      .catch(function () { fail("Sem conexão com o sistema. Confira a internet e tente de novo; nada do que você preencheu se perdeu."); });
  });

  // Sessões liberadas (Usuários): o quadradinho do título marca ou desmarca todas da área (2.0.0-alfa.52)
  function syncAll(group) {
    var all = group.querySelector("[data-check-all]");
    var boxes = group.querySelectorAll("input[name=pagina]:not(:disabled)");
    var on = 0;
    boxes.forEach(function (b) { if (b.checked) on++; });
    all.checked = boxes.length > 0 && on === boxes.length;
    all.indeterminate = on > 0 && on < boxes.length;
  }
  document.addEventListener("change", function (e) {
    var group = e.target.closest && e.target.closest("[data-check-group]");
    if (!group) return;
    if (e.target.matches("[data-check-all]")) {
      group.querySelectorAll("input[name=pagina]:not(:disabled)").forEach(function (b) { b.checked = e.target.checked; });
    }
    syncAll(group);
  });
  function syncAllIn(root) { (root || document).querySelectorAll("[data-check-group]").forEach(syncAll); }
  syncAllIn(document);
  document.addEventListener("v2:modal", function (e) { syncAllIn(e.target); });

  function setEnabled(box, on) {
    box.hidden = !on;
    box.querySelectorAll("input, select, textarea").forEach(function (f) { f.disabled = !on; });
  }

  // vary: pequenas mudanças no texto do WhatsApp para as mensagens não saírem idênticas (como no protótipo)
  var SYN = [["Oi", "Olá"], ["tudo bem", "tudo certo", "como vai"], ["rapidinho", "rapidamente", "em poucos minutos"],
    ["Posso te ligar", "Consigo te ligar", "Posso te fazer uma ligação"], ["para explicar", "pra te explicar", "para te mostrar"],
    ["conversarmos", "falarmos", "batermos um papo"], ["Passando para saber", "Passando aqui para saber", "Queria saber"],
    ["conseguiu ver", "chegou a ver"], ["minha mensagem", "a mensagem que te enviei", "minha última mensagem"],
    ["é só responder", "basta responder", "é só me chamar"], ["Confirmando", "Passando para confirmar"],
    ["Posso contar com você", "Posso confirmar sua presença", "Fica confirmado"], ["demonstrou interesse", "mostrou interesse"],
    ["vou encerrar", "vou finalizar"], ["Ainda faz sentido para você", "Isso ainda faz sentido para você", "Ainda tem interesse"],
    ["quando for um bom momento", "qual o melhor horário"], ["negócio próprio", "próprio negócio"]];
  function pick(a) { return a[Math.floor(Math.random() * a.length)]; }
  function escRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  function vary(t) {
    var links = [];  // endereço não varia: uma palavra trocada dentro dele quebraria o link (2.0.0-alfa.93)
    t = t.replace(/https?:\/\/\S+/g, function (u) { links.push(u); return "\u0001" + (links.length - 1) + "\u0001"; });
    var o = t.replace(/\{([^{}]*\|[^{}]*)\}/g, function (m, g) { return pick(g.split("|")); }), n = 0;
    SYN.forEach(function (g) {
      for (var i = 0; i < g.length; i++) {
        var re = new RegExp("(^|[^\\p{L}])(" + escRe(g[i]) + ")(?![\\p{L}])", "iu"), mm = o.match(re);
        if (mm) {
          if (Math.random() < 0.65) {
            var alt = pick(g.filter(function (x) { return x.toLowerCase() !== g[i].toLowerCase(); }));
            alt = /^\p{Lu}/u.test(mm[2]) ? alt[0].toUpperCase() + alt.slice(1) : alt[0].toLowerCase() + alt.slice(1);
            o = o.replace(re, function (x, a) { return a + alt; }); n++;
          }
          break;
        }
      }
    });
    if (Math.random() < 0.4 && /^(Oi|Olá|Bom dia|Boa tarde|Boa noite), /.test(o)) { o = o.replace(/^(Oi|Olá|Bom dia|Boa tarde|Boa noite), /, "$1 "); n++; }
    if (Math.random() < 0.35 && /!(?=\s)/.test(o)) { o = o.replace(/!(?=\s)/, "."); n++; }
    if (Math.random() < 0.3 && /\?$/.test(o)) { o = o.replace(/\?$/, "? Fico no aguardo."); n++; }
    o = o.replace(/\u0001(\d+)\u0001/g, function (m, i) { return links[+i]; });
    return { text: o, changes: n };
  }

  // 2.0.0-alfa.79: WhatsApp no computador abre o app instalado (whatsapp://send), com o contato e o texto prontos, em
  // vez do wa.me (que no computador leva ao WhatsApp Web numa aba nova). Quem não tem o app escolhe "WhatsApp Web" no
  // seletor "Abrir no" (fica salvo no navegador). No celular, o wa.me já abre o app e segue igual.
  var WA_KEY = "bp.whatsapp.onde";
  var waMobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
  function waWhere() { try { return localStorage.getItem(WA_KEY) === "web" ? "web" : "app"; } catch (err) { return "app"; } }
  function waUseApp() { return !waMobile && waWhere() === "app"; }
  function waParts(url) {
    var m = /^https:\/\/wa\.me\/(\d*)\/?(?:\?(.*))?$/.exec(url || "");
    if (!m) return null;
    var text = null;
    (m[2] || "").split("&").forEach(function (kv) {
      var i = kv.indexOf("=");
      if (i > 0 && kv.slice(0, i) === "text") text = decodeURIComponent(kv.slice(i + 1).replace(/\+/g, " "));
    });
    return { phone: m[1], text: text };
  }
  function waQuery(p) {
    var q = [];
    if (p.phone) q.push("phone=" + p.phone);
    if (p.text !== null) q.push("text=" + encodeURIComponent(p.text));
    return q.join("&");
  }
  function waLaunchApp(url) {
    var p = waParts(url);
    if (!p) return false;
    window.location.href = "whatsapp://send?" + waQuery(p);
    return true;
  }
  function waOpenWeb(url) {
    var p = waParts(url);
    // no computador vai direto ao WhatsApp Web, sempre na mesma aba (sem a página intermediária do wa.me)
    var w = window.open(p && !waMobile ? "https://web.whatsapp.com/send?" + waQuery(p) : url, waMobile ? "_blank" : "bp-whatsapp");
    if (w) { try { w.opener = null; } catch (err) { /* outra origem */ } }
    return w;
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="https://wa.me/"]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (waUseApp()) { if (waLaunchApp(a.href)) e.preventDefault(); return; }
    if (!waMobile && waOpenWeb(a.href) !== null) e.preventDefault();
  });
  document.addEventListener("change", function (e) {
    if (!e.target.matches || !e.target.matches("[data-wa-where]")) return;
    try { localStorage.setItem(WA_KEY, e.target.value); } catch (err) { /* sem armazenamento */ }
    document.querySelectorAll("[data-wa-where]").forEach(function (s) { s.value = e.target.value; });
  });

  // 2.0.0-alfa.85: data e hora com calendário próprio (mês, horários de 30 em 30 min, qualquer horário digitado e o
  // botão Confirmar), no lugar do seletor do navegador. O campo original continua no formulário, escondido: é ele que
  // vai no envio, com o mínimo, o máximo e o obrigatório de sempre. No celular fica o seletor do aparelho.
  var MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  var DIAS = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];
  var SVG = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">';
  var whenOpen = null;
  function two(n) { return (n < 10 ? "0" : "") + n; }
  function isoDay(d) { return d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()); }
  function dayOf(iso) { return new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)); }
  function whenText(value) {
    if (!value) return "";
    var d = dayOf(value);
    return DIAS[d.getDay()] + ", " + two(d.getDate()) + "/" + two(d.getMonth() + 1) + "/" + d.getFullYear() + " às " + value.slice(11, 16);
  }
  function whenField(input) {
    if (input.dataset.when) return;
    input.dataset.when = "1";
    var wrap = document.createElement("span"), btn = document.createElement("button");
    wrap.className = "bp-when-field";
    btn.type = "button"; btn.className = "bp-when-btn";
    btn.setAttribute("aria-haspopup", "dialog"); btn.setAttribute("aria-expanded", "false");
    btn.innerHTML = "<span></span>" + SVG + '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(btn); wrap.appendChild(input);
    input.tabIndex = -1;
    var name = input.getAttribute("aria-label") || (wrap.closest("label") ? wrap.closest("label").textContent.replace("*", "").trim() : "Data e hora");
    var paint = function () {
      btn.firstChild.textContent = whenText(input.value) || "Escolha o dia e o horário";
      btn.classList.toggle("is-empty", !input.value);
      btn.setAttribute("aria-label", name + ": " + (whenText(input.value) || "não escolhido"));
    };
    var checking = false;
    input.addEventListener("invalid", function () { checking = true; setTimeout(function () { checking = false; }, 0); });
    input.addEventListener("focus", function () { if (!checking) btn.focus(); });
    input.addEventListener("input", paint); input.addEventListener("change", paint);
    if (input.form) input.form.addEventListener("reset", function () { setTimeout(paint, 0); });
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      if (whenOpen && whenOpen.btn === btn) whenOpen.close(); else openWhen(input, btn, name);
    });
    paint();
  }
  function openWhen(input, btn, name) {
    if (whenOpen) whenOpen.close();
    var min = input.min || "", max = input.max || "", now = new Date(), today = isoDay(now);
    var day = input.value.slice(0, 10), time = input.value.slice(11, 16);
    var start = dayOf(day || (min && min.slice(0, 10) > today ? min : today));
    var view = new Date(start.getFullYear(), start.getMonth(), 1);
    var box = document.createElement("div");
    box.className = "bp-when-pop"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", name);
    box.innerHTML =
      '<div class="bp-when-body"><div class="bp-when-cal"><div class="bp-when-head"><b aria-live="polite"></b>' +
      '<button type="button" class="icon-btn" data-go="-1" aria-label="Mês anterior">' + SVG + '<path d="m15 18-6-6 6-6"/></svg></button>' +
      '<button type="button" class="icon-btn" data-go="1" aria-label="Próximo mês">' + SVG + '<path d="m9 18 6-6-6-6"/></svg></button></div>' +
      '<div class="bp-when-week" aria-hidden="true">' + DIAS.map(function (d) { return "<span>" + d + "</span>"; }).join("") + '</div>' +
      '<div class="bp-when-days"></div>' +
      '<div class="bp-when-quick"><button type="button" class="btn btn-sm" data-quick="0">Hoje</button><button type="button" class="btn btn-sm" data-quick="1">Amanhã</button></div></div>' +
      '<div class="bp-when-time"><label>Horário<input type="text" inputmode="numeric" maxlength="5" placeholder="00:00" autocomplete="off"></label>' +
      '<div class="bp-when-slots" role="group" aria-label="Horários"></div></div></div>' +
      '<div class="bp-when-foot"><span aria-live="polite"></span><button type="button" class="btn btn-sm" data-cancel>Cancelar</button>' +
      '<button type="button" class="btn btn-primary btn-sm" data-ok>Confirmar</button></div>';
    var days = box.querySelector(".bp-when-days"), slots = box.querySelector(".bp-when-slots"), typed = box.querySelector(".bp-when-time input");
    var foot = box.querySelector(".bp-when-foot span"), ok = box.querySelector("[data-ok]");
    var dayOk = function (iso) { return (!min || iso >= min.slice(0, 10)) && (!max || iso <= max.slice(0, 10)); };
    var whenOk = function (d, t) { var v = d + "T" + t; return (!min || v >= min.slice(0, 16)) && (!max || v <= max.slice(0, 16)); };
    var timeOk = function (t) { return /^([01]\d|2[0-3]):[0-5]\d$/.test(t); };
    var paintDays = function () {
      box.querySelector(".bp-when-head b").textContent = MESES[view.getMonth()] + " de " + view.getFullYear();
      var first = new Date(view.getFullYear(), view.getMonth(), 1 - view.getDay()), html = "", tab = "";
      for (var i = 0; i < 42; i++) {
        var d = new Date(first.getFullYear(), first.getMonth(), first.getDate() + i), iso = isoDay(d), inside = d.getMonth() === view.getMonth();
        if (i === 35 && !inside) break;
        if (inside && dayOk(iso) && (!tab || iso === day || (iso === today && tab !== day))) tab = iso;
        html += '<button type="button" data-day="' + iso + '" tabindex="-1" class="' + (inside ? "" : "out") + (iso === today ? " today" : "") + (iso === day ? " on" : "") +
          '"' + (dayOk(iso) ? "" : " disabled") + ' aria-pressed="' + (iso === day) + '" aria-label="' + d.getDate() + " de " + MESES[d.getMonth()] + '">' + d.getDate() + "</button>";
      }
      days.innerHTML = html;
      var t = days.querySelector('[data-day="' + tab + '"]'); if (t) t.tabIndex = 0;
      var lastBefore = isoDay(new Date(view.getFullYear(), view.getMonth(), 0)), firstAfter = isoDay(new Date(view.getFullYear(), view.getMonth() + 1, 1));
      box.querySelector('[data-go="-1"]').disabled = !!min && lastBefore < min.slice(0, 10);
      box.querySelector('[data-go="1"]').disabled = !!max && firstAfter > max.slice(0, 10);
      box.querySelectorAll("[data-quick]").forEach(function (b) {
        b.disabled = !dayOk(isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + +b.dataset.quick)));
      });
    };
    var paintSlots = function () {
      slots.querySelectorAll("button").forEach(function (b) {
        b.classList.toggle("on", b.textContent === time); b.setAttribute("aria-pressed", b.textContent === time);
        b.disabled = !!day && !whenOk(day, b.textContent);
      });
    };
    var paintFoot = function () {
      var full = !!day && timeOk(time), good = full && whenOk(day, time);
      ok.disabled = !good;
      foot.className = full && !good ? "bad" : "";
      foot.textContent = good ? whenText(day + "T" + time) : full ? (min && day + "T" + time < min.slice(0, 16) ? "Esse horário já passou." : "Escolha um horário até agora.")
        : day ? "Agora escolha o horário." : time ? "Agora escolha o dia." : "Escolha o dia e o horário.";
    };
    var pickDay = function (iso, focus) {
      day = iso; view = new Date(dayOf(iso).getFullYear(), dayOf(iso).getMonth(), 1);
      paintDays(); paintSlots(); paintFoot();
      if (focus) { var b = days.querySelector('[data-day="' + iso + '"]'); if (b) b.focus(); }
    };
    var close = function (keep) {
      document.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true);
      box.remove(); whenOpen = null; btn.setAttribute("aria-expanded", "false");
      if (!keep) btn.focus();
    };
    var confirm = function () {
      if (ok.disabled) return;
      input.value = day + "T" + time;
      input.dispatchEvent(new Event("input", { bubbles: true })); input.dispatchEvent(new Event("change", { bubbles: true }));
      close();
    };
    var outside = function (e) { if (!box.contains(e.target) && !btn.contains(e.target)) close(true); };
    var place = function (e) {
      if (e && e.target && e.target.nodeType === 1 && box.contains(e.target)) return;
      if (!btn.isConnected || !btn.offsetParent) { close(true); return; }
      var r = btn.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight, gap = 6;
      var top = r.bottom + gap;
      if (top + h > innerHeight - 8) top = r.top - gap - h >= 8 ? r.top - gap - h : Math.max(8, innerHeight - 8 - h);
      box.style.top = top + "px"; box.style.left = Math.max(8, Math.min(r.left, innerWidth - 8 - w)) + "px";
    };
    var html = "";
    for (var m = 7 * 60; m <= 21 * 60 + 30; m += 30) html += '<button type="button">' + two(Math.floor(m / 60)) + ":" + two(m % 60) + "</button>";
    slots.innerHTML = html;
    typed.value = time;
    box.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return;
      if (b.dataset.day) pickDay(b.dataset.day, true);
      else if (b.dataset.go) { view = new Date(view.getFullYear(), view.getMonth() + +b.dataset.go, 1); paintDays(); }
      else if (b.dataset.quick) pickDay(isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + +b.dataset.quick)));
      else if (b.parentNode === slots) { time = typed.value = b.textContent; paintSlots(); paintFoot(); }
      else if (b === ok) confirm();
      else close();
    });
    box.addEventListener("dblclick", function (e) { if (e.target.closest(".bp-when-slots button")) confirm(); });
    typed.addEventListener("input", function (e) {
      var n = typed.value.replace(/\D/g, "").slice(0, 4);
      if (!e.inputType || e.inputType.indexOf("delete") !== 0) typed.value = n.length > 2 ? n.slice(0, 2) + ":" + n.slice(2) : n;
      time = timeOk(typed.value) ? typed.value : "";
      paintSlots(); paintFoot();
    });
    box.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key === "Enter" && e.target === typed) { e.preventDefault(); confirm(); return; }
      var step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
      if (!step || !e.target.dataset.day) return;
      e.preventDefault();
      var d = dayOf(e.target.dataset.day), next = isoDay(new Date(d.getFullYear(), d.getMonth(), d.getDate() + step));
      if (dayOk(next)) pickDay(next, true);
    });
    (btn.closest("dialog") || document.body).appendChild(box);
    if (box.showPopover) { box.setAttribute("popover", "manual"); box.showPopover(); }
    whenOpen = { btn: btn, close: close };
    btn.setAttribute("aria-expanded", "true");
    paintDays(); paintSlots(); paintFoot(); place();
    var near = Math.round(((+time.slice(0, 2) * 60 + +time.slice(3)) / 30) - 14);  // a lista abre perto do horário escolhido
    var on = slots.children[time ? Math.max(0, Math.min(near, slots.children.length - 1)) : 4]; slots.scrollTop = on.offsetTop - slots.offsetTop - 40;
    var f = days.querySelector('[tabindex="0"]'); if (f) f.focus({ preventScroll: true });
    document.addEventListener("pointerdown", outside, true);
    window.addEventListener("resize", place); window.addEventListener("scroll", place, true);
  }

  // 2.0.0-alfa.90: lista de pessoas com a foto de cada uma, no lugar da lista do navegador. O campo original continua no
  // formulário, escondido: é ele que vai no envio e que valida.
  var pickOpen = null, pickCount = 0;
  function peopleFace(option) {
    var face = document.createElement("span"), photo = option.dataset.photo;
    face.setAttribute("aria-hidden", "true");
    if (photo) { face.className = "v2-avatar has-photo"; var img = document.createElement("img"); img.src = photo; img.alt = ""; face.appendChild(img); }
    else if (+option.value > 0) { face.className = "v2-avatar"; face.textContent = option.text.trim().charAt(0).toUpperCase(); }
    else { face.className = "v2-avatar is-none"; face.innerHTML = SVG + '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>'; }
    return face;
  }
  function peopleField(select) {
    if (select.dataset.people) return;
    select.dataset.people = "1";
    var label = select.closest("label"), name = select.getAttribute("aria-label"), size = label ? null : [select.offsetWidth, select.offsetHeight];
    if (!name && label) {
      var copy = label.cloneNode(true);
      copy.querySelectorAll("select, .req, small").forEach(function (x) { x.remove(); });
      name = copy.textContent.trim();
    }
    var wrap = document.createElement("span"), btn = document.createElement("button");
    wrap.className = "bp-people-field"; btn.type = "button"; btn.className = "bp-people-btn";
    btn.setAttribute("aria-haspopup", "listbox"); btn.setAttribute("aria-expanded", "false");
    if (size && size[0]) { wrap.classList.add("is-inline"); wrap.style.width = size[0] + 30 + "px"; btn.style.height = size[1] + "px"; }
    select.parentNode.insertBefore(wrap, select);
    wrap.appendChild(btn); wrap.appendChild(select);
    select.tabIndex = -1;
    var paint = function () {
      var o = select.options[select.selectedIndex], text = document.createElement("span");
      btn.textContent = ""; btn.disabled = select.disabled;
      text.textContent = o ? o.text.trim() : "Escolha";
      if (o && +o.value > 0) btn.appendChild(peopleFace(o));
      btn.appendChild(text);
      btn.insertAdjacentHTML("beforeend", SVG + '<path d="m6 9 6 6 6-6"/></svg>');
      btn.classList.toggle("is-empty", !o || !o.value);
      btn.setAttribute("aria-label", (name || "Pessoa") + ": " + text.textContent);
    };
    var checking = false;
    select.addEventListener("invalid", function () { checking = true; setTimeout(function () { checking = false; }, 0); });
    select.addEventListener("focus", function () { if (!checking) btn.focus(); });
    select.addEventListener("change", paint);
    new MutationObserver(paint).observe(select, { attributes: true, attributeFilter: ["disabled"], childList: true });
    if (select.form) select.form.addEventListener("reset", function () { setTimeout(paint, 0); });
    btn.addEventListener("click", function (e) {
      e.preventDefault();
      if (pickOpen && pickOpen.btn === btn) pickOpen.close(); else openPeople(select, btn, name);
    });
    btn.addEventListener("keydown", function (e) {
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && !pickOpen) { e.preventDefault(); openPeople(select, btn, name); }
    });
    paint();
  }
  function openPeople(select, btn, name) {
    if (pickOpen) pickOpen.close(true);
    var box = document.createElement("div"), typed = "", typedAt = 0;
    box.className = "bp-people-pop"; box.id = "bp-people-" + (++pickCount);
    box.setAttribute("role", "listbox"); box.setAttribute("aria-label", name || "Pessoa");
    Array.prototype.forEach.call(select.options, function (o, i) {
      if (o.disabled || (!o.value && select.required)) return;  // "Escolha" não é uma pessoa
      var item = document.createElement("div"), text = document.createElement("span");
      item.setAttribute("role", "option"); item.setAttribute("aria-selected", i === select.selectedIndex); item.tabIndex = -1; item.dataset.i = i;
      text.textContent = o.text.trim();
      item.appendChild(peopleFace(o)); item.appendChild(text);
      item.insertAdjacentHTML("beforeend", SVG + '<path d="M20 6 9 17l-5-5"/></svg>');
      box.appendChild(item);
    });
    var items = Array.prototype.slice.call(box.children);
    if (!items.length) { var none = document.createElement("p"); none.textContent = "Ninguém para escolher."; box.appendChild(none); }
    var close = function (keep) {
      document.removeEventListener("pointerdown", outside, true);
      window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true);
      box.remove(); pickOpen = null; btn.setAttribute("aria-expanded", "false"); btn.removeAttribute("aria-controls");
      if (!keep) btn.focus();
    };
    var choose = function (item) {
      var changed = select.selectedIndex !== +item.dataset.i;
      select.selectedIndex = +item.dataset.i;
      close();
      if (changed) { select.dispatchEvent(new Event("input", { bubbles: true })); select.dispatchEvent(new Event("change", { bubbles: true })); }
    };
    var outside = function (e) { if (!box.contains(e.target) && !btn.contains(e.target)) close(true); };
    var place = function (e) {
      if (e && e.target && e.target.nodeType === 1 && box.contains(e.target)) return;
      if (!btn.isConnected || !btn.offsetParent) { close(true); return; }
      var r = btn.getBoundingClientRect(), gap = 6;
      box.style.minWidth = Math.max(r.width, 220) + "px";
      var h = box.offsetHeight, top = r.bottom + gap;
      if (top + h > innerHeight - 8) top = r.top - gap - h >= 8 ? r.top - gap - h : Math.max(8, innerHeight - 8 - h);
      box.style.top = top + "px"; box.style.left = Math.max(8, Math.min(r.left, innerWidth - 8 - box.offsetWidth)) + "px";
    };
    box.addEventListener("click", function (e) { var item = e.target.closest("[role=option]"); if (item) choose(item); });
    box.addEventListener("keydown", function (e) {
      var at = items.indexOf(document.activeElement), go = null;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (e.key === "Tab") { close(); return; }
      if ((e.key === "Enter" || (e.key === " " && Date.now() - typedAt > 700)) && at >= 0) { e.preventDefault(); choose(items[at]); return; }
      if (e.key === "ArrowDown") go = Math.min(at + 1, items.length - 1);
      else if (e.key === "ArrowUp") go = Math.max(at - 1, 0);
      else if (e.key === "Home") go = 0;
      else if (e.key === "End") go = items.length - 1;
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
        typed = Date.now() - typedAt > 700 ? e.key : typed + e.key; typedAt = Date.now();
        items.some(function (x, i) { if (x.textContent.toLowerCase().indexOf(typed.toLowerCase()) === 0) { go = i; return true; } return false; });
        e.preventDefault();
      }
      if (go !== null && items[go]) { e.preventDefault(); items[go].focus(); }
    });
    (btn.closest("dialog") || document.body).appendChild(box);
    if (box.showPopover) { box.setAttribute("popover", "manual"); box.showPopover(); }
    pickOpen = { btn: btn, close: close };
    btn.setAttribute("aria-expanded", "true"); btn.setAttribute("aria-controls", box.id);
    place();
    var on = box.querySelector("[aria-selected=true]") || items[0];
    if (on) on.focus({ preventScroll: true });
    if (on && on.offsetTop + on.offsetHeight > box.clientHeight) box.scrollTop = on.offsetTop - box.clientHeight / 2;
    document.addEventListener("pointerdown", outside, true);
    window.addEventListener("resize", place); window.addEventListener("scroll", place, true);
  }
  var whenNative = window.matchMedia && matchMedia("(hover: none) and (pointer: coarse)").matches;

  // copiar um texto ([data-copy]) e máscaras de CPF e telefone ([data-mask]), também dentro das janelas
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-copy]");
    if (!b) return;
    var text = b.dataset.copy, label = b.lastChild, old = b.dataset.copyLabel || label.textContent;
    b.dataset.copyLabel = old;
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).catch(function () { window.prompt("Copie:", text); })
      .finally(function () { label.textContent = "Copiado"; setTimeout(function () { label.textContent = old; }, 2000); });
  });
  var MASKS = {
    cpf: function (d) { d = d.slice(0, 11); return d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d)/, ".$1-$2"); },
    telefone: function (d) { d = d.slice(0, 11); if (d.length <= 2) return d.length ? "(" + d : ""; var n = d.slice(2), cut = d.length === 11 ? 5 : 4; return "(" + d.slice(0, 2) + ") " + (n.length > cut ? n.slice(0, cut) + "-" + n.slice(cut) : n); }
  };
  document.addEventListener("input", function (e) {
    var mask = e.target.dataset && MASKS[e.target.dataset.mask];
    if (mask) e.target.value = mask(e.target.value.replace(/\D/g, ""));
  });
  // 2.0.0-alfa.96: duração da gravação, lida do próprio áudio (só o começo do arquivo é baixado)
  function audioSeconds(url, done) {
    var audio = new Audio(), timer = setTimeout(function () { finish(0); }, 20000), over = false;
    function finish(s) {
      if (over) return;
      over = true; clearTimeout(timer);
      audio.removeAttribute("src"); audio.load();
      done(isFinite(s) && s > 0 ? Math.max(1, Math.round(s)) : 0);
    }
    audio.preload = "metadata";
    audio.addEventListener("loadedmetadata", function () {
      if (isFinite(audio.duration)) { finish(audio.duration); return; }
      audio.addEventListener("durationchange", function () { if (isFinite(audio.duration)) finish(audio.duration); });
      audio.currentTime = 1e7;  // arquivo sem a duração no começo: ir ao fim faz o navegador calcular
    });
    audio.addEventListener("error", function () { finish(0); });
    audio.src = url;
  }
  function clockText(s) {  // igual a telefonia.clock
    var two = function (n) { return (n < 10 ? "0" : "") + n; };
    if (s >= 3600) return Math.floor(s / 3600) + "h" + two(Math.floor(s % 3600 / 60)) + "min";
    return s >= 60 ? Math.floor(s / 60) + "min" + two(s % 60) : s + "s";
  }
  function readRecording(box) {
    var link = box.querySelector("[name=s2_grav]"), keep = box.querySelector("[name=s2_grav_seg]");
    var line = box.querySelector("[data-rec-time]"), text = line.querySelector("span"), url = link.value.trim();
    keep.value = "";
    line.hidden = !/^https?:\/\/\S+$/.test(url);
    if (line.hidden) return;
    text.textContent = "Lendo a duração da ligação…";
    audioSeconds(url, function (s) {
      if (link.value.trim() !== url) return;  // já trocaram o link
      keep.value = s || "";
      text.textContent = s ? "Duração da ligação: " : "Não deu para ler a duração por esse link. Confira se ele abre o áudio direto.";
      if (s) { var b = document.createElement("b"); b.textContent = clockText(s); text.appendChild(b); }
    });
  }
  var recTimer = null;
  document.addEventListener("input", function (e) {
    var box = e.target.name === "s2_grav" && e.target.closest("[data-rec]");
    if (!box) return;
    box.querySelector("[name=s2_grav_seg]").value = "";
    clearTimeout(recTimer);
    recTimer = setTimeout(function () { readRecording(box); }, 400);
  });
  // 2.0.0-alfa.101: duração da reunião gravada; o servidor lê os sites que conhece e o navegador tenta os outros
  function askMinutes(box, on) {  // escondido, o campo não pode ser exigido
    var typed = box.querySelector("[data-rec-min]");
    typed.hidden = !on;
    typed.querySelector("input").disabled = !on || box.querySelector("[name=gravacao]").disabled;
  }
  function readMeeting(box) {
    var link = box.querySelector("[name=gravacao]"), keep = box.querySelector("[name=gravacao_seg]"), url = link.value.trim();
    var line = box.querySelector("[data-rec-time]"), text = line.querySelector("span");
    line.hidden = !/^https:\/\/\S+\.\S+$/.test(url);
    if (line.hidden) { link.setCustomValidity(""); return; }
    text.textContent = "Lendo a duração da reunião…";
    function show(s, tip) {
      if (link.value.trim() !== url) return;  // já trocaram o link
      keep.value = s || 0;  // 0: tentou e não conseguiu
      link.setCustomValidity("");
      askMinutes(box, !s);
      text.textContent = s ? "Duração da reunião: " : tip;
      if (s) { var b = document.createElement("b"); b.textContent = clockText(s); text.appendChild(b); }
    }
    var body = new FormData();
    body.append("csrf_token", document.querySelector('meta[name="csrf-token"]').content);
    body.append("link", url);
    fetch(box.dataset.meetRec, { method: "POST", body: body, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        if (d.segundos || !d.navegador) show(d.segundos, d.aviso);
        else audioSeconds(d.video || url, function (s) { show(s, d.aviso); });
      })
      .catch(function () { show(0, "Não deu para ler a duração agora."); });
  }
  var meetTimer = null;
  document.addEventListener("input", function (e) {
    var box = e.target.name === "gravacao" && e.target.closest("[data-meet-rec]");
    if (!box) return;
    box.querySelector("[name=gravacao_seg]").value = "";
    box.querySelector("[name=gravacao_min]").value = "";
    askMinutes(box, false);
    e.target.setCustomValidity(e.target.value.trim() ? "Aguarde: lendo a duração da reunião." : "");
    clearTimeout(meetTimer);
    meetTimer = setTimeout(function () { readMeeting(box); }, 500);
  });
  // 2.0.0-alfa.96: salvar algo na ficha recarrega a tela; as seções abertas e a posição continuam como estavam
  var SECS = "v2-ficha-secoes";
  function secName(d) { var s = d.querySelector("summary > span:nth-of-type(2)"); return s ? s.textContent.trim() : ""; }
  document.addEventListener("submit", function () {
    var page = document.querySelector(".bp-lead");
    if (!page) return;
    var open = Array.prototype.filter.call(page.querySelectorAll("details.bp-sec"), function (d) { return d.open; }).map(secName);
    try { sessionStorage.setItem(SECS, JSON.stringify({ path: location.pathname, at: Date.now(), y: window.scrollY, open: open })); } catch (err) {}
  }, true);
  (function () {
    var saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(SECS) || "null"); sessionStorage.removeItem(SECS); } catch (err) {}
    if (!saved || saved.path !== location.pathname || Date.now() - saved.at > 60000) return;
    document.querySelectorAll(".bp-lead details.bp-sec").forEach(function (d) { if (saved.open.indexOf(secName(d)) > -1) d.open = true; });
    if (!location.hash) window.scrollTo(0, saved.y);
  })();
  // 2.0.0-alfa.97: seção só para leitura; o lápis do título abre o formulário e Cancelar volta para a leitura
  function secEdit(sec, on) {
    var form = sec.querySelector("[data-sec-form]"), view = sec.querySelector("[data-sec-view]"), pen = sec.querySelector("[data-sec-edit]");
    if (!form) return;
    if (!on) form.reset();
    form.hidden = !on; if (view) view.hidden = on; if (pen) pen.hidden = on;
    if (on) { sec.open = true; var first = form.querySelector("input:not([type=hidden]):not([disabled]), select"); if (first) first.focus(); }
  }
  document.addEventListener("click", function (e) {
    var pen = e.target.closest("[data-sec-edit]"), cancel = !pen && e.target.closest("[data-sec-cancel]");
    if (!pen && !cancel) return;
    e.preventDefault(); e.stopPropagation();  // o lápis fica no summary: não abre nem fecha a seção
    secEdit((pen || cancel).closest("details"), !!pen);
  });
  // 2.0.0-alfa.95: Compareceu pede o link (gravação ou Granola); nos outros resultados o campo some e não é enviado.
  // 2.0.0-alfa.104: "Dei mole, não gravei" dispensa o link
  document.addEventListener("change", function (e) {
    var form = (e.target.name === "resultado" || e.target.name === "sem_gravacao") && e.target.closest(".v2-result, .bp-meet-link");
    var link = form && form.querySelector("[data-held-url]");
    if (!link) return;
    var box = form.querySelector("[data-held-link]"), picked = form.querySelector("[name=resultado]:checked");
    var held = !box || (!!picked && picked.value === "compareceu");  // na ficha, a reunião já é Compareceu
    var none = form.querySelector("[name=sem_gravacao]"), input = link.querySelector("input"), typed = link.querySelector("[data-rec-min]");
    if (box) { box.hidden = !held; none.disabled = !held; }
    link.hidden = none.checked;
    input.disabled = !held || none.checked;
    if (typed) typed.querySelector("input").disabled = input.disabled || typed.hidden;
    if (!input.disabled) input.focus();
  });
  // Reunião não gravada: o lápis mostra o campo, para quando o link aparecer
  document.addEventListener("click", function (e) {
    var pen = e.target.closest("[data-show-link]");
    if (!pen) return;
    var form = pen.closest(".bp-meet").querySelector(".bp-meet-link");
    form.hidden = !form.hidden;
    if (!form.hidden) form.querySelector("input[type=url]").focus();
  });
  function init(root) {
    root.querySelectorAll("[data-audio-clock]").forEach(function (b) {
      audioSeconds(b.dataset.audioClock, function (s) { if (s) b.textContent = clockText(s); });
    });
    root.querySelectorAll("[data-rec]").forEach(function (box) {  // link guardado antes de a duração existir
      if (box.querySelector("[name=s2_grav]").value && !box.querySelector("[name=s2_grav_seg]").value && !box.closest("dialog")) readRecording(box);
    });
    if (!whenNative) root.querySelectorAll("input[type=datetime-local]").forEach(whenField);
    root.querySelectorAll("select[data-people-pick]").forEach(peopleField);
    root.querySelectorAll("[data-wa-where-box]").forEach(function (box) {
      box.hidden = waMobile;
      var sel = box.querySelector("[data-wa-where]"); if (sel) sel.value = waWhere();
    });
    // foto com recorte redondo (Minha conta e a janela da pessoa em Usuários, 2.0.0-alfa.72)
    if (window.bpPhotoEditor) root.querySelectorAll("[data-photo-editor]").forEach(window.bpPhotoEditor);
    // abas (ficha do lead: anotação ou atividade)
    root.querySelectorAll("[data-tabs]").forEach(function (box) {
      var tabs = box.querySelectorAll("[data-tab]");
      tabs.forEach(function (tab) {
        tab.addEventListener("click", function () {
          tabs.forEach(function (t) { var on = t === tab; t.classList.toggle("on", on); t.setAttribute("aria-selected", on ? "true" : "false"); });
          box.querySelectorAll("[data-panel]").forEach(function (p) { p.hidden = p.dataset.panel !== tab.dataset.tab; });
        });
      });
    });
    root.querySelectorAll("[data-tab-go]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var tab = document.querySelector('[data-tab="' + btn.dataset.tabGo + '"]');
        if (!tab) return;
        tab.click(); tab.scrollIntoView({ behavior: "smooth", block: "center" });
        var f = document.querySelector('[data-panel="' + btn.dataset.tabGo + '"] input:not([type=hidden]):not([type=radio])');
        if (f) setTimeout(function () { f.focus(); }, 300);
      });
    });
    // registros: Tudo / Atividades / Anotações / Movimentações
    root.querySelectorAll("[data-hfilter]").forEach(function (chips) {
      var sec = chips.closest("section");
      chips.querySelectorAll("button[data-k]").forEach(function (b) {
        b.addEventListener("click", function () {
          chips.querySelectorAll("button").forEach(function (x) { var on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on ? "true" : "false"); });
          var k = b.dataset.k, any = false;
          sec.querySelectorAll(".bp-tline > li").forEach(function (li) { li.hidden = k !== "all" && li.dataset.k !== k; });
          sec.querySelectorAll(".v2-journey-step").forEach(function (step) {
            var items = step.querySelectorAll(".bp-tline > li"), shown = 0;
            items.forEach(function (li) { if (!li.hidden) shown++; });
            step.hidden = k !== "all" && !shown;
            if (shown) any = true;
          });
          var empty = sec.querySelector("[data-hempty]");
          if (empty) empty.hidden = k === "all" || any;
        });
      });
    });
    // tipo de atividade: a mensagem sugerida só vale para WhatsApp
    root.querySelectorAll("[data-act-type]").forEach(function (box) {
      var form = box.closest("form");
      var sync = function () {
        var c = box.querySelector("input:checked"), wa = c && c.dataset.wa === "1";
        form.querySelectorAll("[data-wa-only]").forEach(function (el) { el.hidden = !wa; });
      };
      box.addEventListener("change", sync); sync();
    });
    // reunião: link da sala só na online; na presencial, o local (Escritório Best: andar e sala; Outro: nome e endereço)
    root.querySelectorAll("[data-schedule]").forEach(function (box) {
      var mode = box.querySelector("[data-mode]");
      if (!mode) return;
      var show = function (el, on) {
        el.hidden = !on;
        el.querySelectorAll("input, select").forEach(function (f) { f.required = on && !f.disabled; });
      };
      var sync = function () {
        var online = mode.value === "online", kind = box.querySelector("[data-place-kind]");
        box.querySelectorAll("[data-link]").forEach(function (el) { show(el, online); });
        box.querySelectorAll("[data-place]").forEach(function (el) { show(el, !online); });
        box.querySelectorAll("[data-place-for]").forEach(function (el) {
          show(el, !online && !!kind && kind.value === el.dataset.placeFor);
        });
      };
      box.addEventListener("change", function (e) { if (e.target === mode || e.target.hasAttribute("data-place-kind")) sync(); });
      mode.addEventListener("change", sync); sync();
    });
    root.querySelectorAll("input[data-digits]").forEach(function (input) {
      input.addEventListener("input", function () { input.value = input.value.replace(/\D/g, "").slice(0, 6); });
    });
    // anexos: nomes dos arquivos escolhidos
    root.querySelectorAll("[data-file-list]").forEach(function (input) {
      input.addEventListener("change", function () {
        var out = document.getElementById(input.dataset.fileList);
        if (out) out.textContent = Array.prototype.map.call(input.files, function (f) { return f.name; }).join(", ");
      });
    });
    // concluir atividade: o resultado escolhido mostra o próximo passo e, em "reunião agendada", os campos da reunião
    root.querySelectorAll("form[data-complete]").forEach(function (form) {
      var meet = form.querySelector("[data-meet-fields]");
      var sync = function () {
        var c = form.querySelector("input[name=resultado]:checked");
        form.querySelectorAll("[data-next-for]").forEach(function (box) { setEnabled(box, !!c && box.dataset.nextFor === c.dataset.res); });
        if (meet) {
          var on = !!c && c.hasAttribute("data-meet");
          setEnabled(meet, on);
          meet.querySelectorAll("[name=quando], [name=closer], [name=email]").forEach(function (f) { f.required = on; });
          var mode = meet.querySelector("[data-mode]"); if (mode) mode.dispatchEvent(new Event("change"));
        }
      };
      form.addEventListener("change", function (e) { if (e.target.name === "resultado") sync(); });
      sync();
    });
    // WhatsApp: modelo → texto com variação; Enviar abre a conversa; Copiar copia o texto
    root.querySelectorAll("form[data-wa-form]").forEach(function (form) {
      var area = form.querySelector("[data-wa-textarea]"), note = form.querySelector("[data-wa-changes]"), how = form.querySelector("[data-wa-how]");
      var gen = function () {
        var c = form.querySelector("input[name=modelo]:checked");
        if (!c) return;
        var v = vary(c.dataset.waText || "");
        area.value = v.text;
        if (note) note.textContent = "Variação automática: " + v.changes + (v.changes === 1 ? " ajuste" : " ajustes") + " em relação ao modelo. Você pode editar antes de enviar.";
      };
      form.addEventListener("change", function (e) { if (e.target.name === "modelo") gen(); });
      var again = form.querySelector("[data-wa-vary]"); if (again) again.addEventListener("click", gen);
      gen();
      form.querySelector("[data-wa-send]").addEventListener("click", function (e) {
        how.value = "enviado";
        var url = form.dataset.waBase + encodeURIComponent(area.value);
        if (waUseApp()) {
          // 2.0.0-alfa.79: abre o app do computador; o registro do envio sai logo depois, para não cortar a abertura
          e.preventDefault();
          waLaunchApp(url);
          setTimeout(function () { form.requestSubmit(); }, 900);
          return;
        }
        var w = waOpenWeb(url);
        if (w === null && !window.confirm("O navegador bloqueou a abertura do WhatsApp. Registrar o envio mesmo assim?")) e.preventDefault();
      });
      form.querySelector("[data-wa-copy]").addEventListener("click", function (e) {
        how.value = "copiado";
        if (navigator.clipboard) {
          e.preventDefault();
          navigator.clipboard.writeText(area.value).then(function () { form.requestSubmit(); }, function () {
            area.select(); window.alert("Não deu para copiar. Selecione o texto e copie manualmente.");
          });
        }
      });
    });
    // cadência: adicionar e remover passos
    root.querySelectorAll("form[data-steps]").forEach(function (form) {
      var body = form.querySelector("[data-steps-body]");
      form.querySelector("[data-step-add]").addEventListener("click", function () {
        var rows = body.querySelectorAll("[data-step]"), last = rows[rows.length - 1], row = last.cloneNode(true);
        row.querySelectorAll("input[name=passo_titulo]").forEach(function (f) { f.value = ""; });
        var day = row.querySelector("input[name=passo_dia]"); day.value = (parseInt(last.querySelector("input[name=passo_dia]").value, 10) || 0) + 1;
        body.appendChild(row); row.querySelector("input[name=passo_titulo]").focus();
      });
      body.addEventListener("click", function (e) {
        var rm = e.target.closest("[data-step-remove]");
        if (!rm) return;
        var rows = body.querySelectorAll("[data-step]");
        if (rows.length > 1) rm.closest("[data-step]").remove(); else rm.closest("[data-step]").querySelector("input[name=passo_titulo]").value = "";
      });
    });
    // mensagens: inserir variável no texto
    root.querySelectorAll("[data-tpl-var]").forEach(function (b) {
      b.addEventListener("click", function () {
        var area = document.querySelector("[data-tpl-text]");
        if (!area) return;
        var s = area.selectionStart || area.value.length;
        area.value = area.value.slice(0, s) + b.dataset.tplVar + area.value.slice(area.selectionEnd || s);
        area.focus(); area.selectionStart = area.selectionEnd = s + b.dataset.tplVar.length;
      });
    });
  }
  init(document);
})();

/* Telefone com máscara (2.0.0-alfa.55): só números, até 11 dígitos; os 2 primeiros são o DDD.
   11 dígitos: (dd) nnnnn-nnnn; 10 dígitos: (dd) nnnn-nnnn. Também a origem "+ Adicionar nova base" do Novo lead. */
(function () {
  function phone(value) {
    var d = String(value || "").replace(/\D/g, "").slice(0, 11);
    if (!d) return "";
    if (d.length <= 2) return "(" + d;
    var ddd = "(" + d.slice(0, 2) + ") ", n = d.slice(2);
    if (d.length <= 6) return ddd + n;
    var cut = d.length === 11 ? 5 : 4;
    return ddd + n.slice(0, cut) + "-" + n.slice(cut);
  }
  document.addEventListener("input", function (e) {
    var el = e.target;
    if (!el.matches || !el.matches("input[data-fone]")) return;
    var masked = phone(el.value);
    if (masked !== el.value) el.value = masked;
  });
  document.addEventListener("keydown", function (e) {
    var el = e.target;
    if (!el.matches || !el.matches("input[data-fone]")) return;
    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !/\d/.test(e.key)) e.preventDefault();
  });
  document.addEventListener("change", function (e) {
    var sel = e.target;
    if (!sel.matches || !sel.matches("select[data-base-origin], select[data-import-base]")) return;
    var box = sel.form && sel.form.querySelector(sel.matches("[data-import-base]") ? "[data-import-new]" : "[data-base-new]");
    if (!box) return;
    var on = sel.value === "nova", input = box.querySelector("input");
    box.hidden = !on; input.disabled = !on; input.required = on;
    if (on) input.focus();
  });
})();

/* Menus de botão (<details class="v2-dropdown">, 2.0.0-alfa.60): fecham ao escolher, ao clicar fora e com Esc */
(function () {
  function closeAll(except) {
    document.querySelectorAll("details.v2-dropdown[open]").forEach(function (d) { if (d !== except) d.open = false; });
  }
  document.addEventListener("click", function (e) {
    var item = e.target.closest(".v2-dropdown-menu a, .v2-dropdown-menu button");
    if (item) { closeAll(); return; }
    closeAll(e.target.closest("details.v2-dropdown"));
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeAll(); });
})();

/* Implantação: arrastar o franqueado entre as semanas (ou escolher a semana no card, que também serve no celular).
   2.0.0-alfa.148: o card acompanha o mouse, os outros deslizam para abrir espaço e ele pousa no lugar. */
(function () {
  // por delegação: vale também depois do filtro e quando a tela é trocada
  var CARD = "[data-onb-board] .onb-card", EASE = "cubic-bezier(.2, .7, .2, 1)";
  var drag = null;
  function board() { return document.querySelector("[data-onb-board]"); }
  function moving() { return document.documentElement.classList.contains("motion-ok"); }
  function weekOf(card) { return card.closest("[data-week]").dataset.week; }
  function recount() {
    board().querySelectorAll("[data-week]").forEach(function (col) {
      var n = col.querySelectorAll(".onb-card").length;
      col.querySelector("[data-count]").textContent = n;
      col.querySelector("[data-empty]").hidden = n > 0;
    });
  }
  // põe o card na semana, na mesma ordem do servidor (prazo mais próximo primeiro); os vizinhos deslizam
  function place(card, week) {
    var target = board().querySelector('[data-week="' + week + '"] [data-drop]');
    if (!target || target === card.parentElement) return;
    var others = Array.prototype.filter.call(board().querySelectorAll(".onb-card"), function (c) { return c !== card; });
    var before = moving() ? others.map(function (c) { return c.getBoundingClientRect().top; }) : null;
    var next = Array.prototype.filter.call(target.querySelectorAll(".onb-card"), function (c) { return c.dataset.order > card.dataset.order; })[0];
    target.insertBefore(card, next || target.querySelector("[data-empty]"));
    recount();
    if (before) others.forEach(function (c, i) {
      var dy = before[i] - c.getBoundingClientRect().top;
      if (dy) c.animate([{ transform: "translateY(" + dy + "px)" }, { transform: "none" }], { duration: 260, easing: EASE });
    });
  }
  function save(card, old) {
    var form = card.querySelector("[data-onb-move]"), week = weekOf(card);
    if (week === old) return;
    form.elements.semana.value = week;
    fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin",
                         headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        if (!r.ok || r.redirected) throw new Error(r.status); // redirecionou: sem permissão ou sessão encerrada
      })
      .catch(function () {
        if (card.isConnected) place(card, old);
        form.elements.semana.value = old;
        window.alert("Não foi possível mover o card. Ele voltou para a semana " + old + ".");
      });
  }
  function mark(col) {
    document.querySelectorAll("[data-onb-board] .is-over").forEach(function (c) { if (c !== col) c.classList.remove("is-over"); });
    if (col) col.classList.add("is-over");
  }
  function start(e) {
    var r = drag.card.getBoundingClientRect(), ghost = drag.card.cloneNode(true);
    drag.on = true;
    drag.dx = drag.x - r.left;
    drag.dy = drag.y - r.top;
    ghost.classList.add("onb-ghost");
    ghost.setAttribute("aria-hidden", "true");
    ghost.inert = true;
    ghost.style.width = r.width + "px";
    ghost.style.height = r.height + "px";
    document.body.appendChild(ghost);
    drag.ghost = ghost;
    drag.card.classList.add("is-dragging");
    document.documentElement.classList.add("is-card-drag");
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
    g.at = "translate(" + (g.px - g.dx) + "px," + (g.py - g.dy) + "px)";
    g.ghost.style.transform = g.at + (moving() ? " scale(1.03) rotate(" + g.tilt.toFixed(2) + "deg)" : "");
    // perto da borda, o quadro rola sozinho
    if (g.px < box.left + 40) board().scrollLeft -= 12; else if (g.px > box.right - 40) board().scrollLeft += 12;
    var under = document.elementFromPoint(g.px, g.py), col = under && under.closest("[data-onb-board] [data-week]");
    mark(col);
    var week = col ? col.dataset.week : g.from;  // fora das colunas, volta para a semana de onde saiu
    if (week !== weekOf(g.card)) place(g.card, week);
    g.frame = requestAnimationFrame(paint);
  }
  function finish(cancel) {
    var g = drag;
    drag = null;
    if (!g || !g.on) return;
    cancelAnimationFrame(g.frame);
    document.documentElement.classList.remove("is-card-drag");
    mark(null);
    function done() { g.ghost.remove(); g.card.classList.remove("is-dragging"); }
    if (!g.card.isConnected) { done(); return; }
    if (cancel) place(g.card, g.from); else save(g.card, g.from);
    if (!moving()) { done(); return; }
    g.card.scrollIntoView({ block: "nearest", inline: "nearest" });
    var r = g.card.getBoundingClientRect();
    var land = g.ghost.animate([{ transform: g.ghost.style.transform || "none" },
                                { transform: "translate(" + r.left + "px," + r.top + "px) scale(1) rotate(0deg)" }],
                               { duration: 260, easing: EASE, fill: "forwards" });
    land.onfinish = land.oncancel = done;
  }
  document.addEventListener("pointerdown", function (e) {
    var card = e.target.closest && e.target.closest(CARD);
    if (!card || e.button !== 0 || e.pointerType === "touch" || e.target.closest("select, button, [data-onb-move]")) return;
    drag = { card: card, x: e.clientX, y: e.clientY, from: weekOf(card), on: false };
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
      document.addEventListener("click", stop, { capture: true, once: true });
      setTimeout(function () { document.removeEventListener("click", stop, true); }, 0);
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
    var card = form.closest(".onb-card"), old = weekOf(card);
    place(card, e.target.value);
    save(card, old);
  });
})();

/* Seletor de opções (bp-seg): a pílula desliza da opção anterior para a nova */
document.addEventListener("click", function (e) {
  var seg = e.target.closest && e.target.closest(".bp-seg"), was = seg && seg.querySelector(".on");
  if (!was || !document.documentElement.classList.contains("motion-ok")) return;
  requestAnimationFrame(function () {
    var now = seg.querySelector(".on");
    if (!now || now === was || !seg.isConnected) return;
    var a = was.getBoundingClientRect(), b = now.getBoundingClientRect();
    try {
      now.animate([{ transform: "translate(" + (a.left - b.left) + "px," + (a.top - b.top) + "px)", width: a.width + "px" },
                   { transform: "none", width: b.width + "px" }],
                  { duration: 320, easing: "cubic-bezier(.2, .7, .2, 1)", pseudoElement: "::before" });
    } catch (err) { /* navegador sem animação de pseudo-elemento: a pílula só troca de lugar */ }
  });
}, true);

/* Cronograma (Gantt): zoom, recolher semanas e as setas das dependências. */
(function () {
  var folds = {};  // semanas recolhidas continuam assim quando a tela é trocada
  document.addEventListener("v2:page", setup);
  setup();
  // a linha de agora anda com o relógio de Brasília: a hora vem do servidor e o navegador só conta o tempo que passou
  function tick() {
    document.querySelectorAll("[data-gantt-today]").forEach(function (line) {
      if (!line.start) line.start = { at: performance.now(), min: +line.dataset.now, left: parseFloat(line.style.left) };
      var total = +line.closest("[data-gantt]").dataset.total, gone = (performance.now() - line.start.at) / 60000;
      var min = Math.floor(line.start.min + gone), left = line.start.left + gone / 1440 * 100 / total;
      if (min >= 1440 && !document.querySelector("dialog[open]")) { window.bpRefresh(location.href); return; }  // virou o dia
      line.style.left = Math.min(left, 100) + "%";
      line.classList.toggle("is-end", left > 92);
      line.firstElementChild.textContent = "Agora " + ("0" + Math.floor(min / 60) % 24).slice(-2) + ":" + ("0" + min % 60).slice(-2);
    });
  }
  setInterval(tick, 20000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) tick(); });
  function setup() {
  var root = document.querySelector("[data-gantt]");
  if (!root) return;
  tick();
  root.querySelectorAll("[data-gantt-group]").forEach(function (g) {
    if (!folds[location.pathname + g.dataset.ganttGroup]) return;
    g.classList.add("is-folded");
    g.querySelector("[data-gantt-fold]").setAttribute("aria-expanded", "false");
  });
  var chart = root.querySelector("[data-gantt-chart]"), scroll = root.querySelector("[data-gantt-scroll]");
  var svg = root.querySelector("[data-gantt-lines]"), zoom = root.querySelector("[data-gantt-zoom]");
  var total = Number(root.dataset.total), NS = "http://www.w3.org/2000/svg";
  function add(d, ends, cls) {
    var p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    p.setAttribute("data-ends", ends);
    if (cls) p.setAttribute("class", cls);
    svg.appendChild(p);
  }
  function lines() {
    svg.textContent = "";
    var box = chart.getBoundingClientRect(), spots = {};
    chart.querySelectorAll("[data-gantt-step]").forEach(function (row) {
      if (!row.offsetParent) return; // semana recolhida
      var r = row.querySelector("[data-gantt-pill]").getBoundingClientRect();
      spots[row.dataset.ganttStep] = { l: r.left - box.left, r: r.right - box.left, y: r.top - box.top + r.height / 2 };
    });
    chart.querySelectorAll("[data-gantt-step]").forEach(function (row) {
      var to = spots[row.dataset.ganttStep];
      if (!to || !row.dataset.deps) return;
      row.dataset.deps.split(",").forEach(function (id) {
        var from = spots[id];
        if (!from) return;
        var out = from.r + 6, into = to.l - 7, ends = " " + id + " " + row.dataset.ganttStep + " ";
        if (into >= out) add("M" + from.r + " " + from.y + "H" + out + "V" + to.y + "H" + into, ends);
        else {
          var mid = to.y + (to.y > from.y ? -16 : 16); // começa antes de a outra acabar: contorna por entre as linhas
          add("M" + from.r + " " + from.y + "H" + out + "V" + mid + "H" + (into - 4) + "V" + to.y + "H" + into, ends);
        }
        add("M" + (to.l - 1) + " " + to.y + "l-7 -4v8z", ends, "seta");
      });
    });
  }
  // com muitas dependências, só as da etapa apontada ficam em destaque
  function focusStep(e) {
    var row = e.target.closest("[data-gantt-step]");
    svg.querySelectorAll("path").forEach(function (p) {
      p.classList.toggle("on", !!row && p.getAttribute("data-ends").indexOf(" " + row.dataset.ganttStep + " ") >= 0);
    });
  }
  chart.addEventListener("mouseover", focusStep);
  chart.addEventListener("focusin", focusStep);
  chart.addEventListener("mouseleave", focusStep);
  var zoomNow = 1, zoomFrame = 0;
  function setZoom(days, slide) {
    zoom.querySelectorAll("button").forEach(function (b) {
      var on = b.dataset.days === String(days);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
    var from = zoomNow, to = Number(days) ? Math.max(total / Number(days), 1) : 1, y = scroll.scrollLeft;
    var today = chart.querySelector("[data-gantt-today]");
    function put(z) { zoomNow = z; chart.style.setProperty("--zoom", z); }
    cancelAnimationFrame(zoomFrame);
    put(to);
    var end = Number(days) ? Math.max((today ? today.offsetLeft : 0) - 80, 0) : 0;
    if (!slide || from === to || !document.documentElement.classList.contains("motion-ok")) { scroll.scrollLeft = end; lines(); return; }
    // as barras deslizam e esticam até o novo zoom, com as setas junto
    var began = performance.now();
    put(from);
    scroll.scrollLeft = y;
    (function step(now) {
      var k = Math.min(Math.max((now - began) / 420, 0), 1), eased = 1 - Math.pow(1 - k, 3);
      put(k === 1 ? to : from + (to - from) * eased);
      scroll.scrollLeft = y + (end - y) * eased;
      lines();
      if (k < 1 && chart.isConnected) zoomFrame = requestAnimationFrame(step);
    })(began);
  }
  var saved = "0";
  try { saved = localStorage.getItem("onb-zoom") || "0"; } catch (e) {}
  if (!zoom.querySelector('[data-days="' + saved + '"]')) saved = "0";
  zoom.hidden = false;
  zoom.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    try { localStorage.setItem("onb-zoom", b.dataset.days); } catch (err) {}
    setZoom(b.dataset.days, true);
  });
  root.addEventListener("click", function (e) {
    var b = e.target.closest("[data-gantt-fold]");
    if (!b) return;
    var group = b.closest("[data-gantt-group]"), folded = group.classList.toggle("is-folded");
    folds[location.pathname + group.dataset.ganttGroup] = folded;
    b.setAttribute("aria-expanded", String(!folded));
    lines();
  });
  setZoom(saved);
  if (window.ResizeObserver) new ResizeObserver(lines).observe(chart); else window.addEventListener("resize", lines);
  // #etapa-12: abre a etapa (volta da anotação e link do perfil)
  var hash = /^#etapa-(\d+)$/.exec(location.hash);
  var link = hash && root.querySelector('[data-gantt-open="' + hash[1] + '"]');
  if (link) { history.replaceState(null, "", location.pathname + location.search); link.click(); }
  }
})();

// Bases de leads → Pipeline SDR (2.0.0-alfa.75): o formulário de Criar cards no Pipeline e a seleção de cards de
// Lead novo para voltar para a base
(function () {
  function num(input) { var n = parseInt(input.value, 10); return isNaN(n) ? 0 : n; }
  function refresh(form) {
    var boxes = form.querySelectorAll('input[name="ddd"]');
    var marked = 0, any = false;
    boxes.forEach(function (b) { if (b.checked) { any = true; marked += Number(b.dataset.count); } });
    var maxEl = form.querySelector("[data-pipe-max]");
    var max = any ? marked : Number(maxEl.dataset.all);
    maxEl.textContent = max.toLocaleString("pt-BR");
    var qty = form.querySelector("[data-pipe-qty]");
    qty.max = max;
    if (num(qty) > max) qty.value = max;
    var yes = form.querySelector('input[name="distribuir"][value="sim"]').checked;
    form.querySelector("[data-pipe-sdrs]").hidden = !yes;
    form.querySelector("[data-pipe-no]").hidden = yes;
    var given = 0;
    form.querySelectorAll("[data-pipe-quota]").forEach(function (q) { given += num(q); });
    var want = num(qty);
    form.querySelector("[data-pipe-given]").textContent = given.toLocaleString("pt-BR");
    form.querySelector("[data-pipe-want]").textContent = want.toLocaleString("pt-BR");
    var ok = want >= 1 && want <= max && (!yes || given === want);
    form.querySelector("[data-pipe-sum]").classList.toggle("is-off", yes && given !== want);
    form.querySelector("[data-pipe-go]").disabled = !ok;
  }
  document.addEventListener("input", function (e) {
    var form = e.target.closest("[data-pipeline-form]");
    if (form && form.querySelector("[data-pipe-qty]")) refresh(form);
  });
  document.addEventListener("change", function (e) {
    var form = e.target.closest("[data-pipeline-form]");
    if (form && form.querySelector("[data-pipe-qty]")) refresh(form);
  });
  document.addEventListener("click", function (e) {
    var form = e.target.closest("[data-pipeline-form]");
    if (form && e.target.closest("[data-pipe-all]")) {
      var qty = form.querySelector("[data-pipe-qty]");
      qty.value = qty.max;
      refresh(form);
      return;
    }
    if (form && e.target.closest("[data-pipe-split]")) {
      var want = num(form.querySelector("[data-pipe-qty]"));
      var quotas = form.querySelectorAll("[data-pipe-quota]");
      quotas.forEach(function (q, i) {
        var n = Math.floor(want / quotas.length) + (i < want % quotas.length ? 1 : 0);
        q.value = n || "";
      });
      refresh(form);
      return;
    }
    // seleção em Lead novo
    var col = e.target.closest(".v2-col");
    if (!col) return;
    function count() {
      var n = col.querySelectorAll("[data-pick-box]:checked").length;
      col.querySelector("[data-pick-count]").textContent = n;
      col.querySelector("[data-pick-go]").disabled = !n;
    }
    function picking(on) {
      col.classList.toggle("is-picking", on);
      col.querySelector("[data-pick-bar]").hidden = !on;
      col.querySelectorAll(".v2-deal-check").forEach(function (l) { l.hidden = !on; });
      if (!on) col.querySelectorAll("[data-pick-box]").forEach(function (b) { b.checked = false; });
      count();
    }
    if (e.target.closest("[data-pick-start]")) { picking(!col.classList.contains("is-picking")); return; }
    if (e.target.closest("[data-pick-stop]")) { picking(false); return; }
    if (e.target.closest("[data-pick-all]")) {
      var boxes = Array.prototype.filter.call(col.querySelectorAll("[data-pick-box]"), function (b) { return !b.disabled; });
      var all = boxes.every(function (b) { return b.checked; });
      boxes.forEach(function (b) { b.checked = !all; });
      count();
      return;
    }
    if (e.target.closest("[data-pick-box]")) { count(); return; }
    var card = e.target.closest("[data-pick-card]");
    if (card && col.classList.contains("is-picking")) {
      e.preventDefault();
      var box = card.previousElementSibling && card.previousElementSibling.querySelector("[data-pick-box]");
      if (box && !box.disabled) { box.checked = !box.checked; count(); }
    }
  }, true);
  function all() {
    document.querySelectorAll("[data-pipeline-form]").forEach(function (form) { if (form.querySelector("[data-pipe-qty]")) refresh(form); });
  }
  document.addEventListener("v2:page", all);
  all();
})();

/* Ligações pela API4COM: botão Ligar, painel da chamada e busca das ligações do Webphone (2.0.0-alfa.82) */
(function () {
  var dock, timer, turn = 0;
  function post(url, data) {
    var body = new FormData();
    Object.keys(data || {}).forEach(function (k) { if (data[k]) body.append(k, data[k]); });
    body.append("csrf_token", document.querySelector('meta[name="csrf-token"]').content);
    return fetch(url, { method: "POST", body: body, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || ""); return j; },
          function () { throw new Error(""); });
      });
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }
  // com a janela do resultado aberta, a chamada aparece dentro dela: atrás, o Desligar ficaria sem clique
  function place() {
    if (!dock) return;
    var slot = document.querySelector("dialog[open] [data-call-live]");
    (slot || document.body).appendChild(dock);
    dock.classList.toggle("in-modal", !!slot);
  }
  document.addEventListener("v2:modal", function () { setTimeout(place, 0); });
  document.addEventListener("close", place, true);
  function openResult(url) {
    var a = el("a");
    a.href = url + "&voltar=" + encodeURIComponent(location.pathname + location.search);
    a.setAttribute("data-modal", "");
    a.hidden = true;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
  // a API4COM disse que ninguém atendeu: já deixa marcado o motivo, se a pessoa ainda não escolheu
  function suggest(call) {
    var form = call.reason && document.querySelector("dialog[open] [data-call-live] ~ form[data-complete]");
    if (!form || form.querySelector("[name=resultado]:checked")) return;
    var opt = form.querySelector('[data-reason="' + call.reason + '"]');
    if (opt) { opt.checked = true; opt.dispatchEvent(new Event("change", { bubbles: true })); }
  }
  function show(title, text, bad, buttons) {
    if (!dock) {
      dock = el("section", "v2-dock");
      dock.setAttribute("role", "status");
      dock.setAttribute("aria-live", "polite");
      place();
    }
    dock.textContent = "";
    dock.appendChild(el("strong", "", title));
    dock.appendChild(el("p", bad ? "is-bad" : "", text));
    var foot = el("div", "v2-dock-foot");
    (buttons || []).forEach(function (b) { foot.appendChild(b); });
    var close = el("button", "btn btn-ghost btn-sm v2-dock-close", "Fechar");
    close.type = "button";
    close.onclick = function () { clearTimeout(timer); turn++; dock.remove(); dock = null; };
    foot.appendChild(close);
    dock.appendChild(foot);
  }
  function time(s) { return Math.floor(s / 60) + ":" + ("0" + s % 60).slice(-2); }
  function draw(call) {
    var buttons = [];
    if (call.finish) {
      var a = el("a", "btn btn-primary btn-sm v2-dock-close", "Registrar resultado");
      a.href = call.finish + "&voltar=" + encodeURIComponent(location.pathname + location.search);
      a.setAttribute("data-modal", "");
      buttons.push(a);
    }
    if (call.hangup) {
      var h = el("button", "btn btn-sm", "Desligar");
      h.type = "button";
      h.onclick = function () {
        h.disabled = true;
        post(call.hangup_url).catch(function (e) { h.disabled = false; dock.querySelector("p").textContent = e.message || "Desligue pelo Webphone."; });
      };
      buttons.push(h);
    }
    show(call.lead || "Ligação", call.label + (call.clock ? " · " + call.clock : "")
      + (call.talking !== null ? " · " + time(call.talking) : ""), false, buttons);
    suggest(call);
  }
  function watch(url, mine, n) {
    clearTimeout(timer);
    timer = setTimeout(function () {
      fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (call) {
          if (mine !== turn) return;
          draw(call);
          if (!call.ended) watch(url, mine, n + 1);
        })
        .catch(function () { if (mine === turn && n < 400) watch(url, mine, n + 5); });
    }, n < 20 ? 3000 : 10000);
  }
  function closeResult() {
    var slot = document.querySelector("dialog[open] [data-call-live]");
    if (slot) slot.closest("dialog").close();
    place();
  }
  var busy = false;
  document.addEventListener("click", function (e) {
    var link = e.target.closest("[data-dial]");
    if (!link || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    if (busy) return;
    busy = true;
    clearTimeout(timer);
    var mine = ++turn;
    link.setAttribute("aria-disabled", "true");
    show("Ligando", "Abrindo o Webphone. Fale por ele quando o lead atender.");
    var failed = false, result = link.dataset.dialResult;
    // 2.0.0-alfa.123: a janela do resultado abre junto com a chamada
    if (result) openResult(result);
    document.addEventListener("v2:modal", function late() {
      document.removeEventListener("v2:modal", late);
      if (failed) setTimeout(closeResult, 0);
    });
    post(link.dataset.dial, { atividade: link.dataset.dialAct })
      .then(function (call) { if (mine === turn) { draw(call); watch(call.url, mine, 0); } })
      .catch(function (err) {
        failed = true;
        closeResult();
        if (mine === turn) show("Não ligou", err.message || "Não deu para confirmar a ligação. Confira o Webphone antes de tentar de novo.", true);
      })
      .then(function () { busy = false; link.removeAttribute("aria-disabled"); });
  });
  var auto = document.querySelector("[data-calls-sync]");
  if (auto) setTimeout(function () { post(auto.dataset.callsSync).catch(function () {}); }, 1500);
  // Gravação a caminho (2.0.0-alfa.121): confere a cada 30 s, por uns 7 minutos, e troca o aviso pelo link sem recarregar
  var waiting = false;
  function waitRecord(n) {
    var waits = [].slice.call(document.querySelectorAll("[data-rec-wait]"));
    waiting = !!waits.length && n <= 14;
    if (!waiting) return;
    setTimeout(function () {
      if (n === 11 && auto) post(auto.dataset.callsSync).catch(function () {});  // o servidor busca a cada 5 minutos
      waits.map(function (w) { return w.dataset.recWait; }).filter(function (u, i, all) { return all.indexOf(u) === i; }).forEach(function (url) {
        fetch(url, { headers: { Accept: "application/json" } }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (call) {
          waits.forEach(function (w) {
            if (w.dataset.recWait !== url || !w.isConnected) return;
            if (call.record) {
              var a = document.createElement("a");
              a.className = "v2-call-link"; a.href = call.record; a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = "Ouvir gravação";
              w.replaceWith(a);
            } else if (call.record_state === "espera") w.lastElementChild.textContent = "Gravação carregando: fica disponível em alguns minutos";
            else if (call.ended) w.remove();  // não atendida: não há gravação
          });
        }).catch(function () {});
      });
      waitRecord(n + 1);
    }, 30000);
  }
  waitRecord(1);
  document.addEventListener("v2:page", function () { if (!waiting) waitRecord(1); });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-calls-now]");
    if (!b) return;
    b.disabled = true;
    post(b.dataset.callsNow, { agora: "1" }).then(function () { window.bpRefresh(location.href); })
      .catch(function (err) { b.disabled = false; show("Ligações", err.message || "Não deu para buscar agora.", true); });
  });
})();
