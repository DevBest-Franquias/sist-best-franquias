// Botão de olho nos campos de senha: mostra o que foi digitado para conferir e esconde de novo.
(function () {
  var EYE = '<svg class="icon" xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg class="icon" xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/></svg>';
  document.addEventListener("v2:page", setup);
  setup();
  function setup() { document.querySelectorAll('input[type="password"]').forEach(function (input) {
    if (input.closest(".pw-field")) return;
    var wrap = document.createElement("span");
    wrap.className = "pw-field";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var button = document.createElement("button");
    button.type = "button";
    button.className = "pw-toggle";
    var paint = function () {
      var shown = input.type === "text";
      button.innerHTML = shown ? EYE_OFF : EYE;
      button.setAttribute("aria-label", shown ? "Esconder a senha" : "Mostrar a senha");
      button.title = shown ? "Esconder a senha" : "Mostrar a senha";
      button.setAttribute("aria-pressed", shown ? "true" : "false");
    };
    paint();
    button.addEventListener("click", function () {
      var end = input.selectionEnd;
      input.type = input.type === "password" ? "text" : "password";
      paint();
      input.focus();
      try { input.setSelectionRange(end, end); } catch (e) {}
    });
    wrap.appendChild(button);
    // ao enviar, volta a esconder (o navegador não guarda a senha visível no histórico do campo)
    if (input.form) input.form.addEventListener("submit", function () { input.type = "password"; });
  }); }
})();
