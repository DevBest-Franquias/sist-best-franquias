// Editor do formulário de qualificação da COF (tela Formulário). Mesmo comportamento do editor do envio-cof:
// seções e perguntas que sobem, descem, duplicam e saem; tipos de resposta; opções; perguntas que só aparecem
// conforme a resposta de outra; prévia da página do candidato; publicar cria uma versão nova.
(function () {
  var raiz = document.getElementById("fe");
  if (!raiz) return;
  var cfg = JSON.parse(document.getElementById("fe-dados").textContent);
  var ICON = cfg.icones, TIPOS = cfg.tipos, COM_OPCOES = {escolha_unica: 1, caixas_selecao: 1, lista_suspensa: 1};
  var inicial = JSON.stringify(cfg.estrutura);
  var e = JSON.parse(inicial);
  var aberta = null, aba = "editar", msg = null, enviando = false;

  function novoId(prefixo) {
    var a = window.crypto && crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "").slice(0, 10)
      : Math.random().toString(36).slice(2, 12);
    return prefixo + "_" + a;
  }
  function temOpcoes(t) { return !!COM_OPCOES[t]; }
  function perguntas() { return e.secoes.reduce(function (l, s) { return l.concat(s.perguntas); }, []); }
  function localizar(id) {
    for (var si = 0; si < e.secoes.length; si++) {
      var pi = e.secoes[si].perguntas.findIndex(function (p) { return p.id === id; });
      if (pi >= 0) return {si: si, pi: pi};
    }
    return null;
  }
  function soltarCondicoes(perguntaId, opcao) {
    perguntas().forEach(function (q) {
      if (q.condicao && q.condicao.perguntaId === perguntaId && (opcao === undefined || q.condicao.opcao === opcao)) {
        q.condicao = null;
      }
    });
  }
  function alterado() { return JSON.stringify(e) !== inicial; }

  // --- DOM ---
  function h(tag, attrs, filhos) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v;
      else if (k.slice(0, 2) === "on") n.addEventListener(k.slice(2), v);
      else if (k === "value") n.value = v;
      else if (k === "checked") n.checked = v;
      else n.setAttribute(k, v === true ? "" : v);
    });
    (filhos || []).forEach(function (f) { if (f !== null && f !== undefined && f !== false) n.append(f); });
    return n;
  }
  function botaoIcone(icone, rotulo, acao, opts) {
    opts = opts || {};
    return h("button", {type: "button", class: "v2-fe-ib" + (opts.perigo ? " is-danger" : "") + (opts.cls ? " " + opts.cls : ""),
      title: rotulo, "aria-label": rotulo, disabled: !!opts.disabled, html: ICON[icone], onclick: acao});
  }
  function mudou(rerender) { msg = null; if (rerender) render(); else barra(); }
  function campo(rotulo, input, dica) {
    return h("label", {class: "field v2-fe-field"}, [h("span", {}, [rotulo]), input, dica ? h("small", {class: "muted"}, [dica]) : null]);
  }

  // --- ações ---
  function moverSecao(si, d) {
    var alvo = si + d; if (alvo < 0 || alvo >= e.secoes.length) return;
    var t = e.secoes[si]; e.secoes[si] = e.secoes[alvo]; e.secoes[alvo] = t; mudou(true);
  }
  function excluirSecao(si) {
    var s = e.secoes[si];
    if (e.secoes.length === 1) return;
    if (s.perguntas.length && !confirm('Excluir a seção "' + (s.titulo || si + 1) + '" e as ' + s.perguntas.length + " perguntas dela?")) return;
    e.secoes.splice(si, 1);
    s.perguntas.forEach(function (p) { soltarCondicoes(p.id); });
    mudou(true);
  }
  function novaPergunta() { return {id: novoId("p"), titulo: "", tipo: "texto_curto", obrigatoria: false}; }
  function adicionarSecao() {
    var p = novaPergunta();
    e.secoes.push({id: novoId("s"), titulo: "Nova seção", perguntas: [p]}); aberta = p.id; mudou(true);
  }
  function adicionarPergunta(si) { var p = novaPergunta(); e.secoes[si].perguntas.push(p); aberta = p.id; mudou(true); }
  function duplicarPergunta(id) {
    var l = localizar(id); if (!l) return;
    var o = e.secoes[l.si].perguntas[l.pi];
    var c = JSON.parse(JSON.stringify(o)); c.id = novoId("p"); c.titulo = o.titulo + " (cópia)";
    e.secoes[l.si].perguntas.splice(l.pi + 1, 0, c); aberta = c.id; mudou(true);
  }
  function excluirPergunta(id) {
    var l = localizar(id); if (!l) return;
    var p = e.secoes[l.si].perguntas[l.pi];
    var dep = perguntas().filter(function (q) { return q.condicao && q.condicao.perguntaId === id; }).length;
    var aviso = dep ? " " + dep + " pergunta(s) que dependem dela vão passar a aparecer sempre." : "";
    if (!confirm('Excluir a pergunta "' + (p.titulo || "sem texto") + '"?' + aviso)) return;
    e.secoes[l.si].perguntas.splice(l.pi, 1); soltarCondicoes(id); mudou(true);
  }
  // Move uma posição; no começo ou no fim da seção, passa para a seção vizinha.
  function moverPergunta(id, d) {
    var l = localizar(id); if (!l) return;
    var lista = e.secoes[l.si].perguntas, p = lista.splice(l.pi, 1)[0], alvo = l.pi + d;
    if (alvo >= 0 && alvo <= lista.length && !(d === 1 && l.pi === lista.length)) lista.splice(alvo, 0, p);
    else if (d === -1 && l.si > 0) e.secoes[l.si - 1].perguntas.push(p);
    else if (d === 1 && l.si < e.secoes.length - 1) e.secoes[l.si + 1].perguntas.unshift(p);
    else lista.splice(l.pi, 0, p);
    mudou(true);
  }
  function mudarTipo(p, tipo) {
    if (!temOpcoes(tipo)) { soltarCondicoes(p.id); delete p.opcoes; }
    else if (!p.opcoes || !p.opcoes.length) p.opcoes = ["Opção 1", "Opção 2"];
    p.tipo = tipo; mudou(true);
  }
  function mudarOpcao(p, i, texto) {
    var antiga = p.opcoes[i]; p.opcoes[i] = texto;
    perguntas().forEach(function (q) {  // as condições seguem a opção renomeada
      if (q.condicao && q.condicao.perguntaId === p.id && q.condicao.opcao === antiga) q.condicao.opcao = texto;
    });
    mudou(false);
  }
  function removerOpcao(p, i) { soltarCondicoes(p.id, p.opcoes[i]); p.opcoes.splice(i, 1); mudou(true); }
  function moverOpcao(p, i, d) {
    var a = i + d; if (a < 0 || a >= p.opcoes.length) return;
    var t = p.opcoes[i]; p.opcoes[i] = p.opcoes[a]; p.opcoes[a] = t; mudou(true);
  }

  // --- desenho ---
  function edicao(p) {
    var anteriores = [];
    for (var i = 0, todas = perguntas(); i < todas.length && todas[i].id !== p.id; i++) {
      if (temOpcoes(todas[i].tipo) && todas[i].opcoes && todas[i].opcoes.length) anteriores.push(todas[i]);
    }
    var origem = p.condicao ? anteriores.find(function (q) { return q.id === p.condicao.perguntaId; }) : null;
    var tipo = h("select", {onchange: function () { mudarTipo(p, this.value); }},
      Object.keys(TIPOS).map(function (t) { return h("option", {value: t, selected: t === p.tipo}, [TIPOS[t]]); }));
    var corpo = [
      campo("Pergunta", h("input", {value: p.titulo, maxlength: 300, placeholder: "Escreva a pergunta",
        oninput: function () { p.titulo = this.value; var t = raiz.querySelector('[data-titulo="' + p.id + '"]');
          if (t) { t.textContent = p.titulo || "Pergunta sem texto"; t.classList.toggle("is-empty", !p.titulo); } mudou(false); }})),
      campo("Texto de ajuda (opcional)", h("input", {value: p.descricao || "", maxlength: 2000, placeholder: "Aparece abaixo da pergunta",
        oninput: function () { p.descricao = this.value; mudou(false); }})),
      h("div", {class: "v2-fe-row"}, [
        campo("Tipo de resposta", tipo),
        h("label", {class: "v2-fe-check"}, [h("input", {type: "checkbox", checked: p.obrigatoria,
          onchange: function () { p.obrigatoria = this.checked; mudou(true); }}), h("span", {}, ["Resposta obrigatória"])]),
      ]),
    ];
    if (temOpcoes(p.tipo)) {
      corpo.push(h("div", {class: "v2-fe-opcoes"}, [
        h("p", {class: "v2-fe-label"}, ["Opções"]),
        h("ol", {}, p.opcoes.map(function (o, i) {
          return h("li", {}, [
            h("span", {class: "v2-fe-marca" + (p.tipo === "caixas_selecao" ? " is-box" : ""), "aria-hidden": "true"}),
            h("input", {value: o, maxlength: 200, "aria-label": "Opção " + (i + 1),
              oninput: function () { mudarOpcao(p, i, this.value); },
              onkeydown: function (ev) { if (ev.key === "Enter") { ev.preventDefault(); p.opcoes.push(""); mudou(true);
                var ins = raiz.querySelectorAll('[data-pergunta="' + p.id + '"] .v2-fe-opcoes input'); ins[ins.length - 1].focus(); } }}),
            botaoIcone("up", "Subir opção", function () { moverOpcao(p, i, -1); }, {disabled: i === 0}),
            botaoIcone("down", "Descer opção", function () { moverOpcao(p, i, 1); }, {disabled: i === p.opcoes.length - 1}),
            botaoIcone("x", "Remover opção", function () { removerOpcao(p, i); }, {disabled: p.opcoes.length <= 1, perigo: true}),
          ]);
        })),
        h("button", {type: "button", class: "btn btn-ghost btn-sm", html: ICON.plus + "Adicionar opção",
          onclick: function () { p.opcoes.push(""); mudou(true); }}),
      ]));
    }
    var cond = h("div", {class: "v2-fe-cond"}, [
      h("label", {class: "v2-fe-check is-plain"}, [h("input", {type: "checkbox", checked: !!p.condicao,
        disabled: !p.condicao && !anteriores.length,
        onchange: function () { p.condicao = this.checked && anteriores[0] ? {perguntaId: anteriores[0].id, opcao: anteriores[0].opcoes[0]} : null; mudou(true); }}),
        h("span", {}, ["Mostrar só quando outra pergunta tiver uma resposta específica"])]),
      !p.condicao && !anteriores.length ? h("small", {class: "muted"}, ["Precisa de uma pergunta de escolha antes desta."]) : null,
    ]);
    if (p.condicao) {
      cond.append(h("div", {class: "v2-fe-row"}, [
        campo("Quando a pergunta", h("select", {onchange: function () {
          var q = anteriores.find(function (x) { return x.id === this.value; }, this);
          if (q) { p.condicao = {perguntaId: q.id, opcao: q.opcoes[0]}; mudou(true); } }},
          (origem ? [] : [h("option", {value: ""}, ["Escolha a pergunta"])]).concat(anteriores.map(function (q) {
            return h("option", {value: q.id, selected: origem && q.id === origem.id}, [q.titulo || "Pergunta sem texto"]); })))),
        campo("Tiver a resposta", h("select", {disabled: !origem, onchange: function () { p.condicao.opcao = this.value; mudou(false); }},
          ((origem && origem.opcoes) || []).map(function (o) { return h("option", {value: o, selected: o === p.condicao.opcao}, [o || "(opção sem texto)"]); }))),
      ]));
    }
    corpo.push(cond);
    return h("div", {class: "v2-fe-edit"}, corpo);
  }

  function render() {
    var foco = document.activeElement && raiz.contains(document.activeElement) ? document.activeElement.getAttribute("aria-label") : null;
    raiz.innerHTML = "";
    var n = 0, total = e.secoes.length;
    raiz.append(h("section", {class: "card v2-fe-geral"}, [
      h("div", {class: "card-head"}, [h("h3", {}, ["Informações gerais"])]),
      campo("Título", h("input", {value: e.titulo, maxlength: 300, oninput: function () { e.titulo = this.value; mudou(false); }})),
      campo("Texto de apresentação", h("textarea", {rows: 5, oninput: function () { e.descricao = this.value; mudou(false); }}, [e.descricao]),
        "Para destacar um trecho em negrito, coloque entre dois asteriscos: **assim**."),
      campo("Mensagem depois do envio", h("textarea", {rows: 2, oninput: function () { e.mensagemFinal = this.value; mudou(false); }}, [e.mensagemFinal])),
    ]));
    e.secoes.forEach(function (s, si) {
      var itens = s.perguntas.map(function (p, pi) {
        n++;
        var exp = aberta === p.id;
        var primeira = si === 0 && pi === 0, ultima = si === total - 1 && pi === s.perguntas.length - 1;
        return h("li", {class: exp ? "is-open" : "", "data-pergunta": p.id}, [
          h("div", {class: "v2-fe-q"}, [
            h("button", {type: "button", class: "v2-fe-q-toggle", "aria-expanded": exp ? "true" : "false",
              onclick: function () { aberta = exp ? null : p.id; render(); }}, [
              h("span", {class: "v2-fe-n"}, [n + "."]),
              h("span", {class: "v2-fe-q-txt"}, [
                h("span", {class: "v2-fe-q-title" + (p.titulo ? "" : " is-empty"), "data-titulo": p.id}, [p.titulo || "Pergunta sem texto"]),
                p.obrigatoria ? h("b", {class: "v2-fe-req"}, [" *"]) : null,
                h("span", {class: "v2-fe-chips"}, [h("span", {class: "v2-fe-chip"}, [TIPOS[p.tipo]]),
                  p.obrigatoria ? h("span", {class: "v2-fe-chip"}, ["Obrigatória"]) : null,
                  p.condicao ? h("span", {class: "v2-fe-chip is-brand"}, ["Condicional"]) : null]),
              ]),
              h("span", {class: "v2-fe-chev", html: ICON.chev}),
            ]),
            h("span", {class: "v2-fe-q-actions"}, [
              botaoIcone("up", "Subir pergunta", function () { moverPergunta(p.id, -1); }, {disabled: primeira}),
              botaoIcone("down", "Descer pergunta", function () { moverPergunta(p.id, 1); }, {disabled: ultima}),
              botaoIcone("copy", "Duplicar pergunta", function () { duplicarPergunta(p.id); }),
              botaoIcone("trash", "Excluir pergunta", function () { excluirPergunta(p.id); }, {perigo: true}),
            ]),
          ]),
          exp ? edicao(p) : null,
        ]);
      });
      raiz.append(h("section", {class: "card v2-fe-secao"}, [
        h("div", {class: "v2-fe-secao-head"}, [
          h("div", {class: "v2-fe-secao-top"}, [h("span", {class: "overline"}, ["Seção " + (si + 1) + " de " + total]),
            h("span", {class: "v2-fe-q-actions"}, [
              botaoIcone("up", "Subir seção", function () { moverSecao(si, -1); }, {disabled: si === 0}),
              botaoIcone("down", "Descer seção", function () { moverSecao(si, 1); }, {disabled: si === total - 1}),
              botaoIcone("trash", "Excluir seção", function () { excluirSecao(si); }, {disabled: total === 1, perigo: true}),
            ])]),
          h("input", {class: "v2-fe-secao-titulo", value: s.titulo, maxlength: 300, placeholder: "Título da seção",
            "aria-label": "Título da seção " + (si + 1), oninput: function () { s.titulo = this.value; mudou(false); }}),
          h("input", {value: s.descricao || "", maxlength: 2000, placeholder: "Descrição da seção (opcional)",
            "aria-label": "Descrição da seção " + (si + 1), oninput: function () { s.descricao = this.value; mudou(false); }}),
        ]),
        h("ul", {class: "v2-fe-lista"}, itens),
        h("div", {class: "v2-fe-secao-foot"}, [h("button", {type: "button", class: "btn btn-ghost btn-sm",
          html: ICON.plus + "Adicionar pergunta", onclick: function () { adicionarPergunta(si); }})]),
      ]));
    });
    raiz.append(h("button", {type: "button", class: "btn v2-fe-add-secao", html: ICON.plus + "Adicionar seção", onclick: adicionarSecao}));
    if (foco) { var f = raiz.querySelector('[aria-label="' + foco.replace(/"/g, '\\"') + '"]'); if (f) f.focus(); }
    var aq = aberta && raiz.querySelector('[data-pergunta="' + aberta + '"] .v2-fe-edit input');
    if (aq && !aq.value && document.activeElement === document.body) aq.focus();
    barra();
  }

  // --- barra de publicar ---
  var status = document.getElementById("fe-status"), pub = document.getElementById("fe-publicar"),
      desc = document.getElementById("fe-descartar");
  function barra() {
    var qtd = perguntas().length, alt = alterado();
    status.className = "v2-fe-status" + (msg ? (msg.ok ? " is-ok" : " is-err") : alt ? " is-warn" : "");
    status.textContent = msg ? msg.texto : alt ? "Alterações não publicadas. O candidato continua vendo a versão " + cfg.versao + "."
      : "Versão " + cfg.versao + " publicada · " + e.secoes.length + (e.secoes.length === 1 ? " seção · " : " seções · ") + qtd + (qtd === 1 ? " pergunta" : " perguntas");
    if (desc) desc.hidden = !alt;
    if (pub) pub.disabled = !alt || enviando;
  }
  if (desc) desc.addEventListener("click", function () {
    if (!confirm("Descartar todas as alterações feitas desde a última publicação?")) return;
    e = JSON.parse(inicial); msg = null; render(); if (aba === "previa") previa();
  });
  if (pub) pub.addEventListener("click", function () {
    if (!confirm("Publicar a versão " + (cfg.versao + 1) + "? Os links que ainda não foram preenchidos passam a mostrar esta versão.")) return;
    enviando = true; barra();
    fetch(cfg.publicar, {method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": cfg.csrf},
      body: JSON.stringify({estrutura: e, versao: cfg.versao})})
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (r.ok) { inicial = JSON.stringify(e); window.onbeforeunload = null; location.reload(); return; }
        enviando = false; msg = {ok: false, texto: r.erro}; barra();
      })
      .catch(function () { enviando = false; msg = {ok: false, texto: "Não foi possível publicar agora. Tente de novo."}; barra(); });
  });
  window.addEventListener("beforeunload", function (ev) { if (alterado() && !enviando) { ev.preventDefault(); ev.returnValue = ""; } });

  // --- abas ---
  var quadro = document.getElementById("fe-previa"), moldura = quadro.querySelector("iframe");
  function previa() {
    fetch(cfg.previa, {method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": cfg.csrf},
      body: JSON.stringify({estrutura: e})})
      .then(function (r) { return r.text(); })
      .then(function (html) { moldura.srcdoc = html; });
  }
  moldura.addEventListener("load", function () {
    try { moldura.style.height = Math.max(600, moldura.contentDocument.documentElement.scrollHeight + 20) + "px"; } catch (x) {}
  });
  document.querySelectorAll("[data-fe-aba]").forEach(function (b) {
    b.addEventListener("click", function () {
      aba = b.dataset.feAba;
      document.querySelectorAll("[data-fe-aba]").forEach(function (x) { x.setAttribute("aria-selected", x === b ? "true" : "false"); });
      raiz.hidden = aba !== "editar"; quadro.hidden = aba !== "previa";
      if (aba === "previa") previa();
    });
  });
  render();
})();
