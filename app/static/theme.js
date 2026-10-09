// Botão de modo diurno/noturno. A escolha fica salva neste navegador.
document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-theme-toggle]")) return;
  const root = document.documentElement;
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch (err) { /* modo privado: vale só nesta página */ }
});
