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
    sections(); // só ícones mostra todos; aberto volta às seções que a pessoa tinha fechado
  };
  var setWidth = function (w, save) {
    w = Math.round(Math.min(Math.max(w, MIN_W), maxW()));
    root.style.setProperty("--v2-side-saved", w + "px");
    if (save) { try { localStorage.setItem("v2-side-w", String(w)); } catch (e) {} }
    return w;
  };
  var describe = function () {
    if (!handle) return;
    var mini = root.dataset.side === "mini";
    handle.setAttribute("aria-valuemin", String(MINI_W));
    handle.setAttribute("aria-valuemax", String(maxW()));
    handle.setAttribute("aria-valuenow", String(mini ? MINI_W : currentW()));
    handle.setAttribute("aria-valuetext", mini ? "Só ícones" : currentW() + " pixels");
  };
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

  // seções do menu que recolhem e abrem (a escolha fica salva no navegador)
  var SEC_KEY = "v2-secoes-fechadas";
  var secs = document.querySelectorAll(".v2-nav details[data-sec]");
  var restoring = false;
  var closedList = function () {
    try { var v = JSON.parse(localStorage.getItem(SEC_KEY) || "[]"); return Array.isArray(v) ? v : []; } catch (e) { return []; }
  };
  var sections = function () {
    restoring = true;
    var mini = root.dataset.side === "mini", closed = closedList();
    secs.forEach(function (d) { d.open = mini || d.classList.contains("is-active") || closed.indexOf(d.dataset.sec) < 0; });
    setTimeout(function () { restoring = false; }, 0);
  };
  secs.forEach(function (d) {
    var head = d.querySelector("summary");
    if (head) head.addEventListener("click", function (e) { if (root.dataset.side === "mini") e.preventDefault(); });
    d.addEventListener("toggle", function () {
      if (restoring || root.dataset.side === "mini") return;
      var closed = closedList().filter(function (id) { return id !== d.dataset.sec; });
      if (!d.open) closed.push(d.dataset.sec);
      try { localStorage.setItem(SEC_KEY, JSON.stringify(closed)); } catch (e) {}
    });
  });

  // celular: gaveta do menu
  var openBtn = document.querySelector("[data-menu-open]");
  var scrim = document.querySelector(".v2-scrim");
  var side = document.getElementById("v2-menu");
  var setMenu = function (open) {
    if (open) root.dataset.menu = "open"; else delete root.dataset.menu;
    if (scrim) scrim.hidden = !open;
    if (openBtn) openBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && side) { var here = side.querySelector(".v2-item.is-active") || side.querySelector("a"); if (here) here.focus({ preventScroll: true }); }
  };
  if (openBtn) openBtn.addEventListener("click", function () { setMenu(true); });
  document.querySelectorAll("[data-menu-close]").forEach(function (el) { el.addEventListener("click", function () { setMenu(false); if (openBtn) openBtn.focus(); }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && root.dataset.menu === "open") { setMenu(false); if (openBtn) openBtn.focus(); } });
  // a tela aberta fica visível no menu (menu longo)
  var current = side && side.querySelector(".v2-item.is-active");
  if (current && side.scrollHeight > side.clientHeight) {
    var top = current.getBoundingClientRect().top - side.getBoundingClientRect().top;
    if (top > side.clientHeight - 120) side.scrollTop = top - side.clientHeight / 2;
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
  var animate = root.classList.contains("motion") && from && typeof from.left === "number";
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
