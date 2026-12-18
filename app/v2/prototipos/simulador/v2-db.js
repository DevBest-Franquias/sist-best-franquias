// Adaptador: o simulador foi feito como artefato do Claude e salvava as metas no banco do claude.ai
// (window.claude.use('db')). Aqui ele grava no banco do sistema, pela API da nova versão, e só
// admin master acessa. Implementa só o que o simulador usa: collection().where().onSnapshot(),
// collection().doc().id, doc(caminho).set() e doc(caminho).delete().
(function () {
  "use strict";
  var cfg = window.__V2_DB || {};
  var listeners = [];
  var POLL_MS = 20000;

  function request(method, path, body) {
    var opts = { method: method, credentials: "same-origin", headers: { "X-CSRFToken": cfg.csrf || "" } };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(cfg.api + path, opts).then(function (r) {
      if (r.status === 403 || r.status === 404) throw { code: "invalid_argument" };
      if (r.status === 413) throw { code: "quota_exceeded" };
      if (!r.ok) throw { code: "unavailable" };
      return r.json();
    });
  }

  function snapshot(rows) {
    var docs = rows.map(function (row) {
      return { id: row.id, data: function () { return row.data; } };
    });
    return { docs: docs, empty: docs.length === 0, metadata: { fromCache: false } };
  }

  function query(collection, filters) {
    return {
      where: function (field, op, value) {
        var next = Object.assign({}, filters);
        next[field] = value;
        return query(collection, next);
      },
      onSnapshot: function (onNext, onError) {
        var item = { collection: collection, filters: filters, onNext: onNext, onError: onError, timer: 0 };
        listeners.push(item);
        refresh(item);
        item.timer = setInterval(function () { refresh(item); }, POLL_MS);
        return function () {
          clearInterval(item.timer);
          listeners = listeners.filter(function (l) { return l !== item; });
        };
      },
      doc: function (id) {
        return { id: id || ("d" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)) };
      },
    };
  }

  function refresh(item) {
    var qs = Object.keys(item.filters).map(function (k) {
      return encodeURIComponent(k) + "=" + encodeURIComponent(item.filters[k]);
    }).join("&");
    request("GET", "/" + item.collection + (qs ? "?" + qs : "")).then(function (data) {
      item.onNext(snapshot(data.docs || []));
    }, function (err) { if (item.onError) item.onError(err); });
  }

  function refreshAll() { listeners.forEach(refresh); }

  var db = {
    collection: function (name) { return query(name, {}); },
    doc: function (path) {
      var parts = String(path).split("/");
      var url = "/" + encodeURIComponent(parts[0]) + "/" + encodeURIComponent(parts[1]);
      return {
        set: function (body) { return request("PUT", url, body).then(function () { refreshAll(); }); },
        delete: function () { return request("DELETE", url).then(function () { refreshAll(); }); },
      };
    },
  };

  window.claude = window.claude || {};
  window.claude.use = function (name) { return Promise.resolve(name === "db" ? db : null); };
})();
