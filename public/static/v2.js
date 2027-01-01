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
  var POPUP = "[data-area-menu], [data-me-menu], [data-bell], [data-top-menu], .multiselect, .help-pop, .v2-edit-date, [data-pop]";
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

  // 2.0.0-alfa.198: listas de um botão dentro da página ([data-pop]), também nas partes trocadas sem recarregar
  function closePops(except, focus) {
    document.querySelectorAll("details[data-pop][open]").forEach(function (d) {
      if (except && d.contains(except)) return;
      d.open = false;
      if (focus) d.querySelector("summary").focus();
    });
  }
  document.addEventListener("click", function (e) { closePops(e.target); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closePops(null, true); });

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
      var from = form.dataset.liveUrl ? form.dataset.liveUrl + (qs ? "?" + qs : "") : url;  // só o resultado, sem a tela toda
      if (current) current.abort();
      current = window.AbortController ? new AbortController() : null;
      form.classList.add("is-loading");
      area.classList.add("is-loading");
      area.setAttribute("aria-busy", "true");
      fetch(from, { credentials: "same-origin", signal: current && current.signal, headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          var doc = new DOMParser().parseFromString(html, "text/html");
          var fresh = doc.querySelector("[data-live-area]");
          if (!fresh) { location.href = url; return; }
          root.classList.remove("motion");  // atualização não é visita: nada de animar de novo
          document.dispatchEvent(new CustomEvent("v2:swap", { detail: { area: area } }));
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
  // 2.0.0-alfa.183: a tela já estava aberta quando saiu uma versão nova. O conteúdo buscado agora vem da nova, então o
  // visual (CSS) também é trocado antes de mostrar; senão a janela aparece sem formatação.
  function freshStyles(doc) {
    var mine = document.querySelector('meta[name="app-build"]'), other = doc.querySelector('meta[name="app-build"]');
    if (!mine || !other || mine.content === other.content) return Promise.resolve(doc);
    mine.content = other.content;
    return Promise.all(Array.prototype.map.call(document.querySelectorAll('link[rel="stylesheet"][href*="/static/"]'), function (old) {
      return new Promise(function (done) {
        var css = old.cloneNode(), timer = setTimeout(done, 4000);
        css.href = old.href.split("?")[0] + "?v=" + encodeURIComponent(other.content);
        css.onload = function () { clearTimeout(timer); old.remove(); done(); };
        css.onerror = function () { clearTimeout(timer); css.remove(); done(); };
        old.parentNode.insertBefore(css, old.nextSibling);
      });
    })).then(function () { return doc; });
  }
  // Agendar reunião (2.0.0-alfa.189): o closer só se escolhe depois da data e da hora, entre quem tem agenda livre. Sem
  // ninguém livre, o campo avisa e abre a agenda dos closers em calendário; o horário clicado nela volta para o formulário.
  function freeClosers(box) {
    var when = box.querySelector("[name=quando]"), pick = box.querySelector("[data-closer-pick]");
    if (!when || !pick || pick.dataset.free) return;
    pick.dataset.free = "1";
    var note = box.querySelector("[data-closer-note]"), why = box.querySelector("[data-closer-why]"), turn = 0, open = false, last = "";
    var want = pick.dataset.closerWas, base = pick.options[0].text;
    var state = function (text, on) { open = on; pick.innerHTML = '<option value=""></option>'; pick.options[0].text = text; apply(); };
    // a janela de concluir liga e desliga os campos do bloco: aqui o closer continua desligado enquanto não há quem escolher
    var apply = function () { if (!when.disabled) pick.disabled = !open; };
    var say = function (text, bad) { why.textContent = text; note.hidden = !text; note.classList.toggle("is-bad", !!bad); };
    var check = function () {
      if (when.value === last) return;
      last = when.value;
      var mine = ++turn;
      want = pick.value || pick.dataset.closerDraft || want;
      say(""); when.setCustomValidity("");
      if (!last) { state(base, false); return; }
      state("Conferindo a agenda…", false);
      when.setCustomValidity("Aguarde: conferindo a agenda dos closers.");
      fetch(box.dataset.freeUrl + (box.dataset.freeUrl.indexOf("?") > -1 ? "&" : "?") + "quando=" + encodeURIComponent(last), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (a) {
          if (mine !== turn) return;
          when.setCustomValidity("");
          if (!a.options) {
            state(a.closed ? base : "Nenhum closer disponível", false);
            say(a.closed ? a.note : "Nenhum closer disponível nesse horário." + (a.note ? " " + a.note + "." : ""), true);
            when.setCustomValidity(a.closed ? a.note : "Nenhum closer disponível nesse horário. Escolha outro.");
            return;
          }
          state("Escolha", true);
          pick.insertAdjacentHTML("beforeend", a.options);
          if (want && pick.querySelector('option[value="' + want + '"]')) pick.value = want;
          pick.dispatchEvent(new Event("change", { bubbles: true }));
          say(a.note ? a.note + "." : "");
        })
        .catch(function () {
          if (mine !== turn) return;
          last = ""; state(base, false); when.setCustomValidity("Não deu para conferir a agenda. Escolha a data e a hora de novo.");
          say("Não deu para conferir a agenda agora. Escolha a data e a hora de novo.", true);
        });
    };
    when.addEventListener("change", check);
    when.addEventListener("input", function () { if (!when.value) check(); });
    new MutationObserver(function () { if (!when.disabled && pick.disabled === open) apply(); })
      .observe(box, { attributes: true, attributeFilter: ["disabled"], subtree: true });
    if (when.form) when.form.addEventListener("reset", function () { setTimeout(check, 0); });
    box.querySelector("[data-agenda-open]").addEventListener("click", function () {
      agenda(box.dataset.agendaUrl, when.value.slice(0, 10), function (value, closer) {
        if (closer) { want = closer; pick.value = ""; }
        when.value = value;
        when.dispatchEvent(new Event("input", { bubbles: true })); when.dispatchEvent(new Event("change", { bubbles: true }));
      });
    });
    state(base, false);
    check();
  }
  function agenda(url, day, use) {
    var d = document.createElement("dialog"), who = "", turn = 0;
    d.className = "dialog bp-dlg bp-agenda";
    d.setAttribute("aria-label", "Agenda dos closers");
    var filter = function () {
      d.querySelectorAll("[data-ag-who]").forEach(function (b) { var on = b.dataset.agWho === who; b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
      d.querySelectorAll("[data-ag-c]").forEach(function (x) { x.hidden = !!who && x.dataset.agC !== who; });
      d.querySelectorAll("[data-ag-pick]").forEach(function (b) { b.hidden = !!who && b.dataset.agFree.split(",").indexOf(who) < 0; });
    };
    var show = function (iso) {
      var mine = ++turn;
      d.setAttribute("aria-busy", "true");
      fetch(url + (url.indexOf("?") > -1 ? "&" : "?") + "dia=" + iso, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          if (mine !== turn) return;
          d.innerHTML = html; d.removeAttribute("aria-busy"); filter();
          if (!d.open) openDialog(d);
          var col = d.querySelector('[data-ag-d="' + iso + '"]'), area = d.querySelector(".bp-ag-scroll");
          if (col && area) area.scrollLeft = col.offsetLeft - 57;  // no celular, já no dia escolhido
        })
        .catch(function () { d.removeAttribute("aria-busy"); toast([{ text: "Não deu para abrir a agenda dos closers. Tente de novo.", kind: "error" }]); });
    };
    d.addEventListener("click", function (e) {
      var go = e.target.closest("[data-ag-day]"), w = e.target.closest("[data-ag-who]"), pick = e.target.closest("[data-ag-pick]");
      if (go) show(go.dataset.agDay);
      else if (w) { who = w.dataset.agWho; filter(); }
      else if (pick) {
        var free = pick.dataset.agFree.split(",");
        d.close(); use(pick.dataset.agPick, who || (free.length === 1 ? free[0] : ""));
      }
    });
    d.addEventListener("close", function () { d.remove(); });
    document.body.appendChild(d);
    show(day);
  }
  var modalUrl = "";
  function load(url) {
    var d = shared(), again = d.open && url === modalUrl;  // a mesma janela com o conteúdo novo: não anima nem rola
    modalUrl = url;
    var frag = url.indexOf("#") > -1 ? url.slice(url.indexOf("#")) : "";
    fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); url = r.url || url; return r.text(); })
      .then(function (html) { return freshStyles(new DOMParser().parseFromString(html, "text/html")); })
      .then(function (doc) {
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

  // 2.0.0-alfa.256: janela da ligação feita: o Esc não fecha, só salvar o resultado
  function lockedModal() { var d = topModal(); return d && d.querySelector("[data-locked]") ? d : null; }
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var d = lockedModal(), form = d && d.querySelector("form[data-complete]");
    if (!d) return;
    if (form && !e.defaultPrevented) {
      formNote(form, "Classifique a ligação e salve o resultado para fechar esta janela.", "error");
      form.querySelector(".bp-form-note").scrollIntoView({ block: "center" });
    }
    e.preventDefault();
  });
  document.addEventListener("cancel", function (e) { if (e.target === lockedModal()) e.preventDefault(); }, true);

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
  // 2.0.0-alfa.177: o erro de um campo fica embaixo dele, em vermelho, com a borda também; some quando a pessoa corrige
  function clearField(box) {
    box.querySelectorAll(".bp-ferr").forEach(function (n) { n.remove(); });
    box.querySelectorAll("[aria-invalid]").forEach(function (f) { f.removeAttribute("aria-invalid"); f.removeAttribute("aria-describedby"); });
  }
  function fieldNote(form, name, text) {
    var input = form.elements[name], box = input && input.closest && input.closest(".field");
    if (!box) return false;
    clearField(box);
    var note = document.createElement("small");
    note.className = "bp-ferr";
    note.id = "erro-" + name;
    note.setAttribute("role", "alert");
    note.textContent = text;
    box.appendChild(note);
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", note.id);
    input.focus({ preventScroll: true });
    box.scrollIntoView({ block: "nearest" });
    return true;
  }
  ["input", "change"].forEach(function (kind) {
    document.addEventListener(kind, function (e) {
      var box = e.target.getAttribute && e.target.getAttribute("aria-invalid") && e.target.closest(".field");
      if (box && box.querySelector(".bp-ferr")) clearField(box);
    });
  });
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
      if (i.link) { line.classList.add("has-link"); line.addEventListener("click", function () { location.href = i.link; }); }
      box.appendChild(line);
    });
    document.body.appendChild(box);
    if (box.showPopover) { box.setAttribute("popover", "manual"); box.showPopover(); }  // por cima da janela aberta
    box.addEventListener("click", function () { box.remove(); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { box.remove(); }, items.some(function (i) { return i.link; }) ? 15000 : bad ? 9000 : 4500);
  }
  function flashes(from) {
    return Array.prototype.map.call(from.querySelectorAll("[data-flash]"), function (f) {
      var kind = /flash-(\w+)/.exec(f.className);
      return { text: f.textContent.trim(), kind: kind ? kind[1] : "info" };
    });
  }

  // Notificações da pessoa (2.0.0-alfa.167): as novas aparecem num aviso na tela, uma vez em cada navegador, e no número
  // do sino. Com a aba à vista, confere a cada 2 minutos e ao voltar para ela.
  (function () {
    var bell = document.querySelector("details[data-bell][data-new-url]"), checked = Date.now();
    if (!bell) return;
    var KEY = "bp.aviso." + bell.dataset.user;
    function show(items) {
      var last = 0;
      try { last = parseInt(localStorage.getItem(KEY), 10) || 0; } catch (err) { /* sem armazenamento */ }
      var fresh = items.filter(function (n) { return !n.read && n.id > last; }).slice(0, 3);
      if (!fresh.length) return;
      try { localStorage.setItem(KEY, fresh[0].id); } catch (err) { /* sem armazenamento */ }
      toast(fresh.map(function (n) { return { text: n.title, kind: "success", link: n.link }; }));
    }
    function count(n) {
      var badge = bell.querySelector("[data-bell-count]"), button = bell.querySelector("summary");
      if (!n) { if (badge) badge.remove(); }
      else {
        if (!badge) { badge = document.createElement("span"); badge.className = "nav-badge"; badge.setAttribute("data-bell-count", ""); button.appendChild(badge); }
        badge.textContent = n;
      }
      button.setAttribute("aria-label", "Notificações" + (n ? " (" + n + " novas)" : ""));
    }
    function check(wait) {
      if (document.hidden || bell.open || Date.now() - checked < wait) return;
      checked = Date.now();
      fetch(bell.dataset.newUrl, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) { if (data && data.items) { bell.dataset.notices = JSON.stringify(data.items); count(data.count); show(data.items); } }).catch(function () { /* tenta na próxima */ });
    }
    setTimeout(function () { if (!document.querySelector(".v2-toast")) show(JSON.parse(bell.dataset.notices || "[]")); }, 600);
    setInterval(function () { check(110000); }, 120000);
    document.addEventListener("visibilitychange", function () { check(20000); });
    window.bpCheckNotices = check;
  })();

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
      .then(function (html) { return html === null ? null : freshStyles(new DOMParser().parseFromString(html, "text/html")); })
      .then(function (doc) {
        if (doc === null) return;
        var fresh = doc.querySelector("main.v2-page");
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
        document.dispatchEvent(new CustomEvent("v2:swap", { detail: { area: main } }));  // v2-movimento.js guarda onde estava cada item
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
        document.dispatchEvent(new CustomEvent("v2:shown", { detail: { area: main } }));
        toast(notes);
      })
      .catch(function () { location.assign(to.href); });
  }
  window.bpRefresh = refresh;
  window.bpToast = toast;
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
    form.querySelectorAll(".bp-ferr").forEach(function (n) { clearField(n.parentNode); });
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
            if (answer.errors) {
              if (answer.field && fieldNote(form, answer.field, answer.errors.join(" "))) fail(""); else fail(answer.errors.join(" "));
            }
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
  // 2.0.0-alfa.164: Enviar mensagem vai direto ao WhatsApp. O sistema sorteia a variação, preenche e registra o envio; aqui
  // só abre a conversa (app, ou WhatsApp Web para quem escolheu) e atualiza a tela. A aba do Web abre já no clique, senão
  // o navegador bloqueia. Em captura, para rodar antes do envio comum de formulário. data-wa-app: sempre no app do
  // computador, sem olhar a escolha salva (COF gerada).
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.matches || !form.matches("form[data-wa-go]")) return;
    e.preventDefault();
    if (form.dataset.sending) return;
    var app = waMobile || waUseApp() || form.hasAttribute("data-wa-app"), tab = app ? null : window.open("", "bp-whatsapp"), btn = form.querySelector("button[type=submit]") || form.querySelector("button");
    if (!app && !tab) {
      toast([{ text: "O navegador bloqueou a abertura do WhatsApp. Libere os pop-ups deste site e clique de novo.", kind: "error" }]);
      return;
    }
    form.dataset.sending = "1"; btn.disabled = true;
    var fail = function (text) {  // sem texto: só destrava (a próxima tela traz o aviso)
      delete form.dataset.sending; btn.disabled = false;
      try { if (tab && tab.location.href === "about:blank") tab.close(); } catch (err) { /* já era o WhatsApp */ }
      if (text) toast([{ text: text, kind: "error" }]);
    };
    fetch(form.action, { method: "POST", credentials: "same-origin", headers: { "X-Modal-Form": "1" }, body: new URLSearchParams(new FormData(form)) })
      .then(function (r) {
        if (!r.ok || (r.headers.get("Content-Type") || "").indexOf("application/json") !== 0) throw new Error("resposta");
        return r.json();
      })
      .then(function (answer) {
        if (answer.errors) { fail(answer.errors.join(" ")); return; }
        if (!answer.whatsapp) { fail(""); goTo(answer.location, form); return; }
        if (app) waLaunchApp(answer.whatsapp);
        else tab.location.href = "https://web.whatsapp.com/send?" + waQuery(waParts(answer.whatsapp));
        setTimeout(function () { goTo(answer.location, form); }, app ? 900 : 0);  // não corta a abertura do app
      })
      .catch(function () { fail("Não deu para enviar. Confira a internet e tente de novo."); });
  }, true);
  // 2.0.0-alfa.218: janela Enviar mensagem. A escolhida aparece inteira ao lado, para editar; Outra variação troca o texto e
  // as variáveis entram onde está o cursor, já com o valor do lead. Em destaque, as que a mensagem escolhida usa.
  function waWrite(form, step) {
    var c = form.querySelector("input[name=mensagem]:checked"), area = form.querySelector("textarea[name=texto]");
    if (!c) return;
    var all = JSON.parse(c.dataset.waOptions || "[]"), i = step ? ((+c.dataset.at || 0) + step) % all.length : +c.dataset.at || 0;
    var used = (c.dataset.waVars || "").split(" ");
    c.dataset.at = i; area.value = all[i] || ""; area.scrollTop = 0;
    form.querySelector("[data-wa-another]").hidden = all.length < 2;
    form.querySelectorAll("[data-wa-var]").forEach(function (b) { b.classList.toggle("brand", used.indexOf(b.dataset.waVar) >= 0); });
  }
  document.addEventListener("change", function (e) {
    var form = e.target.name === "mensagem" && e.target.closest("form[data-wa-write]");
    if (form) waWrite(form, 0);
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("form[data-wa-write] :is([data-wa-another], [data-wa-var])");
    if (!b) return;
    if (b.hasAttribute("data-wa-another")) { waWrite(b.form, 1); return; }
    var area = b.form.querySelector("textarea[name=texto]");
    var from = area.selectionStart, to = area.selectionEnd;
    area.focus(); area.setRangeText(b.dataset.value, from, to, "end");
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
    input.dataset.when = Date.now();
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
    var min = input.dataset.from || input.min || "", max = input.max || "", now = new Date(), today = isoDay(now);
    if (min) {  // o "agora" de quando a tela abriu, mais o tempo que ela ficou aberta (2.0.0-alfa.242)
      var from = new Date(+new Date(min) + Date.now() - input.dataset.when);
      min = isoDay(from) + "T" + two(from.getHours()) + ":" + two(from.getMinutes());
    }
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
    if (!day && dayOk(isoDay(start))) day = isoDay(start);  // abre já em hoje, com os horários que passaram bloqueados (2.0.0-alfa.244)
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
    var showFree = function () {  // sem horário escolhido, a lista começa no primeiro que ainda dá
      var free = slots.querySelector("button:not(:disabled)");
      if (!time && free && free !== slots.firstChild) slots.scrollTop = free.offsetTop - slots.offsetTop;
    };
    var pickDay = function (iso, focus) {
      day = iso; view = new Date(dayOf(iso).getFullYear(), dayOf(iso).getMonth(), 1);
      paintDays(); paintSlots(); paintFoot(); showFree();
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
    showFree();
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
  // select[data-list] (2.0.0-alfa.199): a mesma lista, sem fotos, para qualquer opção
  function peopleField(select) {
    if (select.dataset.people) return;
    var plain = select.hasAttribute("data-list");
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
      if (o && +o.value > 0 && !plain) btn.appendChild(peopleFace(o));
      btn.appendChild(text);
      btn.insertAdjacentHTML("beforeend", SVG + '<path d="m6 9 6 6 6-6"/></svg>');
      btn.classList.toggle("is-empty", !o || !o.value);
      btn.setAttribute("aria-label", (name || (plain ? "Opção" : "Pessoa")) + ": " + text.textContent);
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
    var box = document.createElement("div"), typed = "", typedAt = 0, plain = select.hasAttribute("data-list");
    box.className = "bp-people-pop" + (plain ? " is-plain" : ""); box.id = "bp-people-" + (++pickCount);
    box.setAttribute("role", "listbox"); box.setAttribute("aria-label", name || (plain ? "Opção" : "Pessoa"));
    Array.prototype.forEach.call(select.options, function (o, i) {
      if (o.disabled || (!o.value && select.required)) return;  // "Escolha" não é uma pessoa
      var item = document.createElement("div"), text = document.createElement("span");
      item.setAttribute("role", "option"); item.setAttribute("aria-selected", i === select.selectedIndex); item.tabIndex = -1; item.dataset.i = i;
      text.textContent = o.text.trim();
      if (!plain) item.appendChild(peopleFace(o));
      item.appendChild(text);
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
      box.style.minWidth = Math.max(r.width, plain ? 180 : 220) + "px";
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

  // Painel do Comercial (2.0.0-alfa.223): gráfico ou tabela em cada análise e o valor ao passar o mouse na barra
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-pn-view]"), box = b && b.closest("[data-pn-views]");
    if (!box) return;
    box.querySelectorAll("[data-pn-view]").forEach(function (x) { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", String(x === b)); });
    box.querySelectorAll("[data-pn-pane]").forEach(function (x) { x.hidden = x.dataset.pnPane !== b.dataset.pnView; });
  });
  var pnTip = null;
  function pnShow(e) {
    var col = e.target.closest && e.target.closest("[data-pn-tip]");
    if (!col) { if (pnTip) pnTip.hidden = true; return; }
    if (!pnTip) { pnTip = document.createElement("div"); pnTip.className = "pn-tipbox"; pnTip.setAttribute("aria-hidden", "true"); document.body.appendChild(pnTip); }
    pnTip.textContent = "";
    col.dataset.pnTip.split("|").forEach(function (t, i) { var n = document.createElement(i ? "div" : "b"); n.textContent = t; pnTip.appendChild(n); });
    pnTip.hidden = false;
    var r = col.getBoundingClientRect(), w = pnTip.offsetWidth, h = pnTip.offsetHeight;
    pnTip.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px";
    pnTip.style.top = (r.top - h - 6 < 8 ? r.top + 24 : r.top - h - 6) + "px";
  }
  ["pointerover", "focusin"].forEach(function (k) { document.addEventListener(k, pnShow); });
  window.addEventListener("scroll", function () { if (pnTip) pnTip.hidden = true; }, true);

  // copiar um texto ([data-copy]) e máscaras de CPF e telefone ([data-mask]), também dentro das janelas
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-copy]");
    if (!b) return;
    var text = b.dataset.copy, label = b.lastChild, old = b.dataset.copyLabel || label.textContent;
    b.dataset.copyLabel = old;
    // data-copy-html (e-mail da COF): cola com a fonte e os links no Outlook e no Gmail; sem suporte, vai só o texto
    var rich = b.dataset.copyHtml && navigator.clipboard && navigator.clipboard.write && window.ClipboardItem;
    var copied = rich ? navigator.clipboard.write([new ClipboardItem({ "text/html": new Blob([b.dataset.copyHtml], { type: "text/html" }), "text/plain": new Blob([text], { type: "text/plain" }) })])
      .catch(function () { return navigator.clipboard.writeText(text); }) : navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject();
    copied.catch(function () { window.prompt("Copie:", text); })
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
  // 2.0.0-alfa.209: as seções vêm fechadas; quem chega por um link para uma delas (reunião, COF, contratos) a encontra aberta
  function openTarget() {
    var sec = /^#[\w-]+$/.test(location.hash) && document.querySelector(".bp-lead details.bp-sec" + location.hash);
    if (sec && !sec.open) { sec.open = true; sec.scrollIntoView({ block: "start" }); }
  }
  openTarget();
  window.addEventListener("hashchange", openTarget);
  // 2.0.0-alfa.97: seção só para leitura; o lápis do título abre o formulário e Cancelar volta para a leitura
  function secEdit(sec, on) {
    var form = sec.querySelector("[data-sec-form]"), view = sec.querySelector("[data-sec-view]"), pen = sec.querySelector("[data-sec-edit]");
    if (!form) return;
    if (!on) { form.reset(); form.querySelectorAll(".bp-ferr").forEach(function (n) { clearField(n.parentNode); }); }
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
    var btn = e.target.closest("[data-show-link], [data-hide-link]");
    if (!btn) return;
    var meet = btn.closest(".bp-meet"), form = meet.querySelector(".bp-meet-link"), url = form.querySelector("input[type=url]");
    form.hidden = btn.hasAttribute("data-hide-link") || !form.hidden;
    if (!form.hidden) { url.focus(); return; }
    form.reset();  // desistiu: o que foi digitado não fica guardado
    url.dispatchEvent(new Event("input", {bubbles: true}));  // apaga a duração lida e o aviso de erro
    meet.querySelector("[data-show-link]").focus();
  });
  // Dashboard TV (2.0.0-alfa.236): as páginas passam sozinhas, os números vêm a cada minuto e a tela cheia não deixa a TV apagar
  function tvBoard(tv) {
    var find = function (name) { return tv.querySelector("[data-tv-" + name + "]"); };
    var turn = (+tv.dataset.seconds || 20) * 1000, at = 0, since = Date.now(), lock = null, jobs = [];
    var pages = function () { return tv.querySelectorAll("[data-tv-page]"); };
    var show = function (n) {
      var all = pages(), dots = find("dots"); at = all.length ? (n + all.length) % all.length : 0; since = Date.now();
      all.forEach(function (p, i) { p.classList.toggle("is-on", i === at); if (i === at) p.removeAttribute("aria-hidden"); else p.setAttribute("aria-hidden", "true"); });
      dots.innerHTML = "";
      if (all.length > 1) all.forEach(function (p, i) {
        var dot = document.createElement("button"); dot.type = "button"; dot.className = i === at ? "is-on" : "";
        dot.setAttribute("aria-label", "Página " + (i + 1)); dot.addEventListener("click", function () { show(i); }); dots.appendChild(dot);
      });
    };
    var tick = function () {
      find("clock").textContent = new Date().toLocaleTimeString("pt-BR", { timeZone: "America/Sao_Paulo", hour: "2-digit", minute: "2-digit" });
      if (pages().length > 1 && Date.now() - since >= turn) show(at + 1);
    };
    var refresh = function () {
      fetch(location.href, { credentials: "same-origin" }).then(function (r) { if (!r.ok) throw new Error("resposta"); return r.text(); }).then(function (html) {
        var fresh = new DOMParser().parseFromString(html, "text/html").querySelector("[data-tv-pages]");
        if (!fresh) throw new Error("sessão");  // caiu no login
        fresh = document.importNode(fresh, true);
        var key = pages()[at] && pages()[at].dataset.tvPage, news = [];
        fresh.querySelectorAll("[data-tv-page]").forEach(function (p, i) {
          p.classList.toggle("is-on", p.dataset.tvPage === key); if (p.dataset.tvPage === key) at = i;
          var gauge = p.querySelector("[data-tv-gauge]"), old = tv.querySelector('[data-tv-page="' + p.dataset.tvPage + '"] [data-tv-gauge]');
          if (gauge && old) { news.push([gauge, gauge.getAttribute("style")]); gauge.setAttribute("style", old.getAttribute("style")); }  // o ponteiro anda do número antigo para o novo
        });
        find("pages").replaceWith(fresh); fresh.getBoundingClientRect();
        news.forEach(function (x) { x[0].setAttribute("style", x[1]); });
        if (!key || !tv.querySelector(".tv-page.is-on")) show(0);
        find("off").hidden = true;
      }).catch(function () { find("off").hidden = false; });
    };
    var awake = function () {
      if (document.fullscreenElement !== tv) { if (lock) lock.release(); lock = null; return; }
      if (navigator.wakeLock) navigator.wakeLock.request("screen").then(function (l) { lock = l; }).catch(function () { /* o aparelho não deixa */ });
    };
    var alive = function (job) { return function () { if (tv.isConnected) job(); else jobs.forEach(clearInterval); }; };  // saiu da tela
    show(0); tick();
    jobs.push(setInterval(alive(tick), 1000), setInterval(alive(refresh), 60000));
    tv.addEventListener("fullscreenchange", awake);
    document.addEventListener("visibilitychange", function () { if (tv.isConnected && !document.hidden) awake(); });
    var full = document.querySelector("[data-tv-full]");
    if (full) full.addEventListener("click", function () { if (tv.requestFullscreen) tv.requestFullscreen(); });
  }
  function init(root) {
    root.querySelectorAll("[data-tv]").forEach(tvBoard);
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
    root.querySelectorAll("select[data-list]").forEach(peopleField);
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
        form.querySelectorAll("[data-wa-only]").forEach(function (el) {
          el.hidden = !wa;
          el.querySelectorAll("select").forEach(function (f) { f.disabled = !wa; });  // escondida, não trava o envio
        });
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
    root.querySelectorAll("[data-free-url]").forEach(freeClosers);
    root.querySelectorAll("[data-email-was]").forEach(function (input) {
      var note = input.parentNode.querySelector("[data-email-note]"), was = input.dataset.emailWas.toLowerCase();
      input.addEventListener("input", function () { var now = input.value.trim().toLowerCase(); note.hidden = !was || !now || now === was; });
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
      var meet = form.querySelector("[data-meet-fields]"), report = form.querySelector("[data-report]");
      var fixed = !!meet && meet.hasAttribute("data-meet-fixed");
      var sync = function () {
        var c = form.querySelector("input[name=resultado]:checked");
        form.querySelectorAll("[data-next-for]").forEach(function (box) { setEnabled(box, !!c && box.dataset.nextFor === c.dataset.res); });
        var demand = function (box, must) { box.classList.toggle("is-must", must); box.querySelector("[data-report-must]").hidden = !must; };
        if (report) {  // 2.0.0-alfa.256: reunião agendada e não desejou seguir pedem a qualificação completa
          var must = !!c && c.hasAttribute("data-qual");
          demand(report, must);
          report.querySelectorAll("[data-qual-req]").forEach(function (f) { f.required = must; });
        }
        if (meet) {
          var on = !!c && c.hasAttribute("data-meet");
          setEnabled(meet, on || fixed && !c);
          if (fixed) {  // nas tentativas da cadência, o agendamento fica sempre à vista; em outro resultado, desligado
            meet.hidden = false;
            meet.classList.toggle("is-off", !!c && !on);
            demand(meet, on);
          }
          meet.querySelectorAll("[name=quando], [name=closer], [name=email]").forEach(function (f) { f.required = on; });
          var mode = meet.querySelector("[data-mode]"); if (mode) mode.dispatchEvent(new Event("change"));
        }
      };
      form.addEventListener("change", function (e) { if (e.target.name === "resultado") { formNote(form, ""); sync(); } });
      sync();
    });
    // atividade da cadência (2.0.0-alfa.268): só aparecem os campos do que foi escolhido
    root.querySelectorAll("form[data-cad-form]").forEach(function (form) {
      var usual = { sdr: "sdr", vendas: "closer", onboarding: "implantador" }, pipe = form.pipeline.value;
      var sync = function () {
        var on = [form.gatilho.value + ":" + form.pipeline.value, form.horario.value, form.responsavel.value];
        if (form.tipo.selectedOptions[0].hasAttribute("data-wa")) on.push("wa");
        if (form.gatilho.value === "atividade") on.push("seq");
        form.querySelectorAll("[data-cad-show]").forEach(function (box) {
          box.hidden = on.indexOf(box.dataset.cadShow) < 0;
          box.querySelectorAll("input, select").forEach(function (f) { f.disabled = box.hidden; });
        });
      };
      form.addEventListener("change", function (e) {
        if (e.target.name === "pipeline") {  // o responsável de sempre acompanha o pipeline
          if (form.responsavel.value === usual[pipe]) { form.responsavel.value = usual[e.target.value]; form.responsavel.dispatchEvent(new Event("change", { bubbles: true })); }
          pipe = e.target.value;
        }
        sync();
      });
      sync();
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

  // 2.0.0-alfa.257: recarregar a página não tira ninguém da classificação da ligação: a janela reabre nesta aba, com o que
  // já estava preenchido. Só reabre se o sistema confirma que a ligação foi feita e segue sem resultado.
  var DUE = "bp.ligacao.pendente";
  function due(value) {
    try {
      if (value === undefined) return JSON.parse(sessionStorage.getItem(DUE) || "null");
      if (value) sessionStorage.setItem(DUE, JSON.stringify(value)); else sessionStorage.removeItem(DUE);
    } catch (err) { /* navegador sem armazenamento: não reabre */ }
    return null;
  }
  function keepDraft(form) {
    var fields = [], back = form.querySelector("[name=voltar]");
    new FormData(form).forEach(function (v, k) { if (k !== "csrf_token" && k !== "voltar") fields.push([k, v]); });
    due({ url: form.getAttribute("action"), back: back ? back.value : "", fields: fields });
  }
  function useDraft(form, fields) {
    var fire = function (f) { ["input", "change"].forEach(function (t) { f.dispatchEvent(new Event(t, { bubbles: true })); }); };
    var put = function (pair) {
      form.querySelectorAll('[name="' + pair[0] + '"]:not(:disabled)').forEach(function (f) {
        if (f.type === "radio") { if (f.value === pair[1] && !f.checked) { f.checked = true; fire(f); } }
        else if (f.value !== pair[1]) { f.value = pair[1]; fire(f); }
      });
    };
    var first = function (p) { return p[0] === "resultado"; };  // o resultado liga os campos dele
    var closer = fields.filter(function (p) { return p[0] === "closer" && p[1]; })[0], pick = form.querySelector("[data-closer-pick]");
    if (closer && pick) pick.dataset.closerDraft = closer[1];  // a lista chega depois de conferir a agenda
    fields.filter(first).forEach(put);
    fields.filter(function (p) { return !first(p) && p[0] !== "closer"; }).forEach(put);
  }
  document.addEventListener("v2:modal", function (e) {
    var form = e.target.querySelector("[data-locked] form[data-complete]"), old = due();
    if (!form) return;
    if (old && old.url === form.getAttribute("action")) useDraft(form, old.fields);
    keepDraft(form);
  });
  ["input", "change"].forEach(function (type) {
    document.addEventListener(type, function (e) {
      var form = e.target.closest && e.target.closest("[data-locked] form[data-complete]");
      if (form) keepDraft(form);
    });
  });
  document.addEventListener("close", function (e) {
    if (e.target.querySelector && e.target.querySelector("[data-locked]")) due(null);
  }, true);
  (function () {
    var old = due();
    if (!old) return;
    var url = old.url + (old.back ? "?voltar=" + encodeURIComponent(old.back) : "");
    fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.text().then(function (html) {
        if (r.ok && html.indexOf("data-locked") > -1) load(url);
        else if (r.ok && r.url.indexOf("/login") < 0) due(null);  // já classificada, ou a ligação não saiu
      }); }).catch(function () {});
  })();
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

/* Levar para o pipeline (2.0.0-alfa.202): a etapa escolhida diz se o card pede SDR ou closer */
document.addEventListener("change", function (e) {
  var sel = e.target;
  if (!sel.matches || !sel.matches("select[data-entry-stage]") || !sel.form) return;
  var funnel = sel.selectedOptions[0].dataset.funnel;
  sel.form.querySelectorAll("[data-entry-for]").forEach(function (box) {
    var on = box.dataset.entryFor === funnel;
    box.hidden = !on;
    box.querySelectorAll("select, input").forEach(function (f) { f.disabled = !on; });
  });
});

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
    // quem já foi abordado só entra na conta com a opção marcada (2.0.0-alfa.171)
    function on(name) { var box = form.querySelector("[data-pipe-" + name + "]"); return !!box && box.checked; }
    var again = on("again"), deal = on("deal");  // deal: negócio aberto no Pipedrive (2.0.0-alfa.175)
    function count(d, base) { return Number(base) + (again ? Number(d.again) : 0) + (deal ? Number(d.deal) : 0); }
    boxes.forEach(function (b) {
      var n = count(b.dataset, b.dataset.count);
      b.disabled = !n;
      if (!n) b.checked = false;
      b.parentNode.querySelector("small").textContent = n.toLocaleString("pt-BR");
      if (b.checked) { any = true; marked += n; }
    });
    var maxEl = form.querySelector("[data-pipe-max]");
    var max = any ? marked : count(maxEl.dataset, maxEl.dataset.all);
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
  // 2.0.0-alfa.260: o resultado só se salva com a ligação terminada e registrada
  var current = null;
  function gate() {
    var slot = document.querySelector("dialog[open] [data-call-live]"), form = slot && slot.parentNode.querySelector("form[data-complete]");
    if (!form) return;
    var state = slot.dataset.callState, mine = current && current.finish && current.finish.split("?")[0] === form.getAttribute("action");
    var wait = mine ? !current.ended : state === "" && busy || state === "on" && !!slot.dataset.callUrl;
    form.querySelector("button[type=submit]").disabled = wait;
    form.querySelector("[data-call-gate]").hidden = !wait;
  }
  document.addEventListener("v2:modal", function () { setTimeout(function () {  // a janela abre logo depois do aviso
    var slot = document.querySelector("dialog[open] [data-call-live]");
    gate();
    if (!slot || !slot.dataset.callUrl || busy || dock) return;
    watch(slot.dataset.callUrl, ++turn, -1);  // página recarregada no meio da ligação: volta a acompanhar
  }, 0); });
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
    current = call;
    gate();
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
    }, n < 0 ? 0 : n < 20 ? 3000 : document.querySelector("dialog[open] [data-call-live]") ? 5000 : 10000);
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
    current = null;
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
    post(link.dataset.dial, { atividade: link.dataset.dialAct || "" })
      .then(function (call) {
        if (mine === turn) { draw(call); watch(call.url, mine, 0); }
        if (link.hasAttribute("data-dial-refresh")) window.bpRefresh(location.href);  // ao lado do telefone: já virou atividade concluída
      })
      .catch(function (err) {
        failed = true;
        closeResult();
        if (mine === turn) show("Não ligou", err.message || "Não deu para confirmar a ligação. Confira o Webphone antes de tentar de novo.", true);
      })
      .then(function () { busy = false; link.removeAttribute("aria-disabled"); });
  });
  // 2.0.0-alfa.208: sem a API4COM, quem liga é o aparelho da pessoa; aqui só fica o registro
  var logging = false;
  document.addEventListener("click", function (e) {
    var link = e.target.closest("[data-dial-log]");
    if (!link || logging) return;
    logging = true;
    post(link.dataset.dialLog).then(function () { window.bpRefresh(location.href); })
      .catch(function (err) { show("Ligação", err.message || "Não deu para registrar a ligação. Agende uma atividade para registrar.", true); })
      .then(function () { setTimeout(function () { logging = false; }, 3000); });
  });
  // 2.0.0-alfa.223: Ligar de uma atividade pelo aparelho: o clique conta como tentativa no Painel
  document.addEventListener("click", function (e) {
    var link = e.target.closest("[data-dial-click]");
    if (link) post(link.dataset.dialClick, { atividade: link.dataset.dialAct }).catch(function () {});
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

// Links que só trocam o conteúdo da mesma tela (mês e dia do calendário) e o relógio do Power Hour (2.0.0-alfa.165).
(function () {
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[data-soft]");
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || !window.bpRefresh) return;
    e.preventDefault();
    window.bpRefresh(a.href);
  });

  var tick = null, poll = null;
  function clock() {
    clearInterval(tick); clearInterval(poll);
    var el = document.querySelector("[data-power-left]");
    if (!el) return;
    var end = Date.now() + Number(el.dataset.powerLeft) * 1000;
    tick = setInterval(function () {
      var left = Math.max(Math.round((end - Date.now()) / 1000), 0);
      el.textContent = String(Math.floor(left / 60)).padStart(2, "0") + ":" + String(left % 60).padStart(2, "0");
      if (left) return;
      clearInterval(tick); clearInterval(poll);
      var done = function () { window.bpToast([{ text: "Power Hour concluído: 60 minutos.", kind: "success" }]); };
      if (document.querySelector("dialog[open]")) done(); else window.bpRefresh(location.href).then(done);
    }, 1000);
    poll = setInterval(function () {
      if (document.hidden) return;
      fetch(el.dataset.powerUrl, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (now) {
        var out = document.querySelector("[data-power-count]");
        if (!out || now.calls === undefined) return;
        out.textContent = now.calls + (now.calls === 1 ? " ligação · " : " ligações · ") + now.answered + (now.answered === 1 ? " conversa" : " conversas");
      }).catch(function () {});
    }, 60000);
  }
  document.addEventListener("v2:page", clock);
  clock();
})();

/* Pagamento, na ficha do lead (2.0.0-alfa.205). input[data-money]: só números, dos centavos para a frente (150000 vira R$ 1.500,00) */
(function () {
  function money(text) {
    var d = text.replace(/\D/g, "").replace(/^0+/, "").slice(0, 11);
    while (d.length < 3) d = "0" + d;
    return "R$ " + d.slice(0, -2).replace(/\B(?=(\d{3})+$)/g, ".") + "," + d.slice(-2);
  }
  document.addEventListener("input", function (e) {
    var el = e.target;
    if (!el.matches || !el.matches("input[data-money]")) return;
    var digits = el.value.replace(/\D/g, ""), erased = (e.inputType || "").indexOf("delete") === 0;
    if (!digits || (erased && !+digits)) { el.value = ""; return; }
    var after = el.value.slice(el.selectionEnd).replace(/\D/g, "").length;  // o cursor fica antes dos mesmos algarismos
    el.value = money(digits);
    var at = el.value.length;
    while (after > 0 && at > 3) { at -= 1; if (/\d/.test(el.value.charAt(at))) after -= 1; }
    if (at > 3 && /\D/.test(el.value.charAt(at - 1))) at -= 1;  // antes do ponto ou da vírgula: Backspace apaga o algarismo
    el.setSelectionRange(at, at);
  });
  document.addEventListener("keydown", function (e) {
    var el = e.target;
    if (!el.matches || !el.matches("input[data-money]")) return;
    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !/\d/.test(e.key)) e.preventDefault();
  });
  function entry(form) {
    var box = form && form.querySelector("[data-pay-in]"), on = box && form.querySelector("[name=pag_entrada]:checked");
    if (box) box.hidden = !(on && on.value === "Sim");
  }
  function cents(el) { var d = el.value.replace(/\D/g, ""); return d ? +d : null; }
  // quanto dá cada parcela (2.0.0-alfa.217), o mesmo texto de pagamento.por_parcela
  function each(total, n, way) {
    if (!total || !n) return "";
    if (way.indexOf("gradativo") >= 0) return "Em média " + money(String(Math.round(total / n))) + " por parcela";
    var base = Math.floor(total / n), extra = total % n;
    return extra ? (n - 1) + "x de " + money(String(base)) + " e a última de " + money(String(base + extra)) : n + "x de " + money(String(base));
  }
  // o restante é o negociado menos a entrada (2.0.0-alfa.216); sem o negociado, continua digitado à mão
  function rest(form) {
    if (!form || !form.querySelector("[data-pay-in]")) return true;
    var field = function (name) { return form.querySelector('[name="' + name + '"]'); };
    var total = cents(field("pag_negociado_valor")), left = field("pag_restante_valor");
    var on = form.querySelector("[name=pag_entrada]:checked"), paid = on && (on.value === "Sim" ? cents(field("pag_entrada_valor")) : 0);
    var over = total !== null && paid !== null && paid > total;
    if (total !== null) left.value = on && paid !== null && !over ? money(String(total - paid)) : "";
    left.readOnly = total !== null;
    form.querySelector("[data-pay-calc]").hidden = total === null;
    form.querySelector("[data-pay-over]").hidden = !over;
    form.querySelector("[data-pay-rest]").hidden = !!left.value && cents(left) === 0;
    form.querySelectorAll("[data-pay-parts]").forEach(function (box) {
      var key = "pag_" + box.dataset.payParts, way = field(key + "_forma").value, line = box.querySelector("[data-pay-each]");
      box.hidden = way.indexOf("parcelado") < 0 || (key === "pag_restante" && !!left.value && cents(left) === 0);
      line.textContent = box.hidden ? "" : each(cents(field(key + "_valor")), +field(key + "_parcelas").value, way);
      line.hidden = !line.textContent;
    });
    return !over;
  }
  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[name=pag_negociado_valor], [name=pag_entrada_valor], [name=pag_restante_valor]")) rest(e.target.form);
  });
  document.addEventListener("submit", function (e) {
    if (rest(e.target)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    e.target.querySelector("[name=pag_entrada_valor]").focus();
  }, true);
  document.addEventListener("change", function (e) {
    if (/^pag_(entrada|restante)_(forma|parcelas)$/.test(e.target.name || "")) rest(e.target.form);
    if (e.target.name !== "pag_entrada") return;
    entry(e.target.form);
    rest(e.target.form);
    var first = e.target.value === "Sim" && e.target.form.querySelector("[data-pay-in] input");
    if (first) first.focus();
  });
  document.addEventListener("reset", function (e) { setTimeout(function () { entry(e.target); rest(e.target); }, 0); });
})();
