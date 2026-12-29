// Minha conta: foto de perfil com recorte redondo. A pessoa escolhe a imagem, arrasta para enquadrar e ajusta o zoom;
// ao salvar, o navegador manda só o quadrado recortado (320 × 320, JPEG) num campo do formulário (data URL).
// 2.0.0-alfa.72: vira uma função (window.bpPhotoEditor) para servir também à janela da pessoa em Usuários.
(function () {
function setup(box) {
  if (!box || box.dataset.photoReady) return;
  box.dataset.photoReady = "1";
  var input = box.querySelector("[data-photo-input]");
  var form = box.querySelector("[data-photo-form]");
  var crop = box.querySelector("[data-photo-crop]");
  var canvas = box.querySelector("[data-photo-canvas]");
  var zoom = box.querySelector("[data-photo-zoom]");
  var data = box.querySelector("[data-photo-data]");
  var error = box.querySelector("[data-photo-error]");
  var ctx = canvas.getContext("2d");
  var OUT = 320, MAX_MB = 15;
  var img = null, scale = 1, base = 1, x = 0, y = 0; // x, y: centro da imagem em relação ao centro do recorte (px do canvas)

  var fail = function (text) { error.textContent = text; error.hidden = !text; };
  var size = function () { return canvas.width; };
  // a imagem sempre cobre o círculo inteiro: o deslocamento fica dentro do que sobra
  var clamp = function () {
    var w = img.width * base * scale, h = img.height * base * scale, s = size();
    var mx = Math.max(0, (w - s) / 2), my = Math.max(0, (h - s) / 2);
    x = Math.min(mx, Math.max(-mx, x));
    y = Math.min(my, Math.max(-my, y));
  };
  var draw = function (target, side) {
    var c = target.getContext("2d"), k = side / size();
    var w = img.width * base * scale * k, h = img.height * base * scale * k;
    c.fillStyle = "#fff";
    c.fillRect(0, 0, side, side);
    c.imageSmoothingQuality = "high";
    c.drawImage(img, side / 2 + x * k - w / 2, side / 2 + y * k - h / 2, w, h);
  };
  var render = function () { clamp(); draw(canvas, size()); };

  input.addEventListener("change", function () {
    var file = input.files && input.files[0];
    fail("");
    if (!file) return;
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) { fail("Escolha uma imagem JPG, PNG ou WebP."); input.value = ""; return; }
    if (file.size > MAX_MB * 1024 * 1024) { fail("Imagem maior que " + MAX_MB + " MB. Escolha uma menor."); input.value = ""; return; }
    var reader = new FileReader();
    reader.onload = function () {
      var next = new Image();
      next.onload = function () {
        img = next;
        base = size() / Math.min(img.width, img.height); // zoom 1: o lado menor preenche o círculo
        scale = 1; x = 0; y = 0; zoom.value = "1";
        form.hidden = false;
        var kept = box.querySelector("[data-photo-kept]"), label = box.querySelector("[data-photo-label]");
        if (kept) kept.remove();
        if (label) label.textContent = "Trocar foto";
        render();
        crop.focus();
      };
      next.onerror = function () { fail("Não deu para abrir essa imagem. Tente outra."); };
      next.src = reader.result;
    };
    reader.readAsDataURL(file);
  });

  zoom.addEventListener("input", function () { if (!img) return; scale = parseFloat(zoom.value) || 1; render(); });

  // arrastar com o mouse ou o dedo (em px da tela, convertidos para px do canvas)
  var drag = null;
  crop.addEventListener("pointerdown", function (e) {
    if (!img) return;
    drag = { id: e.pointerId, sx: e.clientX, sy: e.clientY, x: x, y: y, k: size() / crop.getBoundingClientRect().width };
    crop.setPointerCapture(e.pointerId);
    crop.classList.add("is-dragging");
  });
  crop.addEventListener("pointermove", function (e) {
    if (!drag || e.pointerId !== drag.id) return;
    x = drag.x + (e.clientX - drag.sx) * drag.k;
    y = drag.y + (e.clientY - drag.sy) * drag.k;
    render();
  });
  var stop = function () { drag = null; crop.classList.remove("is-dragging"); };
  crop.addEventListener("pointerup", stop);
  crop.addEventListener("pointercancel", stop);
  crop.addEventListener("wheel", function (e) {
    if (!img) return;
    e.preventDefault();
    scale = Math.min(4, Math.max(1, scale * (e.deltaY < 0 ? 1.08 : 1 / 1.08)));
    zoom.value = String(scale);
    render();
  }, { passive: false });
  // teclado: setas movem, + e − mudam o zoom
  crop.addEventListener("keydown", function (e) {
    if (!img) return;
    var step = e.shiftKey ? 40 : 10, used = true;
    if (e.key === "ArrowLeft") x -= step;
    else if (e.key === "ArrowRight") x += step;
    else if (e.key === "ArrowUp") y -= step;
    else if (e.key === "ArrowDown") y += step;
    else if (e.key === "+" || e.key === "=") { scale = Math.min(4, scale + 0.1); zoom.value = String(scale); }
    else if (e.key === "-") { scale = Math.max(1, scale - 0.1); zoom.value = String(scale); }
    else used = false;
    if (used) { e.preventDefault(); render(); }
  });

  // no primeiro acesso (data-photo-needed) o recorte fica dentro do formulário da página, e a foto é obrigatória
  var needed = box.hasAttribute("data-photo-needed"), cancel = box.querySelector("[data-photo-cancel]");
  (needed ? box.closest("form") : form).addEventListener("submit", function (e) {
    if (!img) {
      if (needed && data.value) return; // já escolhida na tentativa anterior
      e.preventDefault();
      if (needed) { fail("Escolha a sua foto para continuar."); input.focus(); }
      return;
    }
    var out = document.createElement("canvas");
    out.width = out.height = OUT;
    draw(out, OUT);
    data.value = out.toDataURL("image/jpeg", 0.88);
  });
  if (cancel) cancel.addEventListener("click", function () {
    img = null; form.hidden = true; input.value = ""; data.value = ""; fail("");
  });
}
window.bpPhotoEditor = setup;
document.querySelectorAll("[data-photo-editor]").forEach(setup);
})();
