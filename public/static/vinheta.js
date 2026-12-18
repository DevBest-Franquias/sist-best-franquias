// Vinheta do BestPipe logo depois do login (a mesma do protótipo): na tela de login, o envio do formulário marca
// que a vinheta deve tocar e já baixa o vídeo; na primeira tela depois do login, ela toca por cima do sistema
// (com "Pular", Esc e no máximo 9 s). Uma vez por sessão do navegador; sair do sistema libera de novo.
(function () {
  var script = document.currentScript;
  if (!script) return;
  var FLAG = "bestpipe:intro", SEEN = "bestpipe:intro-vista";
  var get = function (k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } };
  var set = function (k, v) { try { if (v === null) sessionStorage.removeItem(k); else sessionStorage.setItem(k, v); } catch (e) {} };
  var portrait = window.matchMedia && window.matchMedia("(orientation: portrait)").matches;
  var src = {
    video: script.dataset[portrait ? "introMobile" : "introDesktop"],
    poster: script.dataset[portrait ? "posterMobile" : "posterDesktop"]
  };
  if (!src.video) return;

  // ---------- tela de login
  var login = document.querySelector("form[data-intro-login]");
  if (login) {
    var preloaded = null;
    var preload = function () {
      if (preloaded || get(SEEN)) return;
      preloaded = document.createElement("video");
      preloaded.muted = true; preloaded.preload = "auto"; preloaded.setAttribute("playsinline", "");
      preloaded.setAttribute("aria-hidden", "true");
      preloaded.style.cssText = "position:fixed;left:-9999px;width:1px;height:1px;opacity:0;pointer-events:none";
      preloaded.src = src.video;
      document.body.appendChild(preloaded);
      new Image().src = src.poster;
    };
    login.addEventListener("focusin", preload, { once: true });
    login.addEventListener("submit", function () {
      if (!get(SEEN)) set(FLAG, "1");
    });
    return;
  }

  // ---------- sair: a próxima entrada toca de novo
  document.querySelectorAll("form[data-logout]").forEach(function (form) {
    form.addEventListener("submit", function () { set(SEEN, null); set(FLAG, null); });
  });

  // ---------- primeira tela depois do login
  if (get(FLAG) !== "1") return;
  set(FLAG, null);
  set(SEEN, "1");
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var overlay = document.createElement("div");
  overlay.className = "intro";
  overlay.innerHTML = '<img class="intro-media" alt="" aria-hidden="true" hidden>' +
    (reduce ? "" : '<video class="intro-media" muted playsinline autoplay preload="auto" aria-hidden="true"></video>') +
    '<button type="button" class="intro-skip">Pular</button>';
  var img = overlay.querySelector("img"), video = overlay.querySelector("video"), skip = overlay.querySelector(".intro-skip");
  img.src = src.poster;
  if (video) { video.muted = true; video.src = src.video; }
  document.body.appendChild(overlay);
  var html = document.documentElement, prevOverflow = html.style.overflow;
  html.style.overflow = "hidden";
  var timers = [], leaving = false, closed = false, started = false;
  var later = function (fn, ms) { timers.push(setTimeout(fn, ms)); };
  var finish = function () {
    if (closed) return;
    closed = true;
    timers.forEach(clearTimeout);
    window.removeEventListener("keydown", onKey, true);
    if (video) { video.pause(); video.removeAttribute("src"); video.load(); }
    overlay.remove();
    html.style.overflow = prevOverflow;
  };
  var leave = function () {
    if (leaving) return;
    leaving = true;
    overlay.classList.add(reduce ? "out-fade" : "out");
    overlay.addEventListener("transitionend", function (e) { if (e.target === overlay && e.propertyName === "opacity") finish(); });
    later(finish, 800);
  };
  var posterThenLeave = function () {
    if (leaving || closed) return;
    if (video) { video.pause(); video.hidden = true; }
    img.hidden = false;
    later(leave, 600);
  };
  var onKey = function (e) { if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); leave(); } };
  window.addEventListener("keydown", onKey, true);
  skip.addEventListener("click", leave);
  later(function () { skip.classList.add("show"); }, 800);
  later(leave, 9000);
  if (!video) { posterThenLeave(); return; }
  video.addEventListener("playing", function () { started = true; }, { once: true });
  video.addEventListener("timeupdate", function () { if (video.duration && video.currentTime >= video.duration - 0.45) leave(); });
  video.addEventListener("ended", leave);
  video.addEventListener("error", posterThenLeave);
  later(function () { if (!started) posterThenLeave(); }, 1500);
  try { var playing = video.play(); if (playing && playing.catch) playing.catch(posterThenLeave); } catch (e) { posterThenLeave(); }
})();
