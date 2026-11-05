// Movimento do sistema:
// 1) entrada de cada página: cards aparecem em sequência, números contam até o valor, barras crescem;
// 2) barra fina no topo enquanto a próxima página carrega;
// 3) "aguarde" com barra nos envios que fazem o sistema trabalhar (importações, recálculos…).
(function () {
  const root = document.documentElement;
  const moving = root.classList.contains("motion");

  // ---------------------------------------------------------------- entrada
  if (moving) {
    const blocks = document.querySelectorAll(
      "main .page-head, main .hero, main .stats > *, main .hero-stats > *, main .card, main .grid > *, " +
      "main .alert-item, main .fila-item, main .focus-strip, main .alerts > *"
    );
    blocks.forEach((el, i) => el.style.setProperty("--enter-delay", Math.min(i, 14) * 52 + "ms"));

    // Números: contam do zero até o valor, mantendo o formato (1.234 · 45% · 3,6x · R$ 12.000)
    const NUMBER = /^(\D*?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(\D*)$/;
    const targets = document.querySelectorAll(
      "main .stat > span:first-child, main .glass-value, main .base-card-total strong, main .fila-goal-main strong, " +
      "main .progress-count, main .progress-value, main .goal-pct, main .pyramid-bar strong"
    );
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    targets.forEach((el, index) => {
      const node = [...el.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
      if (!node) return;
      const text = node.textContent;
      const match = text.trim().match(NUMBER);
      if (!match || text.includes(":")) return;
      const [, prefix, intPart, decPart, suffix] = match;
      const decimals = decPart ? decPart.length : 0;
      const value = parseFloat(intPart.replace(/\./g, "") + (decPart ? "." + decPart : ""));
      if (!isFinite(value) || value === 0) return;
      const lead = text.match(/^\s*/)[0], trail = text.match(/\s*$/)[0];
      const format = (n) => prefix + n.toLocaleString("pt-BR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
      const duration = 1035, delay = Math.min(index, 14) * 40;
      node.textContent = lead + format(0) + trail;
      const start = performance.now() + delay;
      function step(now) {
        const t = Math.min(Math.max((now - start) / duration, 0), 1);
        node.textContent = lead + format(value * ease(t)) + trail;
        if (t < 1) requestAnimationFrame(step);
        else node.textContent = text;
      }
      requestAnimationFrame(step);
    });
  }

  // -------------------------------------------- barra de carregamento da página
  const bar = document.querySelector("[data-nav-progress]");
  let barTimer = null;
  function startBar() {
    if (!bar) return;
    clearTimeout(barTimer);
    barTimer = setTimeout(() => { bar.hidden = false; bar.classList.remove("is-done"); void bar.offsetWidth; bar.classList.add("is-loading"); }, 120);
  }
  function stopBar() {
    clearTimeout(barTimer);
    if (bar) { bar.classList.remove("is-loading"); bar.hidden = true; }
  }
  window.addEventListener("pageshow", () => { stopBar(); hideWait(); });

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
    const href = link.getAttribute("href");
    if (link.target || link.hasAttribute("download") || !href || href.startsWith("#") || href.startsWith("mailto:")
        || href.startsWith("tel:") || link.origin !== location.origin || /\.(csv|xlsx)(\?|$)/.test(link.pathname)) return;
    startBar();
  });

  // ---------------------------------------------------------------- aguarde
  const overlay = document.querySelector("[data-wait-overlay]");
  let waitTimer = null;
  function showWait(form) {
    if (!overlay) return;
    const title = overlay.querySelector("[data-wait-title]");
    const detail = overlay.querySelector("[data-wait-detail]");
    title.textContent = form.dataset.wait || "Aguarde enquanto processamos sua solicitação…";
    detail.textContent = form.dataset.waitDetail || "Isso pode levar alguns segundos. Não feche nem recarregue a página.";
    overlay.hidden = false;
    requestAnimationFrame(() => overlay.classList.add("is-open"));
  }
  function hideWait() {
    clearTimeout(waitTimer);
    if (overlay) { overlay.classList.remove("is-open"); overlay.hidden = true; }
    document.querySelectorAll("[data-wait-locked]").forEach((b) => { b.disabled = false; b.removeAttribute("data-wait-locked"); });
  }

  document.addEventListener("submit", (event) => {
    const form = event.target;
    // espera os onsubmit="return confirm(...)": se a pessoa cancelou, não faz nada
    setTimeout(() => {
      if (event.defaultPrevented) return;
      const method = (form.getAttribute("method") || "get").toLowerCase();
      if (method !== "post" || form.hasAttribute("data-no-wait")) { startBar(); return; }
      form.querySelectorAll("button[type=submit], button:not([type])").forEach((b) => {
        if (!b.disabled) { b.disabled = true; b.setAttribute("data-wait-locked", ""); }
      });
      // envio rápido nem chega a mostrar o aviso; os pesados (data-wait) mostram na hora
      waitTimer = setTimeout(() => showWait(form), form.dataset.wait ? 0 : 400);
      startBar();
    }, 0);
  });
})();
