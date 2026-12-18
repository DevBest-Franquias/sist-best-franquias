// Nova versão: menu lateral recolhível, seções que recolhem (no celular, gaveta que abre pelo botão do topo) e o traço da aba ativa.
(function () {
  var root = document.documentElement;

  var toggle = document.querySelector("[data-side-toggle]");
  if (toggle) {
    var label = function () {
      var mini = root.dataset.side === "mini";
      var text = mini ? "Abrir o menu" : "Recolher o menu";
      toggle.setAttribute("aria-label", text);
      toggle.title = text;
      toggle.setAttribute("aria-expanded", mini ? "false" : "true");
    };
    label();
    toggle.addEventListener("click", function () {
      var mini = root.dataset.side !== "mini";
      if (mini) root.dataset.side = "mini"; else delete root.dataset.side;
      try { localStorage.setItem("v2-side", mini ? "mini" : "open"); } catch (e) {}
      label();
      sections(); // recolhido mostra todos os ícones; aberto volta às seções que a pessoa tinha fechado
    });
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
