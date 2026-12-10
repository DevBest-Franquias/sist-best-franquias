// Tela Fila: data do retorno só quando o resultado é "Retornar em…" e cronômetro do Power Hour.
(function () {
  document.querySelectorAll("form[data-outcome-form]").forEach((form) => {
    const select = form.querySelector("select[name=outcome]");
    const date = form.querySelector("input[name=data]");
    select.addEventListener("change", () => {
      date.hidden = select.value !== "retornar";
      date.required = !date.hidden;
    });
  });

  const box = document.querySelector("[data-power-hour]");
  if (!box) return;
  const KEY = "power-hour-start";
  const BLOCK = 60 * 60 * 1000;
  const clock = box.querySelector("[data-clock]");
  const status = box.querySelector("[data-block-status]");
  const start = box.querySelector("[data-start]");
  const stop = box.querySelector("[data-stop]");
  const today = document.querySelector("[data-calls-today]");
  let timer = null;
  let poller = null;

  const csrf = document.querySelector("meta[name=csrf-token]");
  function post(url) {
    return fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "X-CSRFToken": csrf ? csrf.content : "" } }).then((r) => r.json());
  }
  // bloco rodando no servidor (iniciado em outro aparelho) vale mais que o deste navegador
  if (box.dataset.running) { try { localStorage.setItem(KEY, box.dataset.running); } catch (e) {} }

  function read() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function write(value) { try { value ? localStorage.setItem(KEY, value) : localStorage.removeItem(KEY); } catch (e) {} }

  function refresh(since) {
    const url = box.dataset.progressUrl + (since ? "?desde=" + encodeURIComponent(since) : "");
    fetch(url, { credentials: "same-origin" }).then((r) => r.json()).then((data) => {
      if (today) today.textContent = data.calls_today.toLocaleString("pt-BR");
      if (since) status.textContent = data.calls_in_block + " ligação(ões) neste bloco · " + data.calls_today + " hoje";
    }).catch(() => {});
  }

  function tick() {
    const begin = read();
    if (!begin) return;
    const left = BLOCK - (Date.now() - new Date(begin).getTime());
    if (left <= 0) {
      clock.textContent = "00:00";
      box.classList.remove("is-running");
      box.classList.add("is-done");
      start.hidden = false; stop.hidden = true;
      clearInterval(timer); clearInterval(poller);
      refresh(begin);
      write(null);
      return;
    }
    const m = Math.floor(left / 60000), s = Math.floor((left % 60000) / 1000);
    clock.textContent = String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  }

  function run() {
    box.classList.add("is-running");
    box.classList.remove("is-done");
    start.hidden = true; stop.hidden = false;
    tick();
    timer = setInterval(tick, 1000);
    refresh(read());
    poller = setInterval(() => refresh(read()), 60000);
  }

  start.addEventListener("click", () => {
    write(new Date().toISOString());
    run();
    // o servidor guarda o bloco (e o horário oficial de início) para medir o desempenho depois
    post(box.dataset.startUrl).then((data) => { if (data.started_at) write(data.started_at); }).catch(() => {});
  });
  stop.addEventListener("click", () => {
    post(box.dataset.stopUrl).catch(() => {});
    const begin = read();
    clearInterval(timer); clearInterval(poller);
    write(null);
    refresh(begin);
    box.classList.remove("is-running");
    clock.textContent = "60:00";
    start.hidden = false; stop.hidden = true;
  });
  if (read()) run();
})();
