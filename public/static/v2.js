// Nova versão: menu lateral recolhível e o traço da aba ativa que desliza da aba anterior até a nova.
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
    });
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
