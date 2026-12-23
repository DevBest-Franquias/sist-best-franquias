// Botão de modo diurno/noturno. A escolha fica salva neste navegador.
document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-theme-toggle]")) return;
  const root = document.documentElement;
  const next = root.dataset.theme === "dark" ? "light" : "dark";
  root.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch (err) { /* modo privado: vale só nesta página */ }
});

// Avisa antes de enviar uma planilha maior que o limite do servidor
// (na Vercel o limite é de ~4 MB por envio).
document.addEventListener("change", (event) => {
  const input = event.target;
  if (!input.matches || !input.matches("input[type=file][data-max-mb]")) return;
  const maxMb = parseFloat(input.dataset.maxMb);
  const file = input.files && input.files[0];
  if (file && maxMb && file.size > maxMb * 1024 * 1024) {
    const sizeMb = (file.size / 1024 / 1024).toFixed(1).replace(".", ",");
    input.setCustomValidity(`Arquivo de ${sizeMb} MB: o limite é ${String(maxMb).replace(".", ",")} MB. Divida a planilha ou salve como .xlsx.`);
  } else {
    input.setCustomValidity("");
  }
  input.reportValidity();
});

// As mensagens somem sozinhas: 5 segundos no sucesso, 8 nas outras (mais, se o texto for longo). Com o mouse em cima, esperam
document.querySelectorAll(".container > [data-flash]").forEach((flash) => {
  const base = flash.classList.contains("flash-success") ? 5000 : 8000;
  const wait = Math.max(base, Math.min(flash.textContent.length * 80, 16000));
  const hide = () => {
    flash.classList.add("is-hiding");
    setTimeout(() => flash.remove(), 400);
  };
  let timer = setTimeout(hide, wait);
  flash.addEventListener("mouseenter", () => clearTimeout(timer));
  flash.addEventListener("mouseleave", () => { clearTimeout(timer); timer = setTimeout(hide, 2000); });
});
