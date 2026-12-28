const LOGO_BRANCO = "/static/comissoes/assets/logo-branco.png";
const LOGO_ROXO = "/static/comissoes/assets/logo-roxo.png";

/* ---------------- utilidades ---------------- */
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const brl = v => (v||0).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
const brlK = v => { if (v >= 1e6) return "R$ " + (v/1e6).toLocaleString("pt-BR",{maximumFractionDigits:1}) + " mi"; if (v >= 1e3) return "R$ " + (v/1e3).toLocaleString("pt-BR",{maximumFractionDigits:1}) + " mil"; return "R$ " + Math.round(v); };
const pctf = v => (v||0).toLocaleString("pt-BR",{maximumFractionDigits:2}) + "%";
const r2 = v => Math.round((v||0)*100)/100;
const uid = () => Math.random().toString(36).slice(2,10);
const sum = (a, f) => r2(a.reduce((s,x) => s + (f ? f(x) : x), 0));
const parseBR = s => { const t = String(s ?? "").trim(); if (!t) return 0; const n = Number(t.replace(/\./g,"").replace(",", ".").replace(/[^\d.]/g,"")); return isNaN(n) ? 0 : n; };
const fmtIn = v => (v||0).toLocaleString("pt-BR",{minimumFractionDigits:2, maximumFractionDigits:2});
const MESES = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"];
const MESES_L = ["janeiro","fevereiro","março","abril","maio","junho","julho","agosto","setembro","outubro","novembro","dezembro"];
const ymOf = d => d.slice(0,7);
const addM = (ym, n) => { let [y,m] = ym.split("-").map(Number); m += n; y += Math.floor((m-1)/12); m = ((m-1)%12+12)%12+1; return y + "-" + String(m).padStart(2,"0"); };
const mesCurto = ym => MESES[+ym.slice(5)-1] + "/" + ym.slice(2,4);
const mesMedio = ym => MESES[+ym.slice(5)-1] + "/" + ym.slice(0,4);
const mesLongo = ym => MESES_L[+ym.slice(5)-1] + " de " + ym.slice(0,4);
const mesNome = ym => MESES_L[+ym.slice(5)-1];
const dataBR = d => { const [y,m,dd] = d.split("-"); return dd + "/" + m + "/" + y; };
const hoje = new Date();
const HOJE = hoje.getFullYear() + "-" + String(hoje.getMonth()+1).padStart(2,"0") + "-" + String(hoje.getDate()).padStart(2,"0");
const MES_ATUAL = ymOf(HOJE);
// Mês da parcela = mês a que o pagamento se refere, não o mês em que a unidade recebe
const AVISO_MES_PARC = () => `<div class="note mes-parc-aviso">${icon("info")}<div><b>O mês é o da parcela, não o do recebimento.</b> Lance cada parcela no mês a que o pagamento se refere. Ex.: a parcela de dezembro entra em dezembro, mesmo que a unidade só receba em janeiro.</div></div>`;
const OPC_MESES = Array.from({length:61}, (_,i) => addM(MES_ATUAL, i-24));
/* ícones Lucide (ISC), embutidos para funcionar offline */
const ICONS = {"arrow-left-right": "<path d=\"M8 3 4 7l4 4\"/><path d=\"M4 7h16\"/><path d=\"m16 21 4-4-4-4\"/><path d=\"M20 17H4\"/>", "minus": "<path d=\"M5 12h14\"/>", "percent": "<line x1=\"19\" x2=\"5\" y1=\"5\" y2=\"19\"/><circle cx=\"6.5\" cy=\"6.5\" r=\"2.5\"/><circle cx=\"17.5\" cy=\"17.5\" r=\"2.5\"/>", "file-spreadsheet": "<path d=\"M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z\"/><path d=\"M14 2v4a2 2 0 0 0 2 2h4\"/><path d=\"M8 13h2\"/><path d=\"M14 13h2\"/><path d=\"M8 17h2\"/><path d=\"M14 17h2\"/>", "calculator": "<rect width=\"16\" height=\"20\" x=\"4\" y=\"2\" rx=\"2\"/><line x1=\"8\" x2=\"16\" y1=\"6\" y2=\"6\"/><line x1=\"16\" x2=\"16\" y1=\"14\" y2=\"18\"/><path d=\"M16 10h.01\"/><path d=\"M12 10h.01\"/><path d=\"M8 10h.01\"/><path d=\"M12 14h.01\"/><path d=\"M8 14h.01\"/><path d=\"M12 18h.01\"/><path d=\"M8 18h.01\"/>", "camera": "<path d=\"M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z\"/><circle cx=\"12\" cy=\"13\" r=\"3\"/>", "check": "<path d=\"M20 6 9 17l-5-5\"/>", "check-check": "<path d=\"M18 6 7 17l-5-5\"/><path d=\"m22 10-7.5 7.5L13 16\"/>", "chevron-down": "<path d=\"m6 9 6 6 6-6\"/>", "chevron-left": "<path d=\"m15 18-6-6 6-6\"/>", "chevron-right": "<path d=\"m9 18 6-6-6-6\"/>", "circle-check": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"m9 12 2 2 4-4\"/>", "copy": "<rect width=\"14\" height=\"14\" x=\"8\" y=\"8\" rx=\"2\" ry=\"2\"/><path d=\"M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2\"/>", "download": "<path d=\"M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4\"/><polyline points=\"7 10 12 15 17 10\"/><line x1=\"12\" x2=\"12\" y1=\"15\" y2=\"3\"/>", "ellipsis-vertical": "<circle cx=\"12\" cy=\"12\" r=\"1\"/><circle cx=\"12\" cy=\"5\" r=\"1\"/><circle cx=\"12\" cy=\"19\" r=\"1\"/>", "external-link": "<path d=\"M15 3h6v6\"/><path d=\"M10 14 21 3\"/><path d=\"M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6\"/>", "eye": "<path d=\"M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/>", "file-check": "<path d=\"M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z\"/><path d=\"M14 2v4a2 2 0 0 0 2 2h4\"/><path d=\"m9 15 2 2 4-4\"/>", "file-down": "<path d=\"M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z\"/><path d=\"M14 2v4a2 2 0 0 0 2 2h4\"/><path d=\"M12 18v-6\"/><path d=\"m9 15 3 3 3-3\"/>", "file-text": "<path d=\"M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z\"/><path d=\"M14 2v4a2 2 0 0 0 2 2h4\"/><path d=\"M10 9H8\"/><path d=\"M16 13H8\"/><path d=\"M16 17H8\"/>", "image-off": "<line x1=\"2\" x2=\"22\" y1=\"2\" y2=\"22\"/><path d=\"M10.41 10.41a2 2 0 1 1-2.83-2.83\"/><line x1=\"13.5\" x2=\"6\" y1=\"13.5\" y2=\"21\"/><line x1=\"18\" x2=\"21\" y1=\"12\" y2=\"15\"/><path d=\"M3.59 3.59A1.99 1.99 0 0 0 3 5v14a2 2 0 0 0 2 2h14c.55 0 1.052-.22 1.41-.59\"/><path d=\"M21 15V5a2 2 0 0 0-2-2H9\"/>", "info": "<circle cx=\"12\" cy=\"12\" r=\"10\"/><path d=\"M12 16v-4\"/><path d=\"M12 8h.01\"/>", "key-round": "<path d=\"M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z\"/><circle cx=\"16.5\" cy=\"7.5\" r=\".5\" fill=\"currentColor\"/>", "layout-dashboard": "<rect width=\"7\" height=\"9\" x=\"3\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"5\" x=\"14\" y=\"3\" rx=\"1\"/><rect width=\"7\" height=\"9\" x=\"14\" y=\"12\" rx=\"1\"/><rect width=\"7\" height=\"5\" x=\"3\" y=\"16\" rx=\"1\"/>", "link": "<path d=\"M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71\"/><path d=\"M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71\"/>", "log-out": "<path d=\"M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4\"/><polyline points=\"16 17 21 12 16 7\"/><line x1=\"21\" x2=\"9\" y1=\"12\" y2=\"12\"/>", "menu": "<line x1=\"4\" x2=\"20\" y1=\"12\" y2=\"12\"/><line x1=\"4\" x2=\"20\" y1=\"6\" y2=\"6\"/><line x1=\"4\" x2=\"20\" y1=\"18\" y2=\"18\"/>", "message-square-text": "<path d=\"M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z\"/><path d=\"M13 8H7\"/><path d=\"M17 12H7\"/>", "paperclip": "<path d=\"M13.234 20.252 21 12.3\"/><path d=\"m16 6-8.414 8.586a2 2 0 0 0 0 2.828 2 2 0 0 0 2.828 0l8.414-8.586a4 4 0 0 0 0-5.656 4 4 0 0 0-5.656 0l-8.415 8.585a6 6 0 1 0 8.486 8.486\"/>", "pencil": "<path d=\"M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z\"/><path d=\"m15 5 4 4\"/>", "plus": "<path d=\"M5 12h14\"/><path d=\"M12 5v14\"/>", "printer": "<path d=\"M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2\"/><path d=\"M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6\"/><rect x=\"6\" y=\"14\" width=\"12\" height=\"8\" rx=\"1\"/>", "receipt-text": "<path d=\"M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z\"/><path d=\"M14 8H8\"/><path d=\"M16 12H8\"/><path d=\"M13 16H8\"/>", "refresh-cw": "<path d=\"M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8\"/><path d=\"M21 3v5h-5\"/><path d=\"M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16\"/><path d=\"M8 16H3v5\"/>", "scan-text": "<path d=\"M3 7V5a2 2 0 0 1 2-2h2\"/><path d=\"M17 3h2a2 2 0 0 1 2 2v2\"/><path d=\"M21 17v2a2 2 0 0 1-2 2h-2\"/><path d=\"M7 21H5a2 2 0 0 1-2-2v-2\"/><path d=\"M7 8h8\"/><path d=\"M7 12h10\"/><path d=\"M7 16h6\"/>", "search": "<circle cx=\"11\" cy=\"11\" r=\"8\"/><path d=\"m21 21-4.3-4.3\"/>", "settings": "<path d=\"M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z\"/><circle cx=\"12\" cy=\"12\" r=\"3\"/>", "store": "<path d=\"m2 7 4.41-4.41A2 2 0 0 1 7.83 2h8.34a2 2 0 0 1 1.42.59L22 7\"/><path d=\"M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8\"/><path d=\"M15 22v-4a2 2 0 0 0-2-2h-2a2 2 0 0 0-2 2v4\"/><path d=\"M2 7h20\"/><path d=\"M22 7v3a2 2 0 0 1-2 2a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 16 12a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 12 12a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 8 12a2.7 2.7 0 0 1-1.59-.63.7.7 0 0 0-.82 0A2.7 2.7 0 0 1 4 12a2 2 0 0 1-2-2V7\"/>", "trash-2": "<path d=\"M3 6h18\"/><path d=\"M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6\"/><path d=\"M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2\"/><line x1=\"10\" x2=\"10\" y1=\"11\" y2=\"17\"/><line x1=\"14\" x2=\"14\" y1=\"11\" y2=\"17\"/>", "trending-up": "<polyline points=\"22 7 13.5 15.5 8.5 10.5 2 17\"/><polyline points=\"16 7 22 7 22 13\"/>", "trophy": "<path d=\"M6 9H4.5a2.5 2.5 0 0 1 0-5H6\"/><path d=\"M18 9h1.5a2.5 2.5 0 0 0 0-5H18\"/><path d=\"M4 22h16\"/><path d=\"M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22\"/><path d=\"M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22\"/><path d=\"M18 2H6v7a6 6 0 0 0 12 0V2Z\"/>", "upload": "<path d=\"M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4\"/><polyline points=\"17 8 12 3 7 8\"/><line x1=\"12\" x2=\"12\" y1=\"3\" y2=\"15\"/>", "user-plus": "<path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\"/><circle cx=\"9\" cy=\"7\" r=\"4\"/><line x1=\"19\" x2=\"19\" y1=\"8\" y2=\"14\"/><line x1=\"22\" x2=\"16\" y1=\"11\" y2=\"11\"/>", "x": "<path d=\"M18 6 6 18\"/><path d=\"m6 6 12 12\"/>"};
const icon = n => `<svg class="lucide" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n]||""}</svg>`;
const TIPOS_NOTA_ANTIGO = {faturamento:"Faturamento do franqueado", royalty:"Royalties da franqueadora", master:"Royalties do master franqueado"};

/* ---------------- regras de cálculo ---------------- */
// Líquido = bruto − imposto do produto; repasse = % de comissão da unidade sobre o líquido; royalties = o restante.
// Com master franqueado: ele fica com X% do líquido, tirados dos royalties. O repasse do franqueado não muda.
const divide = (liquido, pct, masterPct = 0) => { const rep = r2(liquido * pct / 100), roy = r2(liquido - rep), mst = Math.min(roy, r2(liquido * masterPct / 100)); return {rep, roy, mst, royF: r2(roy - mst)}; };
const masterPctDe = (db, fid) => { const f = db.franquias.find(x => x.id === fid), m = f && f.masterId && (db.masters || []).find(x => x.id === f.masterId); return m ? m.royalties : 0; };
// Status de pagamento da parcela: pago | pendente | nao_pago. "Não pago" sai de totais e contagens.
const stOf = pc => pc.status || (pc.pago ? "pago" : "pendente");
const conta = pc => stOf(pc) !== "nao_pago";
const ST_NOME = {pago:"Pago", pendente:"Pendente", nao_pago:"Não pago"};
// Número da parcela entre as que contam (as "não pagas" ficam sem número)
function numeracao(v) { const ativas = v.parcelas.filter(conta).length; let k = 0; return v.parcelas.map(pc => conta(pc) ? {n: ++k, de: ativas} : {n: 0, de: ativas}); }
function linhasDe(db, filtroF) {
  const out = [];
  db.vendas.forEach(v => {
    if (filtroF && v.franquiaId !== filtroF) return;
    const mp = masterPctDe(db, v.franquiaId), num = numeracao(v);
    v.parcelas.forEach((pc, i) => { if (!conta(pc)) return; const d = divide(pc.liquido, v.pct, mp); out.push({...pc, ...d, idx:i, n:num[i].n, de:num[i].de, venda:v}); });
  });
  return out;
}

/* ---------------- estado (vem da API) ---------------- */
let DB = null, SESSAO = null;
const SIMULADOR_ATIVO = false; // Simulador pausado: some do menu e o endereço volta para o Painel
async function api(metodo, caminho, dados) {
  if (window.BESTPIPE.consulta && metodo !== "GET") throw new Error(window.BESTPIPE.consulta);
  const op = {method: metodo, headers: {"X-Requested-With": "comissoes", Accept: "application/json"}, credentials: "same-origin"};
  if (dados instanceof FormData) op.body = dados;
  else if (dados !== undefined) { op.headers["Content-Type"] = "application/json"; op.body = JSON.stringify(dados); }
  let r;
  try { r = await fetch("/v2/comissoes/api" + caminho, op); } catch (e) { throw new Error("Sem conexão com o servidor. Confira a internet e tente de novo."); }
  if (r.redirected) { window.top.location.reload(); throw new Error("Sessão expirada"); }
  const j = await r.json().catch(() => ({}));
  if (r.status === 401 && !["/login", "/minha-senha"].includes(caminho)) { SESSAO = null; DB = null; closeDialog(); telaLogin("Sua sessão expirou. Entre de novo."); throw new Error("Sessão expirada"); }
  if (!r.ok) throw new Error(j.erro || "Algo deu errado. Tente de novo.");
  return j;
}
async function recarregar() { DB_REAL = await api("GET", "/dados"); SESSAO_REAL = DB_REAL.me; aplicaVisao(); }
// "Ver como franqueado": o administrador vê o sistema exatamente como o franqueado da unidade escolhida.
// Só leitura e só na tela: os dados da unidade são separados aqui, a partir do que o administrador já carregou.
// A visão fica guardada na aba (sessionStorage): ao atualizar a página, o administrador continua vendo como o franqueado.
const VER_CHAVE = "comissoes.verComo";
const guardaVer = v => { try { v ? sessionStorage.setItem(VER_CHAVE, JSON.stringify(v)) : sessionStorage.removeItem(VER_CHAVE); } catch (e) {} };
const lerVer = () => { try { const v = JSON.parse(sessionStorage.getItem(VER_CHAVE) || "null"); return v && typeof v.franquiaId === "string" ? v : null; } catch (e) { return null; } };
let DB_REAL = null, SESSAO_REAL = null, VER = lerVer(); // VER = {franquiaId, usuarioId}
function aplicaVisao() {
  const f = VER && SESSAO_REAL?.perfil === "admin" ? DB_REAL.franquias.find(x => x.id === VER.franquiaId) : null;
  if (!f) { if (VER) guardaVer(null); VER = null; DB = DB_REAL; SESSAO = SESSAO_REAL; return; }
  const u = DB_REAL.usuarios.find(x => x.id === VER.usuarioId) || {id: "visao", nome: nomeUni(f), email: f.email || ""};
  SESSAO = {id: u.id, nome: u.nome, email: u.email, perfil: "franqueado", franquiaId: f.id, fotoId: null};
  DB = {...DB_REAL, me: SESSAO, franquias: [f], vendas: DB_REAL.vendas.filter(v => v.franquiaId === f.id), notas: DB_REAL.notas.filter(n => n.franquiaId === f.id),
    masters: (DB_REAL.masters || []).filter(m => m.id === f.masterId), analises: (DB_REAL.analises || []).filter(a => a.franquiaId === f.id), usuarios: [{...u, perfil: "franqueado", franquiaId: f.id, ativo: true}]};
}
function verComoFranqueado(franquiaId, usuarioId) {
  VER = {franquiaId, usuarioId: usuarioId || (DB_REAL.usuarios.find(u => u.perfil === "franqueado" && u.franquiaId === franquiaId)?.id || null)};
  PF = {f:"", m:""}; PG.start = null; PG.tx = null; FV = {...FV, f:"", b:""}; NF = {...NF, f:""};
  guardaVer(VER); aplicaVisao(); closeDialog(); location.hash = "#/painel"; render();
}
const urlLink = token => window.BESTPIPE.publico + "#/registrar/" + token;
function dlgLinkVendas(fid) {
  const f = franqById(fid), url = f.linkToken ? urlLink(f.linkToken) : "";
  openDialog(`${dlgHead("Link de vendas", esc(uniLabel(f)) + " · " + esc(nomeUni(f)))}
    <p class="muted" style="margin:0 0 14px;font-size:14px">Envie este link ao franqueado. Por ele, ${esc(nomeUni(f).split(" ")[0] || "o franqueado")} registra as vendas sem precisar de login. Elas chegam em Vendas com a etiqueta <b>Nova</b>, sem parcelas.</p>
    <div class="link-box"><input class="input num" id="lk-url" value="${esc(url)}" readonly><button class="btn btn-primary btn-s" onclick="copiar($('#lk-url').value)">${icon("copy")}Copiar</button></div>
    ${f.ativa ? "" : `<div class="err" style="margin-top:10px">Esta unidade está inativa: o link não funciona enquanto ela estiver inativa.</div>`}
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-ghost" onclick="novoLink('${fid}', this)">${icon("refresh-cw")}Gerar novo link</button><a class="btn btn-ghost" href="${esc(url)}" target="_blank" rel="noopener">${icon("external-link")}Abrir</a><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`);
}
function novoLink(fid, btn) {
  confirmar("Gerar novo link?", "O link atual para de funcionar. Você vai precisar enviar o novo ao franqueado.", "Gerar novo link",
    b => acao(() => api("POST", `/franquias/${fid}/novo-link`), "Novo link gerado", b).then(ok => { if (ok) dlgLinkVendas(fid); }));
}
function sairDaVisao() { const fid = VER?.franquiaId; VER = null; guardaVer(null); aplicaVisao(); location.hash = "#/franquias"; render(); toast("Você voltou para o seu acesso"); }
// Executa uma alteração, recarrega os dados e redesenha a tela. Mostra o erro se falhar.
async function acao(fn, msg, btn) {
  if (btn) btn.disabled = true;
  try { const r = await fn(); await recarregar(); render(); if (msg) toast(typeof msg === "function" ? msg(r) : msg); return true; }
  catch (e) { if (e.message !== "Sessão expirada") toast(e.message, true); return false; }
  finally { if (btn && btn.isConnected) btn.disabled = false; }
}
async function enviaArquivo(a, envio = "/arquivos/envio") {
  if (!a || !a.file) return a ? a.id : null;
  if (a.file.size > 4000000) {
    const s = await api("POST", envio, {nome: a.file.name, tipo: a.file.type, tamanho: a.file.size});
    let foi; try { foi = (await fetch(s.url, {method: "PUT", body: a.file, headers: {"Content-Type": s.tipo}})).ok; } catch (e) { foi = false; }
    if (!foi) throw new Error("O arquivo não subiu. Se ele tem mais de 4 MB, avise o administrador do BestPipe.");
    return (await api("POST", "/arquivos/pronto", {envio: s.envio})).id;
  }
  const fd = new FormData(); fd.append("arquivo", a.file);
  const r = await api("POST", "/arquivos", fd);
  return r.id;
}
const me = () => SESSAO;
const linkArquivo = (a, rotulo) => `<a class="badge b-brand" href="/v2/comissoes/api/arquivos/${encodeURIComponent(a.id)}" target="_blank" rel="noopener" title="${esc(a.nome)}" style="text-decoration:none">${icon("paperclip")}${rotulo ? esc(rotulo) : "PDF"}</a>`;
const isAdmin = () => me()?.perfil === "admin";
const isFranq = () => me()?.perfil === "franqueado";
const prodById = id => DB.produtos.find(p => p.id === id);
const fornecedoresDe = pid => (DB.fornecedores || []).filter(f => f.ativo && f.produtos.includes(pid));
const franqById = id => DB.franquias.find(f => f.id === id);
const cnpjById = id => DB.config.cnpjs.find(c => c.id === id);
const linhas = f => linhasDe(DB, f);
const uniLabel = f => "Unidade " + f.codigo;
const TIPOS_NOTA = {taxa:"Taxa de franquia", faturamento:"Faturamento do franqueado", royalty:"Royalties", master:"Master franqueado"};
const nomeUni = f => f.responsavel || f.nome || "";
const masterDe = f => f && f.masterId ? (DB.masters || []).find(m => m.id === f.masterId) : null;
const impostoTxt = () => { const s = [...new Set(DB.produtos.map(p => p.imposto))]; return s.length === 1 ? pctf(s[0]) : "imposto de cada produto"; };
// Vendas realizadas e Parcelas a receber: o cliente em cima e a categoria (com a cor dela) embaixo
// (forn = true: o fornecedor numa terceira linha, como em Parcelas a receber)
const cliCat = (v, forn) => { const p = prodById(v.produtoId); return `<span class="cli-cat"><span class="cli-nome">${esc(v.cliente || "—")}</span><span class="prod cli-cat-sub"><span class="dot" style="background:${p.cor}"></span><span>${esc(p.nome)}${forn && v.fornecedor ? `<span class="cli-forn">${esc(v.fornecedor)}</span>` : ""}</span></span></span>`; };
const prodTag = (id, sub) => { const p = prodById(id); return `<span class="prod"><span class="dot" style="background:${p.cor}"></span><span>${esc(p.nome)}${sub ? `<span class="muted" style="display:block;font-size:12px">${esc(sub)}</span>` : ""}</span></span>`; };

/* ---------------- máscaras (telefone e CNPJ: só números, no formato certo) ---------------- */
const MASCARAS = {
  tel: v => { const d = String(v || "").replace(/\D/g, "").slice(0, 11); if (!d) return ""; if (d.length <= 2) return "(" + d; if (d.length <= 6) return `(${d.slice(0,2)}) ${d.slice(2)}`; if (d.length <= 10) return `(${d.slice(0,2)}) ${d.slice(2,6)}-${d.slice(6)}`; return `(${d.slice(0,2)}) ${d.slice(2,7)}-${d.slice(7)}`; },
  cnpj: v => { const d = String(v || "").replace(/\D/g, "").slice(0, 14); let s = d.slice(0,2); if (d.length > 2) s += "." + d.slice(2,5); if (d.length > 5) s += "." + d.slice(5,8); if (d.length > 8) s += "/" + d.slice(8,12); if (d.length > 12) s += "-" + d.slice(12); return s; }
};
// Dinheiro: a pessoa digita só números e a vírgula aparece sozinha (os dois últimos dígitos são os centavos)
// %: só números e uma vírgula, até 3 dígitos inteiros e 2 decimais ("1.5" vira "1,5")
MASCARAS.pct = v => { const t = String(v || "").replace(/\./g, ",").replace(/[^\d,]/g, ""); const k = t.indexOf(","); if (k < 0) return t.slice(0, 3); return t.slice(0, k).slice(0, 3) + "," + t.slice(k + 1).replace(/,/g, "").slice(0, 2); };
MASCARAS.dinheiro = v => { const d = String(v || "").replace(/\D/g, "").replace(/^0+/, "").slice(0, 13); return d ? fmtIn(Number(d) / 100) : ""; };
document.addEventListener("focusout", e => { if (e.target.dataset && e.target.dataset.mask === "dinheiro" && e.target.value) { const n = parseBR(e.target.value); e.target.value = n ? fmtIn(n) : ""; } });
const digitos = v => String(v || "").replace(/\D/g, "");
document.addEventListener("input", e => { const m = e.target.dataset && e.target.dataset.mask; if (m && MASCARAS[m]) { const novo = MASCARAS[m](e.target.value); if (novo !== e.target.value) e.target.value = novo; } }, true);
// confere telefone (10 ou 11 dígitos) e CNPJ (14 dígitos) quando preenchidos
const telOk = v => !digitos(v) || [10, 11].includes(digitos(v).length);
const cnpjOk = v => !digitos(v) || digitos(v).length === 14;

/* ---------------- UI helpers ---------------- */
function toast(msg, erro) {
  // erro com uma janela aberta: aparece dentro dela, acima dos botões, sem perder o que foi preenchido
  const pes = erro ? [...document.querySelectorAll("#layer .dialog-foot")] : [], pe = pes[pes.length - 1];
  document.querySelector("#layer .dlg-erro")?.remove();
  if (pe) { const d = document.createElement("div"); d.className = "err dlg-erro"; d.setAttribute("role", "alert"); d.textContent = msg; pe.before(d); d.scrollIntoView({block: "nearest"}); return; }
  const t = document.createElement("div"); t.className = "toast" + (erro ? " toast-erro" : ""); t.setAttribute("role", erro ? "alert" : "status"); t.innerHTML = icon(erro ? "info" : "check") + esc(msg); document.body.appendChild(t); setTimeout(() => t.remove(), erro ? 4500 : 2400); }
function openDialog(html, wide) {
  closeMenu();
  $("#layer").innerHTML = `<div class="scrim" data-scrim><div class="dialog ${wide === true ? "wide" : wide || ""}" role="dialog" aria-modal="true">${html}</div></div>`;
  // foca o 1º campo sem rolar nada (numa tabela larga, o foco num select arrastava a tabela para a direita)
  const first = $("#layer").querySelector("input:not([type=file]),select"); if (first) first.focus({preventScroll: true});
}
function closeDialog() { $("#layer").innerHTML = ""; }
const dlgHead = (t, sub) => `<div class="dialog-head no-print"><div><h2>${t}</h2>${sub ? `<p class="muted" style="margin:4px 0 0;font-size:14px">${sub}</p>` : ""}</div><button class="icon-btn" onclick="closeDialog()" aria-label="Fechar">${icon("x")}</button></div>`;
function closeMenu() { $("#menu")?.remove(); }
function openMenu(btn, html) {
  const was = $("#menu")?.dataset.for === btn.dataset.menu; closeMenu(); if (was) return;
  const m = document.createElement("div"); m.className = "menu"; m.id = "menu"; m.dataset.for = btn.dataset.menu; m.innerHTML = html;
  document.body.appendChild(m);
  const r = btn.getBoundingClientRect();
  let top = r.bottom + 6; if (top + m.offsetHeight > innerHeight - 8) top = r.top - m.offsetHeight - 6;
  m.style.top = top + "px"; m.style.left = Math.max(8, r.right - m.offsetWidth) + "px";
}
document.addEventListener("keydown", e => { if (e.key === "Escape") { closeMenu(); closeDialog(); } });
document.addEventListener("click", e => {
  if (!e.target.closest("#menu") && !e.target.closest("[data-menu]")) closeMenu();
});
window.addEventListener("scroll", closeMenu);
// Tabelas .tbl-cards viram cards no celular: cada célula leva o nome da coluna em data-label
function rotulaTabelas(raiz) {
  raiz.querySelectorAll("table.tbl-cards:not([data-rot])").forEach(t => {
    const nomes = [...t.querySelectorAll("thead th:not(.th-grupo)")].map(th => th.textContent.trim());
    t.querySelectorAll("tbody tr, tfoot tr").forEach(tr => { let i = 0; [...tr.children].forEach(td => { const n = td.colSpan || 1; if (!td.hasAttribute("data-label")) td.setAttribute("data-label", n === 1 ? nomes[i] || "" : ""); if (n > 1) td.classList.add("td-larga"); i += n; }); });
    t.setAttribute("data-rot", "1");
  });
}
new MutationObserver(() => { rotulaTabelas(document); }).observe(document.documentElement, {childList: true, subtree: true});
// Anexos (notas, apólices) abrem em nova aba: a aba nasce com um "Carregando" e só depois vai para o arquivo,
// assim não fica uma aba em branco enquanto o arquivo vem do servidor.
const PAGINA_CARREGANDO = nome => `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Carregando…</title>
<style>html,body{height:100%;margin:0}body{display:flex;align-items:center;justify-content:center;font-family:"Zalando Sans",system-ui,-apple-system,"Segoe UI",sans-serif;background:#f7f5fb;color:#26193f}
.c{display:flex;flex-direction:column;align-items:center;gap:16px;text-align:center;padding:24px}.s{width:44px;height:44px;border-radius:50%;border:4px solid #e6dcfb;border-top-color:#4E008E;animation:g .8s linear infinite}
b{font-size:17px}span{font-size:13px;color:#6b6480;max-width:320px;word-break:break-word}@keyframes g{to{transform:rotate(360deg)}}</style></head>
<body><div class="c"><div class="s" role="progressbar" aria-label="Carregando"></div><b>Carregando o arquivo…</b>${nome ? `<span>${esc(nome)}</span>` : ""}</div></body></html>`;
function abrirArquivo(url, nome) {
  const w = window.open("", "_blank");
  if (!w) { window.open(url, "_blank", "noopener"); return; }
  try { w.opener = null; w.document.write(PAGINA_CARREGANDO(nome)); w.document.close(); } catch (_) {}
  w.location.replace(url);
}
document.addEventListener("click", e => {
  const a = e.target.closest('a[href^="/v2/comissoes/api/arquivos/"][target="_blank"]');
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault(); closeMenu();
  abrirArquivo(new URL(a.getAttribute("href"), location.href).href, a.title || "");
});
async function copiar(txt) {
  try { await navigator.clipboard.writeText(txt); toast("Copiado. É só colar no WhatsApp ou no e-mail"); }
  catch(e) { const ta = document.createElement("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); toast("Copiado"); } catch(_) { toast("Não deu para copiar automaticamente"); } ta.remove(); }
}
// removivel: mostra "Remover arquivo" (a venda é salva sem o anexo)
function dropArquivo(drop, inp, get, set, removivel, tipos = "PDF ou imagem") {
  const draw = () => {
    const a = get();
    if (a) { drop.classList.add("has"); drop.innerHTML = `${icon("file-check")}<div><b>${esc(a.nome)}</b></div><div style="font-size:12px">${a.tamanho} KB · clique para trocar</div>${a.id && !a.file ? `<a class="btn btn-ghost btn-s" style="margin-top:10px" href="/v2/comissoes/api/arquivos/${encodeURIComponent(a.id)}?baixar=1" onclick="event.stopPropagation()">${icon("download")}Baixar arquivo</a>` : ""}${removivel ? ` <button type="button" class="btn btn-ghost btn-s" style="margin-top:10px" data-remover>${icon("trash-2")}Remover arquivo</button>` : ""}`;
      const rm = drop.querySelector("[data-remover]");
      if (rm) rm.onclick = e => { e.preventDefault(); e.stopPropagation(); set(null); inp.value = ""; draw(); }; }
    else { drop.classList.remove("has"); drop.innerHTML = `${icon("upload")}<div><b>Escolher arquivo</b> ou arraste aqui</div><div style="font-size:12px">${tipos}</div>`; }
  };
  const setFile = f => { if (!f) return; if (f.size > 10 * 1024 * 1024) return toast("O arquivo passa de 10 MB.", true); set({nome:f.name, tamanho:Math.round(f.size/1024), file:f}); draw(); };
  inp.onchange = () => setFile(inp.files[0]);
  drop.ondragover = e => { e.preventDefault(); drop.style.borderColor = "var(--roxo-claro)"; };
  drop.ondrop = e => { e.preventDefault(); setFile(e.dataTransfer.files[0]); };
  draw();
}

/* ---------------- gráfico empilhado ---------------- */
let CHART_DATA = {};
const SERIES_COMISSAO = [{key:"rep", nome:"Repasse ao franqueado", cor:"var(--roxo-escuro)"},{key:"roy", nome:"Royalties", cor:"var(--purple-300)"}];
// Gráfico de uma métrica só (Painel)
const METRICAS = {
  bruto: {nome:"Faturamento bruto", campo:"bruto", cor:"var(--roxo-escuro)"},
  liquido: {nome:"Faturamento líquido", campo:"liquido", cor:"var(--roxo-escuro)"},
  rep: {nome:"Comissão dos franqueados", campo:"rep", cor:"var(--roxo-escuro)"},
  roy: {nome:"Royalties", campo:"roy", cor:"var(--roxo-escuro)"}
};
// "Global": uma coluna por mês com as quatro métricas em camadas sobrepostas (não se somam: comissão + royalties = líquido).
// Cada cor vai da base até o próprio valor; a maior fica atrás. Tons de roxo do mais claro (bruto) ao mais escuro (royalties).
const SERIES_GLOBAL = [
  {key:"bruto", nome:"Faturamento bruto", cor:"var(--g1)"},
  {key:"liquido", nome:"Faturamento líquido", cor:"var(--g2)"},
  {key:"rep", nome:"Comissão do franqueado", cor:"var(--g3)"},
  {key:"roy", nome:"Royalties", cor:"var(--g4)"}
];
// Franqueado: cada barra é a comissão projetada do mês (roxo claro); a parte já paga vai preenchendo de baixo para cima no roxo escuro
const SERIES_FQ = [{key:"rec", nome:"Comissão recebida", cor:"var(--g4)"}, {key:"pend", nome:"Comissão projetada", cor:"var(--g2)"}];
function agregaMeses(ls, meses, modo) {
  return meses.map(m => {
    const doMes = ls.filter(l => l.mes === m), por = {};
    if (modo === "taxa") { const v = sum(doMes, l => l.taxa); return {m, por: {taxa: v}, tot: v, uns: doMes}; }
    if (modo === "fq") { const rep = sum(doMes, l => l.rep), rec = sum(doMes.filter(l => stOf(l) === "pago"), l => l.rep); return {m, por: {rec, pend: r2(rep - rec)}, tot: rep, bruto: sum(doMes, l => l.bruto), liq: sum(doMes, l => l.liquido), rep, roy: sum(doMes, l => l.roy)}; }
    if (modo === "global") { const bruto = sum(doMes, l => l.bruto), liq = sum(doMes, l => l.liquido), rep = sum(doMes, l => l.rep), roy = sum(doMes, l => l.roy); return {m, por: {bruto, liquido: liq, rep, roy}, tot: bruto, bruto, liq, rep, roy}; }
    if (METRICAS[modo]) { const v = sum(doMes, l => l[METRICAS[modo].campo]); por[modo] = v; return {m, por, tot: v, bruto: sum(doMes, l => l.bruto), liq: sum(doMes, l => l.liquido), rep: sum(doMes, l => l.rep), roy: sum(doMes, l => l.roy)}; }
    if (modo === "produto") doMes.forEach(l => por[l.venda.produtoId] = (por[l.venda.produtoId]||0) + l.liquido);
    else { por.rep = sum(doMes, l => l.rep); por.roy = sum(doMes, l => l.roy); }
    return {m, por, tot: sum(doMes, l => l.liquido), bruto: sum(doMes, l => l.bruto), rep: sum(doMes, l => l.rep), roy: sum(doMes, l => l.roy)};
  });
}
// Gráfico da taxa de franquia: uma coluna por mês com um pedaço por unidade (altura proporcional à taxa), a foto do
// franqueado dentro do pedaço e, embaixo do mês, quantas franquias foram vendidas. O mouse no pedaço mostra o franqueado.
const TX_CORES = ["var(--g4)", "var(--g3)", "var(--g5)", "var(--roxo-claro)", "var(--g2)"];
function chartTaxa(ls, meses, id, opts = {}) {
  const agg = agregaMeses(ls, meses, "taxa").map(a => ({...a, uns: [...a.uns].sort((p, q) => q.taxa - p.taxa)}));
  CHART_DATA[id] = {agg, series: [], modo: "taxa", ls};
  const W = opts.largura || 760, H = opts.altura || 300, L = 60, R = 8, T = 30, B = 50;
  const pw = W - L - R, ph = H - T - B;
  const maxRaw = Math.max(1, ...agg.map(a => a.tot)), raw = maxRaw / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(x => x * mag).find(st => st >= raw), max = step * 4;
  const colW = pw / Math.max(meses.length, opts.colunas || 0), bw = Math.min(48, colW * 0.56);
  const y = v => T + ph - v / max * ph;
  let g = "", hits = "", bars = "", fotos = "", labels = "", segs = "", defs = "";
  for (let i = 0; i <= 4; i++) { const yy = y(step * i); g += `<line class="${i ? "grid" : "base"}" x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}"/><text x="${L-8}" y="${yy+4}" text-anchor="end">${i ? brlK(step * i) : "0"}</text>`; }
  agg.forEach((a, i) => {
    const cx = L + colW * i + colW / 2, x = cx - bw / 2, n = a.uns.length;
    hits += `<rect class="hit" data-i="${i}" x="${L+colW*i}" y="${T-24}" width="${colW}" height="${ph+B}" rx="8"/>`;
    let acc = 0;
    a.uns.forEach((u, k) => {
      const y0 = y(acc), y1 = y(acc + u.taxa); acc += u.taxa;
      const gap = k > 0 ? 2 : 0, yb = y0 - gap, h = Math.max(1, y0 - y1 - gap), topo = k === n - 1, r = topo ? Math.min(5, h, bw / 2) : 0;
      bars += `<path d="M${x},${yb} V${yb-h+r} Q${x},${yb-h} ${x+r},${yb-h} H${x+bw-r} Q${x+bw},${yb-h} ${x+bw},${yb-h+r} V${yb} Z" fill="${TX_CORES[k % TX_CORES.length]}"/>`;
      // foto (ou iniciais) no meio do pedaço, quando cabe
      const rf = Math.min(bw / 2 - 5, h / 2 - 3, 15), cy = yb - h / 2, cid = `cp-${id}-${i}-${k}`;
      if (rf >= 7) {
        defs += `<clipPath id="${cid}"><circle cx="${cx}" cy="${cy}" r="${rf}"/></clipPath>`;
        fotos += u.f.fotoId ? `<circle cx="${cx}" cy="${cy}" r="${rf + 1.5}" fill="var(--card)"/><image href="/v2/comissoes/api/arquivos/${encodeURIComponent(u.f.fotoId)}" x="${cx-rf}" y="${cy-rf}" width="${rf*2}" height="${rf*2}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${cid})"/>`
          : `<circle cx="${cx}" cy="${cy}" r="${rf + 1.5}" fill="var(--card)"/><circle cx="${cx}" cy="${cy}" r="${rf}" fill="var(--purple-100)"/><text class="tx-ini" x="${cx}" y="${cy + rf * .36}" text-anchor="middle" style="font-size:${Math.max(8, rf * .9)}px">${esc(iniciais(nomeUni(u.f)))}</text>`;
      }
      segs += `<rect class="tseg" data-i="${i}" data-k="${k}" x="${x}" y="${yb-h}" width="${bw}" height="${h}"/>`;
    });
    if (a.tot > 0) labels += `<text class="tot-l" x="${cx}" y="${y(a.tot) - 7}" text-anchor="middle">${brl(a.tot)}</text>`;
    labels += `<text x="${cx}" y="${H-30}" text-anchor="middle">${mesCurto(a.m)}</text>`;
    if (n) labels += `<text class="tx-n" x="${cx}" y="${H-12}" text-anchor="middle">${n} franquia${n === 1 ? "" : "s"}</text>`;
  });
  const totN = sum(agg, a => a.uns.length);
  return `<div class="tx-resumo"><b class="num">${totN}</b> franquia${totN === 1 ? "" : "s"} vendida${totN === 1 ? "" : "s"} nos meses do gráfico</div>
    <div class="chart-box ${opts.largura ? "chart-largo" : ""}" id="cb-${id}"><svg class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Taxa de franquia por mês, por franqueado"><defs>${defs}</defs>${g}${hits}${bars}${fotos}${labels}${segs}</svg><div class="tt" id="tt-${id}"></div></div>`;
}
function bindTaxa(id) {
  const box = document.getElementById("cb-" + id); if (!box) return;
  const tt = document.getElementById("tt-" + id);
  box.querySelectorAll("path,line,image,circle,text").forEach(el => el.style.pointerEvents = "none");
  const pos = el => { const bb = box.getBoundingClientRect(), hb = el.getBoundingClientRect(); tt.classList.add("show");
    let left = hb.right - bb.left + 8 + box.scrollLeft; if (hb.right - bb.left + 8 + tt.offsetWidth > bb.width) left = hb.left - bb.left - tt.offsetWidth - 8 + box.scrollLeft;
    tt.style.left = Math.max(0, left) + "px"; tt.style.top = "4px"; };
  const pessoa = u => `<div class="rw"><span class="l tx-p">${avatarUni(u.f, "avatar-s")}<div class="tx-txt"><b>${esc(nomeUni(u.f))}</b><small class="muted">Unidade ${esc(u.f.codigo)}</small></div></span><b class="num">${brl(u.taxa)}</b></div>`;
  box.querySelectorAll(".hit, .tseg").forEach(h => {
    const show = () => {
      const a = CHART_DATA[id].agg[+h.dataset.i], n = a.uns.length;
      box.querySelectorAll(".hit.on").forEach(x => x.classList.remove("on")); box.querySelector(`.hit[data-i="${h.dataset.i}"]`)?.classList.add("on");
      const us = h.dataset.k != null ? [a.uns[+h.dataset.k]] : a.uns;
      const um = h.dataset.k != null;
      tt.innerHTML = `${um ? "" : `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${n} franquia${n === 1 ? "" : "s"} vendida${n === 1 ? "" : "s"}</span></div>`}
        ${us.map(pessoa).join("") || '<div class="muted">Nenhum contrato fechado</div>'}
        ${h.dataset.k == null && n > 1 ? `<div class="rw tot"><span>Total do mês</span><b class="num">${brl(a.tot)}</b></div>` : ""}`;
      pos(h);
    };
    h.addEventListener("mouseenter", show); h.addEventListener("click", show);
    h.addEventListener("mouseleave", () => { tt.classList.remove("show"); box.querySelectorAll(".hit.on").forEach(x => x.classList.remove("on")); });
  });
}
function chartMeses(ls, meses, id, modo, destaque, opts = {}) {
  if (modo === "taxa") return chartTaxa(ls, meses, id, opts);
  const series = modo === "taxa" ? [{key: "taxa", nome: "Taxa de franquia", cor: "var(--roxo-escuro)"}] : modo === "fq" ? SERIES_FQ : modo === "global" ? SERIES_GLOBAL : METRICAS[modo] ? [{key:modo, nome:METRICAS[modo].nome, cor:METRICAS[modo].cor}] : modo === "produto" ? DB.produtos.map(p => ({key:p.id, nome:p.nome, cor:p.cor})) : SERIES_COMISSAO;
  const agg = agregaMeses(ls, meses, modo);
  CHART_DATA[id] = {agg, series, modo, ls};
  const W = opts.largura || 760, H = opts.altura || 300, L = 60, R = 8, T = 30, B = 34;
  const pw = W - L - R, ph = H - T - B;
  const maxRaw = Math.max(1, ...agg.map(a => opts.escalaBruto || modo === "global" ? Math.max(a.tot, a.bruto) : a.tot));
  const raw = maxRaw/4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1,2,2.5,5,10].map(x => x*mag).find(st => st >= raw);
  const max = step*4;
  const colW = pw / Math.max(meses.length, opts.colunas || 0), bw = Math.min(40, colW*0.5);
  const y = v => T + ph - v/max*ph;
  let g = "";
  for (let i = 0; i <= 4; i++) { const yy = y(step*i); g += `<line class="${i ? "grid" : "base"}" x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}"/><text x="${L-8}" y="${yy+4}" text-anchor="end">${i ? brlK(step*i) : "0"}</text>`; }
  let bars = "", hits = "", labels = "";
  agg.forEach((a, i) => {
    const cx = L + colW*i + colW/2, x = cx - bw/2;
    if (a.m === destaque && modo !== "global") bars += `<rect class="now" x="${L+colW*i+2}" y="${T-24}" width="${colW-4}" height="${ph+24}" rx="10"/>`;
    if (modo === "global") {
      if (a.m === destaque) bars += `<rect class="now" x="${L+colW*i+2}" y="${T-24}" width="${colW-4}" height="${ph+24}" rx="10"/>`;
      // camadas da maior para a menor, todas a partir da base; 2px de folga (cor do fundo) no topo das que ficam na frente
      const camadas = series.filter(sr => a.por[sr.key] > 0).sort((p, q) => a.por[q.key] - a.por[p.key]), yb = y(0);
      camadas.forEach((sr, k) => {
        const h = Math.max(1, yb - y(a.por[sr.key])), r = Math.min(4, h, bw/2);
        bars += `<path d="M${x},${yb} V${yb-h+r} Q${x},${yb-h} ${x+r},${yb-h} H${x+bw-r} Q${x+bw},${yb-h} ${x+bw},${yb-h+r} V${yb} Z" fill="${sr.cor}"${k ? ` stroke="var(--card)" stroke-width="2" paint-order="stroke"` : ""}/>`;
      });
      if (a.tot > 0) labels += `<text class="tot-l" x="${cx}" y="${y(a.tot) - 7}" text-anchor="middle">${brl(a.tot)}</text>`;
      const cur = a.m === destaque;
      labels += `<text x="${cx}" y="${H-14}" text-anchor="middle" style="${cur ? "fill:var(--roxo-escuro);font-weight:700" : ""}">${mesCurto(a.m)}</text>`;
      hits += `<rect class="hit" data-i="${i}" x="${L+colW*i}" y="${T-24}" width="${colW}" height="${ph+B}" rx="8"/>`;
      return;
    }
    let acc = 0;
    const segs = series.filter(sr => a.por[sr.key] > 0);
    segs.forEach((sr, k) => {
      const v = a.por[sr.key]; const y0 = y(acc), y1 = y(acc+v); acc += v;
      let h = y0 - y1; const top = k === segs.length-1;
      const gap = k > 0 && h > 3 ? 2 : 0; const yb = y0 - gap; h = Math.max(1, h - gap);
      if (top) { const r = Math.min(4, h, bw/2); bars += `<path d="M${x},${yb} V${yb-h+r} Q${x},${yb-h} ${x+r},${yb-h} H${x+bw-r} Q${x+bw},${yb-h} ${x+bw},${yb-h+r} V${yb} Z" fill="${sr.cor}"/>`; }
      else bars += `<rect x="${x}" y="${yb-h}" width="${bw}" height="${h}" fill="${sr.cor}"/>`;
    });
    if (a.tot > 0) labels += `<text class="tot-l" x="${cx}" y="${y(a.tot) - 7}" text-anchor="middle">${brl(a.tot)}</text>`;
    const cur = a.m === destaque;
    labels += `<text x="${cx}" y="${H-14}" text-anchor="middle" style="${cur ? "fill:var(--roxo-escuro);font-weight:700" : ""}">${mesCurto(a.m)}</text>`;
    hits += `<rect class="hit" data-i="${i}" x="${L+colW*i}" y="${T-24}" width="${colW}" height="${ph+B}" rx="8"/>`;
  });
  // legenda fixa no gráfico do franqueado e no Global (as cores não somem quando o período não tem aquele valor)
  const usados = modo === "fq" || modo === "global" ? series : series.filter(sr => agg.some(a => a.por[sr.key] > 0));
  const legend = series.length === 1 ? "" : `<div class="legend">${usados.map(sr => `<span><span class="dot" style="background:${sr.cor}"></span>${esc(sr.nome)}</span>`).join("")}</div>`;
  return `${legend}<div class="chart-box ${opts.largura ? "chart-largo" : ""}" id="cb-${id}"><svg class="chart-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="${modo === "global" ? "Faturamento bruto, líquido, comissão e royalties por mês" : esc(series.map(sr => sr.nome).join(", ")) + " por mês"}">${g}${hits}${bars}${labels}</svg><div class="tt" id="tt-${id}"></div></div>`;
}
function bindChart(id) {
  const box = document.getElementById("cb-" + id); if (!box) return;
  const tt = document.getElementById("tt-" + id);
  box.querySelectorAll("path,line,rect:not(.hit)").forEach(el => el.style.pointerEvents = "none");
  box.querySelectorAll(".hit").forEach(h => {
    const show = () => {
      const {agg, series} = CHART_DATA[id]; const a = agg[+h.dataset.i];
      box.querySelectorAll(".hit.on").forEach(x => x.classList.remove("on")); h.classList.add("on");
      const linhasTt = series.filter(sr => a.por[sr.key] > 0).reverse().map(sr => `<div class="rw"><span class="l"><span class="dot" style="background:${sr.cor}"></span>${esc(sr.nome)}</span><b class="num">${brl(a.por[sr.key])}</b></div>`).join("");
      if (CHART_DATA[id].modo === "taxa") {
        tt.innerHTML = `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${a.uns.length} contrato${a.uns.length === 1 ? "" : "s"}</span></div>
          ${a.uns.map(l => `<div class="rw"><span class="l">${esc(l.f.codigo)} · ${esc(nomeUni(l.f).split(" ")[0])}</span><span class="num">${brl(l.taxa)}</span></div>`).join("") || '<div class="muted">Nenhum contrato fechado</div>'}
          ${a.uns.length > 1 ? `<div class="rw tot"><span>Total</span><b class="num">${brl(a.tot)}</b></div>` : ""}`;
      } else if (CHART_DATA[id].modo === "fq") {
        // ordem: projetada, falta receber (em vermelho) e recebida
        tt.innerHTML = `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${a.m > MES_ATUAL ? "previsto" : ""}</span></div>
          <div class="rw"><span class="l"><span class="dot" style="background:${SERIES_FQ[1].cor}"></span>Comissão projetada</span><b class="num">${brl(a.tot)}</b></div>
          <div class="rw" style="color:var(--danger-ink)"><span class="l"><span class="dot" style="background:var(--danger)"></span>Falta receber</span><b class="num" style="color:var(--danger-ink)">${brl(a.por.pend)}</b></div>
          <div class="rw"><span class="l"><span class="dot" style="background:${SERIES_FQ[0].cor}"></span>Comissão recebida</span><b class="num">${brl(a.por.rec)}</b></div>
          <div class="muted" style="font-size:12px;margin-top:6px">Clique para ver as parcelas</div>`;
      } else if (CHART_DATA[id].modo === "global") {
        tt.innerHTML = `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${a.m > MES_ATUAL ? "previsto" : ""}</span></div>${series.map(sr => `<div class="rw"><span class="l"><span class="dot" style="background:${sr.cor}"></span>${esc(sr.nome)}</span><b class="num">${brl(a.por[sr.key])}</b></div>`).join("")}`;
      } else if (METRICAS[CHART_DATA[id].modo]) {
        const md = CHART_DATA[id].modo, lin = (k, nome, v) => `<div class="rw"><span class="${k === md ? "" : "muted"}">${nome}</span>${k === md ? `<b class="num">${brl(v)}</b>` : `<span class="num">${brl(v)}</span>`}</div>`;
        tt.innerHTML = `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${a.m > MES_ATUAL ? "previsto" : ""}</span></div>${isFranq() ? lin("rep","Comissão",a.rep) : lin("bruto","Faturamento bruto",a.bruto) + lin("liquido","Faturamento líquido",a.liq) + lin("rep","Comissão dos franqueados",a.rep) + lin("roy","Royalties",a.roy)}`;
      } else
      tt.innerHTML = `<div class="h"><span>${mesLongo(a.m)}</span><span class="muted" style="font-weight:500">${a.m > MES_ATUAL ? "previsto" : ""}</span></div>${linhasTt || '<div class="muted">Sem repasses</div>'}
        <div class="rw tot"><span>Faturamento líquido</span><b class="num">${brl(a.tot)}</b></div>
        ${a.tot ? `<div class="rw"><span class="muted">Faturamento bruto</span><span class="num">${brl(a.bruto)}</span></div>${CHART_DATA[id].modo === "produto" ? `<div class="rw"><span class="muted">Repasse</span><span class="num">${brl(a.rep)}</span></div><div class="rw"><span class="muted">Royalties</span><span class="num">${brl(a.roy)}</span></div>` : ""}` : ""}`;
      const bb = box.getBoundingClientRect(), hb = h.getBoundingClientRect();
      tt.classList.add("show");
      let left = hb.right - bb.left + 8 + box.scrollLeft;
      if (hb.right - bb.left + 8 + tt.offsetWidth > bb.width) left = hb.left - bb.left - tt.offsetWidth - 8 + box.scrollLeft;
      tt.style.left = Math.max(0, left) + "px"; tt.style.top = "4px";
    };
    // no painel do franqueado, clicar no mês abre as parcelas que formam o valor da barra
    h.addEventListener("mouseenter", show); h.addEventListener("click", () => id === "geral" && (isFranq() || CHART_DATA[id].modo === "rep") ? (tt.classList.remove("show"), dlgComissaoMes(CHART_DATA[id].agg[+h.dataset.i].m)) : show());
    h.addEventListener("mouseleave", () => { tt.classList.remove("show"); h.classList.remove("on"); });
  });
}
let MODO_G = "comissao";
const segModo = fn => `<div class="seg" role="group" aria-label="Dividir colunas por"><button class="${MODO_G==="comissao"?"on":""}" onclick="MODO_G='comissao';${fn}">Repasse e royalties</button><button class="${MODO_G==="produto"?"on":""}" onclick="MODO_G='produto';${fn}">Por produto</button></div>`;

/* ---------------- telas ---------------- */
// Nome do sistema: embaixo do logo na barra lateral, no topo da tela de entrada e no título da aba (index.html)
const NOME_SISTEMA = "Gestão e provisionamento de comissões";
function telaEntrada(titulo, sub, campos, botao, erro, rodape) {
  $("#app").innerHTML = `
  <div class="login">
    <div class="glass g1"></div><div class="glass g2"></div><div class="glass g3"></div>
    <div class="login-box">
      <img class="logo" src="${LOGO_BRANCO}" alt="best Franquias">
      <form class="login-card" id="f-login">
        <div class="overline" style="margin-bottom:8px">${NOME_SISTEMA}</div>
        <h1>${titulo}</h1>
        <p class="muted" style="margin:0 0 24px">${sub}</p>
        ${campos}
        <div class="err" id="l-err" ${erro ? "" : "hidden"}>${esc(erro || "")}</div>
        <button class="btn btn-primary btn-block" type="submit">${botao}</button>
        ${rodape || ""}
      </form>
    </div>
  </div>`;
}
function telaLogin(erro) {
  telaEntrada("Entrar", "Use o e-mail e a senha cadastrados pelo administrador.", `
    <div class="field"><label for="l-email">E-mail</label><input class="input" id="l-email" type="email" required autocomplete="username"></div>
    <div class="field"><label for="l-senha">Senha</label><input class="input" id="l-senha" type="password" required autocomplete="current-password"></div>`, "Entrar", erro);
  $("#f-login").onsubmit = async e => {
    e.preventDefault(); const btn = e.submitter; btn.disabled = true;
    try {
      await api("POST", "/login", {email:$("#l-email").value.trim(), senha:$("#l-senha").value});
      await recarregar(); if (!location.hash || location.hash === "#") location.hash = "#/painel"; render();
    } catch (er) { const el = $("#l-err"); el.hidden = false; el.textContent = er.message; btn.disabled = false; }
  };
}
function telaSetup() {
  telaEntrada("Primeiro acesso", "Crie o acesso do administrador. Depois você cadastra as outras pessoas em Configurações.", `
    <div class="field"><label for="s-nome">Seu nome</label><input class="input" id="s-nome" required autocomplete="name"></div>
    <div class="field"><label for="s-email">E-mail</label><input class="input" id="s-email" type="email" required autocomplete="username"></div>
    <div class="field"><label for="s-senha">Senha</label><input class="input" id="s-senha" type="password" minlength="8" required autocomplete="new-password"><span class="help">Mínimo de 8 caracteres.</span></div>
    <div class="field"><label for="s-senha2">Repita a senha</label><input class="input" id="s-senha2" type="password" minlength="8" required autocomplete="new-password"></div>`, "Criar administrador");
  $("#f-login").onsubmit = async e => {
    e.preventDefault(); const btn = e.submitter, el = $("#l-err");
    if ($("#s-senha").value !== $("#s-senha2").value) { el.hidden = false; el.textContent = "As senhas não são iguais."; return; }
    btn.disabled = true;
    try { await api("POST", "/setup", {nome:$("#s-nome").value.trim(), email:$("#s-email").value.trim(), senha:$("#s-senha").value}); await recarregar(); location.hash = "#/config"; render(); toast("Administrador criado. Comece cadastrando os CNPJs da Be.Smart."); }
    catch (er) { el.hidden = false; el.textContent = er.message; btn.disabled = false; }
  };
}
function navItems() {
  // Ordem do menu: Visão geral, Vendas, Regra de comissões, Simulador, Comparativo SplitC, Notas fiscais, Franquias, Ranking, Configurações
  const it = [["painel","Visão geral","layout-dashboard"],["vendas","Vendas","receipt-text"]];
  if (isAdmin()) it.push(["comissoes","Regra de comissões","percent"], ["simular","Simulador","calculator"]);
  // Simulador por PDF fora do menu por enquanto (pausado); o código continua aqui. Para voltar, troque para true.
  if (isAdmin() && SIMULADOR_ATIVO) it.push(["simulador","Simulador por PDF","calculator"]);
  if (!isFranq()) it.push(["comparativo","Comparativo SplitC","file-spreadsheet"]);
  it.push(["notas","Notas fiscais","file-text"],["franquias","Franquias","store"],["ranking","Ranking","trophy"]);
  if (isAdmin()) it.push(["config","Configurações","settings"]);
  if (isFranq()) return it.filter(([r]) => ["painel", "vendas", "notas"].includes(r));
  return it;
}
function shell(rota, conteudo) {
  const u = me();
  // Perfil: no computador fica no rodapé da barra lateral; no celular (sem barra lateral), no topo do conteúdo
  const chip = (cls, seta) => `<button class="user-chip ${cls}" data-menu="perfil" aria-haspopup="menu" aria-label="Perfil: ${esc(u.nome)}" title="${esc(u.nome)}" onclick="menuPerfil(this)">${avatar(u)}<span class="user-txt"><b>${esc(u.nome)}</b><span>${isFranq() && franqById(u.franquiaId) ? esc(uniLabel(franqById(u.franquiaId))) : PERFIS[u.perfil] || ""}</span></span>${icon(seta)}</button>`;
  const nav = navItems().map(([r,t,ic]) => `<a class="nav-a ${rota === r ? "active" : ""}" href="#/${r}" title="${t}">${icon(ic)}${t}</a>`).join("");
  $("#app").innerHTML = `
  <div class="shell">
    <aside class="side">
      <div class="side-marca" title="${NOME_SISTEMA}"><img class="logo" src="${LOGO_BRANCO}" alt="best Franquias"><span class="side-nome">${NOME_SISTEMA}</span></div>
      <nav>${nav}</nav>
      ${VER ? "" : chip("user-chip-side", "chevrons-up-down")}
      ${VER ? `<div class="visao-side">${icon("eye")}<div><b>Visualizando como franqueado</b><span>${esc(me().nome)} · ${esc(uniLabel(franqById(me().franquiaId)))}</span><button type="button" onclick="sairDaVisao()">Voltar ao meu acesso</button></div></div>` : ""}
    </aside>
    <div style="min-width:0">
      <div class="topbar"><img src="${LOGO_BRANCO}" alt="best Franquias">${nav}${VER ? `<a class="nav-a" href="#" onclick="sairDaVisao();return false">${icon("log-out")}Voltar ao meu acesso</a>` : ""}</div>
      <main class="main"><div class="wrap">
        ${VER ? "" : `<div class="userbar">${chip("", "chevron-down")}</div>`}
        ${conteudo}</div></main>
    </div>
  </div>`;
  menuNoBestPipe(rota);
}
// No BestPipe, as telas ficam no menu lateral dele (v2/comissoes.html); sem o menu, segue a faixa de abas em cima.
// Vendo como franqueado, a faixa continua: é nela que está o botão de voltar.
function menuNoBestPipe(rota) {
  const moldura = window.parent !== window && window.parent.BP_COMISSOES;
  const itens = VER ? [] : navItems().map(([r, t, ic]) => ({rota: r, nome: t, icone: icon(ic)}));
  document.documentElement.classList.toggle("sem-faixa", !!(moldura && moldura.menu(itens, rota)));
  const faixa = $(".topbar"), aberta = faixa && faixa.querySelector(".active"); // a tela aberta fica à vista na faixa
  if (aberta) faixa.scrollLeft = aberta.offsetLeft - (faixa.clientWidth - aberta.offsetWidth) / 2;
}
const iniciais = n => String(n || "").trim().split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join("") || "?";
// O franqueado usa a foto da unidade dele (a mesma do ranking e das listas)
const fotoDe = u => u.perfil === "franqueado" ? (franqById(u.franquiaId)?.fotoId || null) : u.fotoId;
const avatar = (u, cls = "avatar") => fotoDe(u) ? `<img class="${cls}" src="/v2/comissoes/api/arquivos/${encodeURIComponent(fotoDe(u))}" alt="">` : `<span class="${cls}" aria-hidden="true">${esc(iniciais(u.nome))}</span>`;
const avatarUni = (f, cls = "avatar-s") => f && f.fotoId ? `<img class="${cls}" src="/v2/comissoes/api/arquivos/${encodeURIComponent(f.fotoId)}" alt="">` : `<span class="${cls}" aria-hidden="true">${esc(iniciais(f ? nomeUni(f) : ""))}</span>`;
// Logo do fornecedor: o enviado (R2) vale antes do padrão que vem com o sistema (frontend/assets/fornecedores/); sem logo, as iniciais
const logoSrc = f => f && f.logoId ? "/v2/comissoes/api/arquivos/" + encodeURIComponent(f.logoId) : f && f.logoPadrao ? "/static/comissoes/assets/fornecedores/" + encodeURIComponent(f.logoPadrao) : "";
const logoForn = (f, cls = "logo-forn") => logoSrc(f) ? `<img class="${cls}" src="${logoSrc(f)}" alt="" loading="lazy">` : `<span class="${cls} sem" aria-hidden="true">${esc(iniciais(f ? f.nome : ""))}</span>`;
// Escolhe uma imagem e devolve o id dela já enviada
function escolheFoto(salva) {
  const inp = document.createElement("input"); inp.type = "file"; inp.accept = "image/png,image/jpeg,image/webp";
  inp.onchange = async () => {
    const f = inp.files[0]; if (!f) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(f.type)) return toast("Envie uma imagem PNG, JPG ou WEBP.", true);
    if (f.size > 5 * 1024 * 1024) return toast("A foto passa de 5 MB.", true);
    try { salva(await enviaArquivo({file: f})); } catch (e) { toast(e.message, true); }
  };
  inp.click();
}
function menuPerfil(btn) {
  if (btn.classList.contains("user-chip-side")) setTimeout(() => { const m = $("#menu"), r = btn.getBoundingClientRect(); if (m && m.dataset.for === "perfil") { m.style.left = r.left + "px"; m.style.top = Math.max(8, r.top - m.offsetHeight - 6) + "px"; m.style.minWidth = r.width + "px"; } });
  if (VER) return openMenu(btn, `<div class="menu-head"><b>${esc(me().nome)}</b><span>Visualização como franqueado</span></div><button onclick="closeMenu();sairDaVisao()">${icon("log-out")}Sair da visualização</button>`);
  openMenu(btn, `<div class="menu-head"><b>${esc(me().nome)}</b><span>${esc(me().email)}</span></div>
    <button onclick="closeMenu();trocarFoto()">${icon("camera")}${fotoDe(me()) ? "Trocar minha foto" : "Colocar minha foto"}</button>
    ${fotoDe(me()) ? `<button onclick="closeMenu();acao(()=>api('PUT','/minha-foto',{arquivoId:null}),'Foto removida')">${icon("image-off")}Remover minha foto</button>` : ""}
    <button onclick="closeMenu();dlgMinhaSenha()">${icon("key-round")}Trocar minha senha</button>
    <button class="danger" onclick="closeMenu();sair()">${icon("log-out")}Sair</button>`);
}
function trocarFoto() {
  const inp = document.createElement("input"); inp.type = "file"; inp.accept = "image/png,image/jpeg,image/webp";
  inp.onchange = () => {
    const f = inp.files[0]; if (!f) return;
    if (!["image/png", "image/jpeg", "image/webp"].includes(f.type)) return toast("Envie uma imagem PNG, JPG ou WEBP.", true);
    if (f.size > 5 * 1024 * 1024) return toast("A foto passa de 5 MB.", true);
    acao(async () => { const id = await enviaArquivo({file: f}); await api("PUT", "/minha-foto", {arquivoId: id}); }, "Foto atualizada");
  };
  inp.click();
}
async function sair() { VER = null; guardaVer(null); try { await api("POST", "/logout"); } catch (e) {} SESSAO = null; DB = null; location.hash = ""; telaLogin(); }
function dlgMinhaSenha() {
  openDialog(`${dlgHead("Trocar minha senha")}
  <form id="f-ms">
    <div class="field"><label for="ms-a">Senha atual</label><input class="input" id="ms-a" type="password" required autocomplete="current-password"></div>
    <div class="field"><label for="ms-n">Nova senha</label><input class="input" id="ms-n" type="password" minlength="8" required autocomplete="new-password"><span class="help">Mínimo de 8 caracteres.</span></div>
    <div class="err" id="ms-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Trocar senha</button></div>
  </form>`);
  $("#f-ms").onsubmit = async e => {
    e.preventDefault(); const btn = e.submitter; btn.disabled = true;
    try { await api("PUT", "/minha-senha", {atual:$("#ms-a").value, nova:$("#ms-n").value}); closeDialog(); toast("Senha trocada"); }
    catch (er) { const el = $("#ms-err"); el.hidden = false; el.textContent = er.message; btn.disabled = false; }
  };
}
function confirmar(titulo, sub, rotulo, fn) {
  openDialog(`${dlgHead(titulo, sub)}<div class="dialog-foot"><button class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-danger" id="cf-ok">${rotulo}</button></div>`);
  $("#cf-ok").onclick = e => fn(e.currentTarget);
}

/* ---- Painel ---- */
let PF = {f:"", m:""};
let PG = {start:null}, MET_G = "global", VAL = "total"; // o gráfico do painel sempre abre no Global
const diffM = (a, b) => (+b.slice(0,4) - +a.slice(0,4)) * 12 + (+b.slice(5) - +a.slice(5));
const DICA_BRUTO = () => "Faturamento recebido pela Be.Smart antes de aplicado o imposto (" + impostoTxt() + ")";
const DICA_LIQ = () => "Faturamento recebido pela Be.Smart depois de aplicado o imposto (" + impostoTxt() + ")";
document.addEventListener("mouseover", e => { const b = e.target.closest && e.target.closest(".tip, [data-tip]"); if (b) mostraDica(b); });
document.addEventListener("focusin", e => { if (e.target.classList && e.target.classList.contains("tip")) mostraDica(e.target); });
document.addEventListener("mouseout", e => { if (e.target.closest && e.target.closest(".tip, [data-tip]")) $("#dica")?.remove(); });
document.addEventListener("focusout", () => $("#dica")?.remove());
// Letras da coluna "Valores (sistema)" do Comparativo SplitC (dica ao passar o mouse)
const SPC_LETRAS = {B: "B - Bruto: o que o parceiro paga à Be.Smart pela parcela, antes do imposto.", L: "L - Líquido: o bruto menos o imposto da categoria.", C: "C - Comissão: a parte do franqueado (% da unidade sobre o líquido).", R: "R - Royalties: o que fica com a Best (líquido menos a comissão)."};
function mostraDica(b) {
  $("#dica")?.remove();
  const d = document.createElement("div"); d.id = "dica"; d.className = "dica"; d.setAttribute("role", "tooltip"); d.textContent = b.dataset.tip; document.body.appendChild(d);
  const r = b.getBoundingClientRect(), w = d.offsetWidth;
  d.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px";
  d.style.top = (r.bottom + 8) + "px";
}
const dica = txt => `<button type="button" class="tip" aria-label="${esc(txt)}" data-tip="${esc(txt)}">${icon("info")}</button>`;
// Painel do franqueado: foto, nome e unidade em destaque
const cabecalhoFranqueado = f => `<div class="fq-head">${avatarUni(f, "fq-foto")}<div><div class="overline">${esc(uniLabel(f))}</div><h1>${esc(nomeUni(f))}</h1><div class="muted">Sua unidade${PF.m ? " · " + mesLongo(PF.m) : ""}</div></div></div>`;
function telaPainel() {
  if (isFranq()) { MET_G = "fq"; VAL = "total"; } // franqueado: sem filtro de valores; o gráfico mostra recebida × a receber
  // Valores: "Total" = todas as parcelas que contam; "Realizado" = só as parcelas já pagas ao franqueado
  const real = VAL === "real";
  const todas = real ? linhas().filter(l => stOf(l) === "pago") : linhas();
  const ls = PF.f ? todas.filter(l => l.venda.franquiaId === PF.f) : todas;
  const per = PF.m ? ls.filter(l => l.mes === PF.m) : ls;
  const vendas = DB.vendas.filter(v => (!PF.m || ymOf(v.data) === PF.m) && (!PF.f || v.franquiaId === PF.f));
  const noPer = PF.m ? " em " + mesNome(PF.m) : "";
  // janela do gráfico: 12 meses, começando no mês anterior ao atual (o franqueado recebe o que vendeu no mês anterior);
  // vai do primeiro recebimento ao último previsto. Com um mês escolhido no filtro, o gráfico mostra só ele.
  const mesesDados = [...new Set(ls.map(l => l.mes))].sort();
  const COLS = innerWidth < 700 || isFranq() ? 6 : 12; // no celular (e no painel do franqueado, com o gráfico em meia tela), 6 meses
  let grafico = `<div class="empty">Ainda não há valores. Eles aparecem aqui quando você cadastrar as vendas.</div>`;
  if (PF.m) {
    grafico = chartMeses(ls, [PF.m], "geral", MET_G, "", {largura:COLS === 6 ? 460 : 1000, altura:320, colunas:1, escalaBruto:!isFranq()}) + `
      <div class="chart-nav"><span class="muted">Só ${mesLongo(PF.m)}. Para ver os outros meses, escolha "Todos os meses" no filtro.</span></div>`;
  } else if (mesesDados.length) {
    const ini = mesesDados[0], fim = mesesDados[mesesDados.length-1];
    const base = addM(MES_ATUAL, -1);
    if (PG.start == null) PG.start = base > fim ? (diffM(ini, fim) >= COLS ? addM(fim, -(COLS-1)) : ini) : (base < ini ? ini : base);
    if (PG.start < ini) PG.start = ini;
    if (PG.start > fim) PG.start = fim;
    const ate = diffM(PG.start, fim) >= COLS ? addM(PG.start, COLS-1) : fim;
    const meses = Array.from({length: diffM(PG.start, ate) + 1}, (_,i) => addM(PG.start, i));
    const podeVoltar = PG.start > ini, podeAvancar = ate < fim;
    grafico = chartMeses(ls, meses, "geral", MET_G, "", {largura:COLS === 6 ? 460 : 1000, altura:320, colunas:COLS, escalaBruto:!isFranq()}) + `
      <div class="chart-nav">
        <button class="icon-btn" aria-label="Mês anterior" ${podeVoltar ? "" : "disabled"} onclick="PG.start=addM(PG.start,-1);telaPainel()">${icon("chevron-left")}</button>
        <span class="muted num">${mesCurto(meses[0])} – ${mesCurto(meses[meses.length-1])}</span>
        <button class="icon-btn" aria-label="Próximo mês" ${podeAvancar ? "" : "disabled"} onclick="PG.start=addM(PG.start,1);telaPainel()">${icon("chevron-right")}</button>
      </div>`;
  }
  const unidadesF = DB.franquias.filter(f => !PF.f || f.id === PF.f);
  // Taxa de franquia: cada unidade entra no mês da data de fechamento do contrato, com o valor da taxa do cadastro
  const txTodas = unidadesF.filter(f => f.dataContrato && f.taxaFranquia > 0).map(f => ({f, mes: f.dataContrato.slice(0, 7), taxa: f.taxaFranquia}));
  const txPer = PF.m ? txTodas.filter(l => l.mes === PF.m) : txTodas;
  const txSem = unidadesF.filter(f => !f.dataContrato || !(f.taxaFranquia > 0));
  let graficoTx = `<div class="empty">Nenhuma unidade com data de fechamento do contrato e valor da taxa de franquia. Preencha em Franquias → Editar.</div>`;
  if (PF.m) graficoTx = chartMeses(txTodas, [PF.m], "taxa", "taxa", "", {largura:COLS === 6 ? 460 : 1000, altura:280, colunas:1}) + `<div class="chart-nav"><span class="muted">Só ${mesLongo(PF.m)}. Para ver os outros meses, escolha "Todos os meses" no filtro.</span></div>`;
  else if (txTodas.length) {
    const ms = txTodas.map(l => l.mes).sort(), ini = ms[0], fim = ms[ms.length - 1];
    if (PG.tx == null) PG.tx = diffM(ini, fim) >= COLS ? addM(fim, -(COLS - 1)) : ini; // abre nos contratos mais recentes
    if (PG.tx < ini) PG.tx = ini;
    if (PG.tx > fim) PG.tx = fim;
    const ate = diffM(PG.tx, fim) >= COLS ? addM(PG.tx, COLS - 1) : fim, meses = Array.from({length: diffM(PG.tx, ate) + 1}, (_, i) => addM(PG.tx, i));
    graficoTx = chartMeses(txTodas, meses, "taxa", "taxa", "", {largura:COLS === 6 ? 460 : 1000, altura:280, colunas:COLS}) + `
      <div class="chart-nav">
        <button class="icon-btn" aria-label="Mês anterior" ${PG.tx > ini ? "" : "disabled"} onclick="PG.tx=addM(PG.tx,-1);telaPainel()">${icon("chevron-left")}</button>
        <span class="muted num">${mesCurto(meses[0])} – ${mesCurto(meses[meses.length-1])}</span>
        <button class="icon-btn" aria-label="Próximo mês" ${ate < fim ? "" : "disabled"} onclick="PG.tx=addM(PG.tx,1);telaPainel()">${icon("chevron-right")}</button>
      </div>`;
  }
  const txTot = sum(txPer, l => l.taxa);
  const blocoTaxa = `<div class="painel-sec"><span class="ps-ic">${icon("store")}</span><div><h2>Taxa de franquia</h2><p>Valor da taxa de franquia de cada unidade, no mês da data de fechamento do contrato. Os cards e o gráfico abaixo são desta parte.</p></div></div>
    <div class="kpis kpis3">
      <div class="kpi"><div class="overline">${PF.m ? "Contratos fechados no mês" : "Contratos fechados"}</div><div class="v num">${txPer.length}</div></div>
      <div class="kpi brand"><div class="overline kpi-tit">Faturamento da taxa de franquia ${dica("Soma do valor da taxa de franquia (Franquias → Editar) das unidades, pela data de fechamento do contrato." + (PF.m ? " Só os contratos fechados no mês escolhido." : ""))}</div><div class="v num">${brl(txTot)}</div></div>
      <div class="kpi"><div class="overline">Taxa média por contrato</div><div class="v num">${txPer.length ? brl(r2(txTot / txPer.length)) : "—"}</div></div>
    </div>
    <div class="card"><div class="card-head" style="margin-bottom:12px"><div><h2>Taxa de franquia por mês</h2><div class="muted" style="font-size:13px">Mês da data de fechamento do contrato.</div></div></div>${graficoTx}
      ${txSem.length ? `<p class="muted" style="font-size:13px;margin:14px 0 0">${txSem.length === 1 ? "1 unidade fica" : `${txSem.length} unidades ficam`} de fora por não ter data de fechamento do contrato ou valor da taxa: ${txSem.map(f => esc(f.codigo)).join(", ")}.</p>` : ""}</div>`;
  const porFranq = unidadesF.map(f => {
    const m = per.filter(l => l.venda.franquiaId === f.id);
    // taxa de franquia: com um mês escolhido, entra só no mês do fechamento do contrato
    const taxa = f.taxaFranquia && (!PF.m || (f.dataContrato || "").slice(0, 7) === PF.m) ? f.taxaFranquia : 0;
    const bruto = sum(m,l=>l.bruto), roy = sum(m,l=>l.roy);
    return {f, nv: vendas.filter(v => v.franquiaId === f.id).length, bruto, liq:sum(m,l=>l.liquido), roy, rep:sum(m,l=>l.rep), mst:sum(m,l=>l.mst),
      taxa, fatTot: r2(taxa + (bruto || 0)), recTot: r2(taxa + (roy || 0))};
  });
  // Receita da franqueadora por unidade: taxa de franquia + LTV (as vendas). Faturamento total = taxa + bruto; receita total = taxa + royalties
  const DICA_FAT_TOT = "Faturamento total = taxa de franquia + faturamento bruto das vendas (LTV)." + (PF.m ? " Com um mês escolhido, a taxa de franquia entra só no mês do fechamento do contrato." : "");
  const DICA_REC_TOT = "Receita total = taxa de franquia + royalties. É o que a unidade gera de receita para a franqueadora (os royalties MF, do master, saem dos royalties)." + (PF.m ? " Com um mês escolhido, a taxa de franquia entra só no mês do fechamento do contrato." : "");
  const rtV = v => v ? brl(v) : '<span class="rt-zero">—</span>'; // zero vira traço, para a tabela ficar mais limpa
  const totTaxa = sum(porFranq,l=>l.taxa), totFat = sum(porFranq,l=>l.fatTot), totRec = sum(porFranq,l=>l.recTot);
  const thBruto = dica(DICA_BRUTO()), thLiq = dica(DICA_LIQ());
  const vBruto = v => v == null ? '<span class="muted">—</span>' : brl(v);
  const subRT = (real ? "Só as parcelas já pagas ao franqueado" : "Todas as parcelas a receber") + (PF.m ? ", em " + mesNome(PF.m) + "." : ", todos os meses.");
  const opMes = [...new Set(todas.map(l => l.mes))].sort().reverse();
  const seg = `<button class="${MET_G==="global"?"on":""}" onclick="MET_G='global';telaPainel()">Global</button>` + Object.entries(METRICAS).map(([k, m]) => `<button class="${MET_G===k?"on":""}" onclick="MET_G='${k}';telaPainel()">${m.nome}</button>`).join("");
  const mst = sum(per,l=>l.mst);
  shell("painel", `
    <div class="page-head">${isFranq() && franqById(me().franquiaId) ? cabecalhoFranqueado(franqById(me().franquiaId)) : `<div><div class="overline">${PF.f ? esc(uniLabel(franqById(PF.f))) : "Todas as unidades"}${PF.m ? " · " + mesLongo(PF.m) : ""}</div><h1>Visão geral</h1></div>`}
      <div class="page-filters">
        ${isFranq() ? "" : `<div class="field"><label for="pf-v">Valores</label><select class="select" id="pf-v" onchange="VAL=this.value;PG.start=null;PG.tx=null;telaPainel()"><option value="total" ${real?"":"selected"}>${isFranq() ? "Projetada" : "Total"}</option><option value="real" ${real?"selected":""}>${isFranq() ? "Realizada" : "Realizado"}</option></select></div>`}
        ${isFranq() ? "" : `<div class="field"><label for="pf-f">Unidade</label><select class="select" id="pf-f" onchange="PF.f=this.value;PG.start=null;PG.tx=null;telaPainel()"><option value="">Todas as unidades</option>${DB.franquias.map(f => `<option value="${f.id}" ${PF.f===f.id?"selected":""}>${esc(f.codigo)} · ${esc(nomeUni(f))}</option>`).join("")}</select></div>`}
        <div class="field"><label for="pf-m">Mês</label><select class="select" id="pf-m" onchange="PF.m=this.value;PG.start=null;PG.tx=null;telaPainel()"><option value="">Todos os meses</option>${opMes.map(m => `<option value="${m}" ${PF.m===m?"selected":""}>${mesLongo(m)}</option>`).join("")}</select></div>
      </div></div>
    ${isFranq() ? "" : `<div class="painel-sec primeiro"><span class="ps-ic">${icon("trending-up")}</span><div><h2>LTV</h2><p>Receita das vendas dos franqueados: faturamento, comissão e royalties das parcelas. Os cards e o gráfico abaixo são desta parte.</p></div></div>`}
    ${isFranq() ? `<div class="kpis kpis3">
      <div class="kpi"><div class="overline">${PF.m ? "Vendas no mês" : "Vendas"}</div><div class="v num">${vendas.length}</div></div>
      <div class="kpi brand"><div class="overline">Comissão recebida</div><div class="v num">${brl(sum(linhas().filter(l => stOf(l) === "pago" && (!PF.m || l.mes === PF.m)), l => l.rep))}</div></div>
      <div class="kpi brand-claro"><div class="overline">Comissão projetada</div><div class="v num">${brl(sum(per,l=>l.rep))}</div></div>
    </div>` : `<div class="kpis kpis5">
      <div class="kpi"><div class="overline">${PF.m ? "Vendas no mês" : "Vendas"}</div><div class="v num">${vendas.length}</div></div>
      <div class="kpi"><div class="overline kpi-tit">Faturamento bruto ${dica(DICA_BRUTO())}</div><div class="v num">${brl(sum(per,l=>l.bruto))}</div></div>
      <div class="kpi"><div class="overline kpi-tit">Faturamento líquido ${dica(DICA_LIQ())}</div><div class="v num">${brl(sum(per,l=>l.liquido))}</div></div>
      <div class="kpi brand"><div class="overline">Comissão</div><div class="v num">${brl(sum(per,l=>l.rep))}</div></div>
      <div class="kpi"><div class="overline">Royalties</div><div class="v num">${brl(sum(per,l=>l.roy))}</div>${mst ? `<div class="d">${brl(sum(per,l=>l.royF))} franqueadora · ${brl(mst)} master</div>` : ""}</div>
    </div>`}
    ${isFranq() ? `<div class="painel-meio">` : ""}<div class="card"><div class="card-head" style="margin-bottom:12px"><div><h2>${isFranq() ? "Comissão por mês" : "LTV por mês"}</h2></div></div>${isFranq() ? "" : `<div class="seg" role="group" aria-label="Valor mostrado no gráfico" style="margin-bottom:16px">${seg}</div>`}${grafico}</div>
    ${isFranq() ? pizzaProdutos(vendas, per, real) + `</div>` : ""}
    ${isFranq() ? "" : blocoTaxa}
    ${isFranq() ? "" : `<div class="card" style="margin-top:28px"><div class="card-head"><div><h2>Receita ${real ? "realizada" : "total"} por unidade</h2><div class="muted" style="font-size:13px">${subRT}</div></div></div>
      <div class="kpis rt-kpis">
        <div class="kpi brand"><div class="overline kpi-tit">Faturamento total ${dica(DICA_FAT_TOT)}</div><div class="v num">${brl(totFat)}</div><div class="d">${brl(totTaxa)} de taxa de franquia + ${brl(r2(totFat - totTaxa))} de faturamento bruto</div></div>
        <div class="kpi brand-claro"><div class="overline kpi-tit">Receita total ${dica(DICA_REC_TOT)}</div><div class="v num">${brl(totRec)}</div><div class="d">${brl(totTaxa)} de taxa de franquia + ${brl(r2(totRec - totTaxa))} de royalties</div></div>
      </div>
      <div class="tbl-wrap"><table class="tbl-cards rt-tbl"><thead>
        <tr class="rt-grupos"><th class="th-grupo"></th><th class="th-grupo g-tx"><span class="rt-g">Taxa de franquia</span></th><th class="th-grupo g-ltv" colspan="6"><span class="rt-g">LTV</span></th><th class="th-grupo g-tot" colspan="2"><span class="rt-g">Total</span></th></tr>
        <tr><th>Unidade</th><th class="r g-tx">Valor</th><th class="r">Vendas</th><th class="r"><span class="th-tip">Fat. bruto ${thBruto}</span></th><th class="r"><span class="th-tip">Fat. líquido ${thLiq}</span></th><th class="r">Comissão</th><th class="r">Royalties</th><th class="r"><span title="Royalties MF (master franqueado)">Roy. MF</span></th><th class="r g-tot"><span class="th-tip">Fat. total ${dica(DICA_FAT_TOT)}</span></th><th class="r g-tot"><span class="th-tip">Receita total ${dica(DICA_REC_TOT)}</span></th></tr></thead><tbody>
      ${porFranq.sort((a,b) => b.recTot - a.recTot || b.rep - a.rep).map(l => `<tr>
        <td><span class="rt-uni">${avatarUni(l.f, "avatar-s rt-av")}<span class="rt-uni-t"><b title="${esc(nomeUni(l.f))}">${esc(nomeUni(l.f))}</b><small>Unidade ${esc(l.f.codigo)}${l.f.sigla ? " · " + esc(l.f.sigla) : ""}</small></span></span></td>
        <td class="r num g-tx" data-label="Taxa de franquia">${rtV(l.taxa)}</td>
        <td class="r num">${l.nv || '<span class="rt-zero">—</span>'}</td><td class="r num">${l.bruto == null ? '<span class="rt-zero">—</span>' : rtV(l.bruto)}</td><td class="r num">${rtV(l.liq)}</td>
        <td class="r num rt-com">${rtV(l.rep)}</td><td class="r num">${rtV(l.roy)}</td><td class="r num">${rtV(l.mst)}</td>
        <td class="r num g-tot rt-fat">${rtV(l.fatTot)}</td><td class="r num g-tot rt-rec">${rtV(l.recTot)}</td></tr>`).join("") || `<tr><td colspan="10" class="empty">Nenhuma unidade cadastrada.</td></tr>`}
      </tbody><tfoot><tr><td>Total <span class="rt-n">${porFranq.length} unidade${porFranq.length === 1 ? "" : "s"}</span></td><td class="r num g-tx" data-label="Taxa de franquia">${brl(totTaxa)}</td><td class="r num">${sum(porFranq,l=>l.nv)}</td><td class="r num">${vBruto(sum(porFranq,l=>l.bruto))}</td><td class="r num">${brl(sum(porFranq,l=>l.liq))}</td><td class="r num">${brl(sum(porFranq,l=>l.rep))}</td><td class="r num">${brl(sum(porFranq,l=>l.roy))}</td><td class="r num">${rtV(sum(porFranq,l=>l.mst))}</td><td class="r num g-tot rt-fat">${brl(totFat)}</td><td class="r num g-tot rt-rec">${brl(totRec)}</td></tr></tfoot></table></div></div>`}`);
  bindChart("geral"); bindTaxa("taxa"); bindPizza();
}
// Painel do franqueado: vendas por produto em pizza (rosca) grande, com o % de cada produto dentro da fatia.
// "Ver detalhes" abre todos os produtos (inclusive os sem venda) com %, vendas e comissão.
// Segue os filtros do painel: o % conta as vendas do período; a comissão segue Projetada/Realizada.
let PIZZA = [], PIZZA_TODOS = [], PIZZA_SUB = "", PIZZA_BASE = {vendas: [], per: []};
function pizzaProdutos(vendas, per, real) {
  const total = vendas.length;
  PIZZA_BASE = {vendas, per};
  const todos = DB.produtos.map(p => ({p, n: vendas.filter(v => v.produtoId === p.id).length, rep: sum(per.filter(l => l.venda.produtoId === p.id), l => l.rep)}));
  // % inteiros que somam 100 (maiores restos)
  const ex = todos.map(x => total ? x.n / total * 100 : 0), pc = ex.map(Math.floor); let falta = total ? 100 - pc.reduce((a, x) => a + x, 0) : 0;
  ex.map((e, k) => [e - pc[k], k]).sort((a, b) => b[0] - a[0]).forEach(([, k]) => { if (falta > 0 && todos[k].n) { pc[k]++; falta--; } });
  todos.forEach((x, k) => x.pc = pc[k]);
  const itens = todos.filter(x => x.n > 0).sort((a, b) => b.n - a.n || b.rep - a.rep);
  PIZZA = itens; PIZZA_TODOS = [...todos].sort((a, b) => b.n - a.n || b.rep - a.rep || a.p.nome.localeCompare(b.p.nome));
  PIZZA_SUB = `${total} venda${total === 1 ? "" : "s"}${PF.m ? " em " + mesNome(PF.m) : ""} · comissão ${real ? "realizada" : "projetada"}`;
  const tit = `<div class="card-head" style="margin-bottom:8px"><div><h2>Vendas por produto</h2><div class="muted" style="font-size:13px">${PIZZA_SUB}</div></div><button class="btn btn-ghost btn-s" onclick="dlgPizzaDetalhes()">${icon("eye")}Ver detalhes</button></div>`;
  if (!itens.length) return `<div class="card pizza-card">${tit}<div class="empty">Ainda não há vendas${PF.m ? " neste mês" : ""}.</div></div>`;
  // rosca: fatias pelo nº de vendas, com 2px de folga (cor do fundo) entre elas; o % fica no meio do anel
  const R = 96, r = 50, C = 100, rm = (R + r) / 2; let ang = -Math.PI / 2;
  const pt = (a, rr) => `${(C + rr * Math.cos(a)).toFixed(2)},${(C + rr * Math.sin(a)).toFixed(2)}`;
  const fatias = itens.map((x, k) => {
    const a0 = ang, a1 = ang + x.n / total * Math.PI * 2; ang = a1;
    const am = (a0 + a1) / 2, rot = x.pc >= 6 ? `<text class="pizza-pct" x="${(C + rm * Math.cos(itens.length === 1 ? -Math.PI / 2 : am)).toFixed(2)}" y="${(C + rm * Math.sin(itens.length === 1 ? -Math.PI / 2 : am)).toFixed(2)}" text-anchor="middle" dominant-baseline="central">${x.pc}%</text>` : "";
    if (itens.length === 1) return `<g class="fatia" data-k="${k}"><circle cx="${C}" cy="${C}" r="${rm}" fill="none" stroke="${x.p.cor}" stroke-width="${R - r}"/>${rot}</g>`;
    const grande = a1 - a0 > Math.PI ? 1 : 0;
    return `<g class="fatia" data-k="${k}"><path d="M${pt(a0, R)} A${R},${R} 0 ${grande} 1 ${pt(a1, R)} L${pt(a1, r)} A${r},${r} 0 ${grande} 0 ${pt(a0, r)} Z" fill="${x.p.cor}" stroke="var(--card)" stroke-width="1.5"/>${rot}</g>`;
  }).join("");
  return `<div class="card pizza-card">${tit}
    <div class="pizza">
      <div class="pizza-g"><svg viewBox="0 0 200 200" role="img" aria-label="Vendas por produto">${fatias}</svg><div class="pizza-c"><b class="num">${total}</b><span>venda${total === 1 ? "" : "s"}</span></div><div class="tt" id="tt-pizza"></div></div>
      <div class="pizza-leg">${itens.map((x, k) => `<span data-k="${k}"><span class="dot" style="background:${x.p.cor}"></span>${esc(x.p.nome)}</span>`).join("")}</div>
    </div></div>`;
}
function bindPizza() {
  const box = $(".pizza"), tt = $("#tt-pizza"); if (!box || !tt) return;
  const mostra = k => { const x = PIZZA[k]; if (!x) return;
    box.querySelectorAll("[data-k]").forEach(el => el.classList.toggle("apaga", el.dataset.k !== String(k)));
    tt.innerHTML = `<div class="h"><span class="l" style="display:flex;align-items:center;gap:8px"><span class="dot" style="background:${x.p.cor}"></span>${esc(x.p.nome)}</span></div><div class="rw"><span class="muted">Vendas</span><b class="num">${x.pc}% <span class="muted" style="font-weight:500">(${x.n})</span></b></div><div class="rw"><span class="muted">Comissão</span><b class="num">${brl(x.rep)}</b></div>`;
    tt.classList.add("show"); };
  const some = () => { tt.classList.remove("show"); box.querySelectorAll(".apaga").forEach(el => el.classList.remove("apaga")); };
  box.querySelectorAll("[data-k]").forEach(el => { el.addEventListener("mouseenter", () => mostra(+el.dataset.k)); el.addEventListener("click", () => { some(); dlgVendasProduto(PIZZA[+el.dataset.k]?.p.id); }); el.addEventListener("mouseleave", some); });
}
// Clique numa fatia (ou na legenda, ou numa linha de "Ver detalhes"): as vendas fechadas daquele produto no período do painel,
// com cliente, data da venda e a comissão da unidade em cada uma (projetada ou realizada, como no painel)
function dlgVendasProduto(pid) {
  const p = prodById(pid); if (!p) return;
  const vs = PIZZA_BASE.vendas.filter(v => v.produtoId === pid).sort((a, b) => b.data.localeCompare(a.data));
  const com = v => sum(PIZZA_BASE.per.filter(l => l.venda.id === v.id), l => l.rep);
  openDialog(`${dlgHead(`<span class="prod" style="gap:10px"><span class="dot" style="background:${p.cor};width:12px;height:12px"></span>${esc(p.nome)}</span>`, PIZZA_SUB.replace(/^\d+ vendas?/, `${vs.length} venda${vs.length === 1 ? "" : "s"}`))}
    ${vs.length ? `<div class="tbl-wrap" style="margin:0;padding:0"><table class="tbl-cards compact"><thead><tr><th>Cliente</th><th>Data da venda</th><th class="r">Comissão</th></tr></thead><tbody>
    ${vs.map(v => `<tr><td><b style="color:var(--text-strong);font-weight:600">${esc(v.cliente || "—")}</b>${v.fornecedor ? `<div class="muted" style="font-size:12px">${esc(v.fornecedor)}</div>` : ""}</td><td class="num">${dataBR(v.data)}</td><td class="r num"><b style="color:var(--text-strong)">${brl(com(v))}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="2">Total</td><td class="r num">${brl(sum(vs, com))}</td></tr></tfoot></table></div>` : `<div class="empty">Nenhuma venda deste produto no período.</div>`}
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, true);
}
// "Ver detalhes": todos os produtos, inclusive os que ainda não venderam
function dlgPizzaDetalhes() {
  const ls = PIZZA_TODOS, tot = {n: sum(ls, x => x.n), rep: sum(ls, x => x.rep)};
  openDialog(`${dlgHead("Vendas por produto", PIZZA_SUB)}
    <div class="tbl-wrap" style="margin:0;padding:0"><table class="tbl-cards compact"><thead><tr><th>Produto</th><th class="r">Vendas</th><th class="r">% das vendas</th><th class="r">Comissão</th></tr></thead><tbody>
    ${ls.map(x => `<tr class="${x.n ? "pizza-click" : "pizza-zero"}"${x.n ? ` onclick="dlgVendasProduto('${x.p.id}')" title="Ver as vendas de ${esc(x.p.nome)}"` : ""}><td><span class="prod"><span class="dot" style="background:${x.p.cor}"></span>${esc(x.p.nome)}</span></td><td class="r num">${x.n}</td><td class="r num"><b>${x.pc}%</b></td><td class="r num"><b>${brl(x.rep)}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td>Total</td><td class="r num">${tot.n}</td><td class="r num">${tot.n ? "100%" : "0%"}</td><td class="r num">${brl(tot.rep)}</td></tr></tfoot></table></div>
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, true);
}

/* ---- Ranking ---- */
let RK = {m:""};
// Comissões recebidas = comissão das parcelas marcadas como pagas; projetadas = de todas as parcelas; vendas = vendas cadastradas.
// O filtro de mês usa o mês da parcela (comissões) e o mês da venda (vendas).
// Payback da unidade: investimento total = taxa de franquia + investimentos iniciais. As vendas são somadas na ordem da data
// da venda (comissão da unidade em cada uma: todas as parcelas que contam no "projetado", só as pagas no "realizado"); a venda
// que faz a soma passar do investimento é o corte, e o payback é o tempo, em meses, do início da operação até a data dela.
// Meses de calendário completos do início até o corte e os dias que sobram (corte antes do início = 0)
function mesesEDias(ini, fim) {
  const d0 = new Date(ini + "T00:00:00Z"), d1 = new Date(fim + "T00:00:00Z");
  if (d1 <= d0) return {meses: 0, dias: 0, totalDias: 0};
  let meses = (d1.getUTCFullYear() - d0.getUTCFullYear()) * 12 + d1.getUTCMonth() - d0.getUTCMonth();
  const passo = n => { const x = new Date(d0); x.setUTCDate(1); x.setUTCMonth(x.getUTCMonth() + n); x.setUTCDate(Math.min(d0.getUTCDate(), new Date(Date.UTC(x.getUTCFullYear(), x.getUTCMonth() + 1, 0)).getUTCDate())); return x; };
  if (passo(meses) > d1) meses--;
  let dias = Math.round((d1 - passo(meses)) / 864e5);
  if (dias >= 30) { meses++; dias = 0; } // 30 dias ou mais de sobra (mês de 31 dias) contam como mais um mês: os dias vão só até 29
  return {meses, dias, totalDias: Math.round((d1 - d0) / 864e5)};
}
function paybackDe(f, tipo) {
  const inv = r2((f.taxaFranquia || 0) + (f.investimentoInicial || 0));
  if (!inv || !f.dataInicio) return {f, inv, sem: true};
  const vs = DB.vendas.filter(v => v.franquiaId === f.id).sort((a, b) => a.data.localeCompare(b.data));
  let acc = 0;
  for (const v of vs) {
    const t = totaisVenda(v); acc = r2(acc + (tipo === "real" ? t.pago : t.rep));
    if (acc >= inv) {
      const t = mesesEDias(f.dataInicio, v.data);
      return {f, inv, acc, corte: v.data, venda: v, ...t};
    }
  }
  return {f, inv, acc, pct: acc / inv};
}
// Menos de 1 mês: só os dias; senão, meses e (se houver) dias. Ex.: 2 meses e 5 dias
const fmtMeses = r => { const d = `${r.dias} ${r.dias === 1 ? "dia" : "dias"}`, m = `${r.meses} ${r.meses === 1 ? "mês" : "meses"}`;
  return !r.meses ? d : r.dias ? `${m} e ${d}` : m; };
function quadroPayback(tipo, titulo, sub, ic) {
  const todos = DB.franquias.map(f => paybackDe(f, tipo));
  const ok = todos.filter(r => r.corte).sort((a, b) => a.totalDias - b.totalDias || a.corte.localeCompare(b.corte));
  const falta = todos.filter(r => !r.sem && !r.corte).sort((a, b) => b.pct - a.pct), sem = todos.filter(r => r.sem);
  const [lider, ...resto] = ok;
  const det = r => `corte na venda de ${dataBR(r.corte)} · investimento ${brl(r.inv)}`;
  return `<section class="card rk-card"><div class="card-head"><div><h2>${titulo}</h2><div class="muted" style="font-size:13px">${sub}</div></div><span class="rk-ic">${ic}</span></div>
    ${lider ? `<div class="rk-lider">
        <div class="rk-coroa">${icon("trophy")}1º lugar</div>
        ${avatarUni(lider.f, "rk-foto")}
        <div class="rk-l-nome"><b>${esc(uniLabel(lider.f))}</b><span>${esc(nomeUni(lider.f))}</span></div>
        <div class="rk-l-vl num">${fmtMeses(lider)}</div>
        <div class="muted rk-pb-det">${det(lider)}</div>
      </div>
      ${resto.length ? `<ol class="rank" start="2">${resto.map((r, i) => `<li><span class="pos">${i + 2}</span><span class="nm nm-foto">${avatarUni(r.f, "avatar-r")}<span>${esc(uniLabel(r.f))}<span>${esc(nomeUni(r.f))} · ${det(r)}</span></span></span><span class="vl num">${fmtMeses(r)}</span></li>`).join("")}</ol>` : ""}`
    : `<div class="empty">Nenhuma unidade atingiu o payback ainda.</div>`}
    ${falta.length ? `<div class="rk-pb-sec">Ainda não atingiram</div><ol class="rank rk-pb-falta">${falta.map(r => `<li><span class="pos">—</span><span class="nm nm-foto">${avatarUni(r.f, "avatar-r")}<span>${esc(uniLabel(r.f))}<span>${esc(nomeUni(r.f))} · ${brl(r.acc)} de ${brl(r.inv)}</span></span></span><span class="vl num">${Math.floor(r.pct * 100)}%</span><span class="bar"><i style="width:${Math.min(100, r.pct * 100)}%"></i></span></li>`).join("")}</ol>` : ""}
    ${sem.length ? `<div class="muted rk-pb-sem">Sem investimento total ou data de fechamento do contrato (Franquias → Editar): ${sem.map(r => esc(r.f.codigo)).join(", ")}.</div>` : ""}
  </section>`;
}
function telaRanking() {
  const todas = linhas(), per = RK.m ? todas.filter(l => l.mes === RK.m) : todas;
  const vendas = DB.vendas.filter(v => !RK.m || ymOf(v.data) === RK.m);
  const noPer = RK.m ? " em " + mesLongo(RK.m) : ", todos os meses";
  const dados = DB.franquias.map(f => { const m = per.filter(l => l.venda.franquiaId === f.id); return {f, rec:sum(m.filter(l => l.pago), l => l.rep), proj:sum(m, l => l.rep), nv:vendas.filter(v => v.franquiaId === f.id).length}; });
  const rank = (campo, titulo, sub, fmt, ic) => {
    const lista = dados.filter(r => r[campo] > 0).sort((a,b) => b[campo] - a[campo]);
    const [lider, ...resto] = lista;
    return `<section class="card rk-card"><div class="card-head"><div><h2>${titulo}</h2><div class="muted" style="font-size:13px">${sub}${noPer}</div></div><span class="rk-ic">${ic}</span></div>
      ${!lista.length ? `<div class="empty">Sem valores${RK.m ? " em " + mesNome(RK.m) : ""}.</div>` : `
      <div class="rk-lider">
        <div class="rk-coroa">${icon("trophy")}1º lugar</div>
        ${avatarUni(lider.f, "rk-foto")}
        <div class="rk-l-nome"><b>${esc(uniLabel(lider.f))}</b><span>${esc(nomeUni(lider.f))}</span></div>
        <div class="rk-l-vl num">${fmt(lider[campo])}</div>
      </div>
      ${resto.length ? `<ol class="rank" start="2">${resto.map((r,i) => `<li><span class="pos">${i+2}</span><span class="nm nm-foto">${avatarUni(r.f, "avatar-r")}<span>${esc(uniLabel(r.f))}<span>${esc(nomeUni(r.f))}</span></span></span><span class="vl num">${fmt(r[campo])}</span></li>`).join("")}</ol>` : ""}`}</section>`;
  };
  const opMes = [...new Set(todas.map(l => l.mes).concat(DB.vendas.map(v => ymOf(v.data))))].sort();
  shell("ranking", `
    <div class="page-head"><div><div class="overline">Desempenho das unidades</div><h1>Ranking</h1></div>
      <div class="page-filters"><div class="field"><label for="rk-m">Mês</label><select class="select" id="rk-m" onchange="RK.m=this.value;telaRanking()"><option value="">Todos os meses</option>${opMes.map(m => `<option value="${m}" ${RK.m===m?"selected":""}>${mesLongo(m)}</option>`).join("")}</select></div></div></div>
    <div class="rk-lista">
      ${rank("rec", "Comissões recebidas", "Parcelas marcadas como pagas", brl, icon("circle-check"))}
      ${rank("proj", "Comissões projetadas", "Todas as parcelas criadas", brl, icon("trending-up"))}
      ${rank("nv", "Vendas realizadas", "Vendas cadastradas", n => n + (n === 1 ? " venda" : " vendas"), icon("receipt-text"))}
    </div>
    <div class="rk-pb-head"><h2>Payback</h2><p class="muted">Em quantos meses, contados do início da operação, a comissão da unidade pagou o investimento total (taxa de franquia + investimentos iniciais). As vendas são somadas pela data da venda, e a venda que passa do investimento é a data de corte. Quanto menor, melhor. Não muda com o filtro de mês.</p></div>
    <div class="rk-lista rk-pb">
      ${quadroPayback("proj", "Payback projetado", "Comissão de todas as parcelas da venda", icon("trending-up"))}
      ${quadroPayback("real", "Payback realizado", "Só a comissão das parcelas pagas", icon("circle-check"))}
    </div>`);
}

/* ---- Vendas ---- */
let FV = {f:"", p:"", mv:"", mp:"", b:"", aba:"vendas", nn:"", pg:"", nv:""};
const normal = s => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function totaisVenda(v) {
  const mp = masterPctDe(DB, v.franquiaId);
  const ls = v.parcelas.filter(conta).map(pc => ({...pc, ...divide(pc.liquido, v.pct, mp)}));
  return {bruto:sum(ls,l=>l.bruto), liq:sum(ls,l=>l.liquido), rep:sum(ls,l=>l.rep), roy:sum(ls,l=>l.roy), pago:sum(ls.filter(l => stOf(l) === "pago"), l=>l.rep), nPagas: ls.filter(l => stOf(l) === "pago").length, n: ls.length};
}
const LINK_SOLICITAR_ANALISE = "https://crm.hub-bnk.com/marketplace/app/579/";
// Botões da linha das abas de Vendas (à direita): franqueado registra venda pelo próprio link; todos podem solicitar e estruturar análise.
// "Nova venda" (administrador e operador) continua no topo da página.
const novaVendaBtn = () => isFranq() ? "" : `<button class="btn btn-primary" onclick="dlgVenda()">${icon("plus")}Nova venda</button>`;
function botoesVendas() {
  const f = isFranq() ? DB.franquias[0] : null;
  const registrar = f ? (f.linkToken && f.ativa
    ? `<a class="btn btn-ghost" href="${esc(urlLink(f.linkToken))}" target="_blank" rel="noopener">${icon("plus")}Registrar venda</a>`
    : `<button class="btn btn-ghost" disabled title="${f.ativa ? "Link de vendas indisponível" : "Unidade inativa"}">${icon("plus")}Registrar venda</button>`) : "";
  return `<div class="head-acoes">${registrar}
    <a class="btn btn-ghost" href="${LINK_SOLICITAR_ANALISE}" target="_blank" rel="noopener">${icon("external-link")}Solicitar análise</a>
    <button class="btn btn-ghost" onclick="dlgAnalise()">${icon("file-text")}Estruturar análise</button></div>`;
}
function telaVendas(abrirNova) {
  const aba = FV.aba, parc = aba === "parcelas";
  if (aba === "analises") return telaAnalises();
  const meses = parc ? [...new Set(DB.vendas.flatMap(v => v.parcelas.map(p => p.mes)))].sort() : [...new Set(DB.vendas.map(v => ymOf(v.data)))].sort().reverse();
  const mSel = parc ? FV.mp : FV.mv;
  shell("vendas", `
    <div class="page-head"><div><div class="overline">Cadastro</div><h1>Vendas</h1></div>${novaVendaBtn()}</div>
    ${isFranq() ? "" : analiseProdutos()}
    ${abasVendas(aba)}
    <div class="card" style="margin-top:0">
      <div class="filters">
        <div class="busca-wrap">${icon("search")}<input class="input" id="v-busca" type="search" placeholder="Cliente ou contrato/apólice" value="${esc(FV.b)}" aria-label="Buscar pelo nome do cliente ou pelo contrato/apólice" autocomplete="off"></div>
        ${isFranq() ? "" : `<select class="select" onchange="FV.f=this.value;telaVendas()" aria-label="Unidade"><option value="">Todas as unidades</option>${DB.franquias.map(f => `<option value="${f.id}" ${FV.f===f.id?"selected":""}>${esc(f.codigo)} · ${esc(nomeUni(f))}</option>`).join("")}</select>`}
        <select class="select" onchange="FV.p=this.value;telaVendas()" aria-label="Categoria"><option value="">Todas as categorias</option>${DB.produtos.map(p => `<option value="${p.id}" ${FV.p===p.id?"selected":""}>${esc(p.nome)}</option>`).join("")}</select>
        ${!parc && !isFranq() ? `<select class="select" onchange="FV.nv=this.value;listaVendas()" aria-label="Novas vendas"><option value="">Todas as vendas</option><option value="nova" ${FV.nv==="nova"?"selected":""}>Novas vendas${DB.vendas.some(v => v.nova) ? " (" + DB.vendas.filter(v => v.nova).length + ")" : ""}</option></select>` : ""}
        <select class="select" onchange="FV.${parc ? "mp" : "mv"}=this.value;telaVendas()" aria-label="${parc ? "Mês da parcela" : "Mês da venda"}"><option value="">${parc ? "Parcelas de todos os meses" : "Vendas de todos os meses"}</option>${meses.map(m => `<option value="${m}" ${mSel===m?"selected":""}${parc && m === addM(MES_ATUAL, -1) ? ' class="op-destaque" style="font-weight:700"' : ""}>${mesLongo(m)}</option>`).join("")}</select>
        ${parc ? `
        <select class="select" onchange="FV.pg=this.value;listaVendas()" aria-label="Status do pagamento"><option value="">Pagamento: todos</option>${Object.entries(ST_NOME).map(([k,n]) => `<option value="${k}" ${FV.pg===k?"selected":""}>${n}</option>`).join("")}</select>` : ""}
      </div>
      <div id="v-lista"></div>
    </div>`);
  listaVendas();
  const busca = $("#v-busca");
  busca.addEventListener("input", () => { FV.b = busca.value; listaVendas(); });
  if (abrirNova) dlgVenda();
}
const abasVendas = aba => `<div class="vendas-barra"><div class="tabs"><button class="tab ${aba==="vendas"?"on":""}" onclick="FV.aba='vendas';telaVendas()">Vendas realizadas</button><button class="tab ${aba==="parcelas"?"on":""}" onclick="FV.aba='parcelas';telaVendas()">Parcelas a receber</button><button class="tab ${aba==="analises"?"on":""}" onclick="FV.aba='analises';telaVendas()">Análises${(DB.analises || []).length ? ` (${DB.analises.length})` : ""}</button></div>${botoesVendas()}</div>`;

/* ---- Documento de análise (Estruturar análise) ---- */
// Comissão provisionada da venda no mês: soma da comissão das parcelas do mês que contam (não pagas ficam de fora)
function provisionado(v, m) {
  const ps = (v?.parcelas || []).filter(pc => pc.mes === m && conta(pc)), mp = masterPctDe(DB, v.franquiaId);
  return ps.length ? {n: ps.length, rep: r2(ps.reduce((s, pc) => s + divide(pc.liquido, v.pct, mp).rep, 0))} : null;
}
// Opção da lista de vendas (Estruturar análise): número da apólice em negrito; a busca acha pelo cliente ou pelo número
const opcaoVenda = v => ({valor: v.id, rotulo: rotuloVenda(v), busca: (v.numeroApolice || "").replace(/[^\p{L}\d]/gu, ""),
  html: [esc(v.cliente || "Cliente sem nome"), esc(prodById(v.produtoId)?.nome || ""), dataBR(v.data)].filter(Boolean).join(" · ") + (v.numeroApolice ? ` · Apólice <b class="cb-num">${esc(v.numeroApolice)}</b>` : "")});
const rotuloVenda = v => [v.cliente || "Cliente sem nome", prodById(v.produtoId)?.nome, dataBR(v.data), v.numeroApolice ? "Apólice " + v.numeroApolice : ""].filter(Boolean).join(" · ");
function telaAnalises() {
  const fs = isFranq() ? [] : DB.franquias;
  const lista = (DB.analises || []).filter(a => !FV.f || a.franquiaId === FV.f).sort((a, b) => b.mes.localeCompare(a.mes) || b.criadoEm.localeCompare(a.criadoEm));
  const podeEditar = true; // também no "Ver como franqueado": grava com o login do administrador, na unidade que ele está vendo
  shell("vendas", `
    <div class="page-head"><div><div class="overline">Cadastro</div><h1>Vendas</h1></div>${novaVendaBtn()}</div>
    ${isFranq() ? "" : analiseProdutos()}
    ${abasVendas("analises")}
    <div class="card" style="margin-top:0">
      ${fs.length ? `<div class="filters"><select class="select" onchange="FV.f=this.value;telaVendas()" aria-label="Unidade"><option value="">Todas as unidades</option>${fs.map(f => `<option value="${f.id}" ${FV.f===f.id?"selected":""}>${esc(f.codigo)} · ${esc(nomeUni(f))}</option>`).join("")}</select></div>` : ""}
      ${lista.length ? `<div class="tbl-wrap"><table class="tbl-cards compact" style="min-width:640px"><thead><tr><th>Unidade</th><th>Mês de análise</th><th>Vendas questionadas</th><th>Registrada</th><th></th></tr></thead><tbody>
        ${lista.map(a => { const f = franqById(a.franquiaId), vs = a.itens.map(i => DB.vendas.find(v => v.id === i.vendaId)); return `<tr>
          ${celUnidade(f, true)}
          <td style="white-space:nowrap">${mesLongo(a.mes)}</td>
          <td><b style="color:var(--text-strong)">${a.itens.length} venda${a.itens.length === 1 ? "" : "s"}</b><div class="muted an-clientes">${esc(vs.map(v => v ? v.cliente : "Venda removida").join(", "))}</div></td>
          <td style="white-space:nowrap">${dataBR(a.criadoEm.slice(0, 10))}<div class="muted" style="font-size:12px">${a.atualizadoEm ? `Editada em ${dataBR(a.atualizadoEm.slice(0, 10))}` : esc(a.criadoPor || "")}</div></td>
          <td class="r" style="white-space:nowrap"><button class="btn btn-ghost btn-s" onclick="baixarPdfAnalise('${a.id}', this)">${icon("file-down")}Baixar PDF</button>
            ${podeEditar ? `<button class="icon-btn" data-menu="an-${a.id}" title="Mais opções" aria-label="Mais opções" onclick="menuAnalise(this,'${a.id}')">${icon("ellipsis-vertical")}</button>` : ""}</td></tr>`; }).join("")}
      </tbody></table></div>` : `<div class="empty">Nenhum documento de análise salvo. Use Estruturar análise para montar o primeiro.</div>`}
    </div>`);
}
function menuAnalise(btn, id) {
  openMenu(btn, `<button onclick="closeMenu();dlgAnalise('${id}')">${icon("pencil")}Editar</button>
    <button class="danger" onclick="closeMenu();excluirAnalise('${id}')">${icon("trash-2")}Excluir</button>`);
}
function excluirAnalise(id) {
  confirmar("Excluir o documento de análise?", "Ele sai da lista e não poderá mais ser baixado.", "Excluir", b => acao(async () => { await api("DELETE", `/analises/${id}`); closeDialog(); }, "Documento de análise excluído", b));
}
// Estado do modal: os campos são lidos a cada mudança, assim o redesenho não perde o que foi digitado
let AN = null;
function dlgAnalise(id) {
  const a = id ? (DB.analises || []).find(x => x.id === id) : null;
  const fid = a ? a.franquiaId : isFranq() ? DB.franquias[0]?.id : (FV.f || "");
  AN = {id: a?.id || null, franquiaId: fid || "", mes: a?.mes || "",
    itens: a ? a.itens.filter(i => DB.vendas.some(v => v.id === i.vendaId)).map(i => ({...i})) : [{vendaId: "", comentario: ""}]};
  if (!AN.itens.length) AN.itens.push({vendaId: "", comentario: ""});
  desenhaAnalise();
}
function desenhaAnalise() {
  const f = franqById(AN.franquiaId), vendas = DB.vendas.filter(v => v.franquiaId === AN.franquiaId).sort((x, y) => y.data.localeCompare(x.data));
  const meses = []; for (let m = addM(MES_ATUAL, 1); m >= addM(MES_ATUAL, -24); m = addM(m, -1)) meses.push(m);
  if (AN.mes && !meses.includes(AN.mes)) meses.push(AN.mes);
  const usados = AN.itens.map(i => i.vendaId).filter(Boolean);
  const item = (it, k) => {
    const v = vendas.find(x => x.id === it.vendaId), pv = v && provisionado(v, AN.mes);
    return `<div class="an-item">
      <div class="an-item-h"><b>Venda ${k + 1}</b>${AN.itens.length > 1 ? `<button type="button" class="icon-btn" onclick="tiraVendaAnalise(${k})" title="Tirar esta venda" aria-label="Tirar a venda ${k + 1}">${icon("trash-2")}</button>` : ""}</div>
      ${busca(`an-v${k}`, "Venda que você quer questionar", vendas.filter(x => x.id === it.vendaId || !usados.includes(x.id)).map(opcaoVenda), it.vendaId, "Digite o nome do cliente ou o número da apólice")}
      ${v ? (pv ? `<div class="an-prov"><div><span>Comissão provisionada</span><b class="num">${brl(pv.rep)}</b></div><small>${pv.n} parcela${pv.n === 1 ? "" : "s"} de ${mesLongo(AN.mes)}</small></div>`
        : `<div class="an-prov an-sem">Sem valor provisionado${AN.mes ? ` em ${mesLongo(AN.mes)}` : ""}</div>`) : ""}
      <div class="field" style="margin-bottom:0"><label for="an-c${k}">Comentário</label><textarea class="input textarea" id="an-c${k}" rows="3" maxlength="2000" placeholder="Conte o que você quer que seja analisado nesta venda" oninput="AN.itens[${k}].comentario=this.value">${esc(it.comentario)}</textarea></div>
    </div>`;
  };
  const html = `${dlgHead(AN.id ? "Editar análise" : "Estruturar análise", f ? `${esc(uniLabel(f))} · ${esc(nomeUni(f))}` : "Monte o documento com as vendas que você quer questionar")}
    <form id="f-an">
      ${isFranq() || AN.id ? "" : `<div class="field"><label for="an-f">Unidade</label><select class="select" id="an-f" onchange="AN.franquiaId=this.value;AN.itens=[{vendaId:'',comentario:''}];desenhaAnalise()"><option value="">Selecione a unidade</option>${DB.franquias.map(x => `<option value="${x.id}" ${x.id === AN.franquiaId ? "selected" : ""}>${esc(x.codigo)} · ${esc(nomeUni(x))}</option>`).join("")}</select></div>`}
      ${AN.franquiaId ? `<div class="field"><label for="an-m">Selecione o mês de análise</label><select class="select" id="an-m" onchange="AN.mes=this.value;desenhaAnalise()"><option value="">Selecione o mês</option>${meses.map(m => `<option value="${m}" ${m === AN.mes ? "selected" : ""}>${mesLongo(m)}</option>`).join("")}</select></div>` : ""}
      ${AN.franquiaId && AN.mes ? (vendas.length ? `<div class="an-sec">Vendas para análise</div>${AN.itens.map(item).join("")}
        ${AN.itens.length < Math.min(50, vendas.length) ? `<button type="button" class="btn btn-ghost btn-s" onclick="maisVendaAnalise()">${icon("plus")}Adicionar outra venda</button>` : ""}`
        : `<div class="empty">Esta unidade ainda não tem vendas registradas.</div>`) : ""}
      <div class="err" id="an-err" hidden></div>
      <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" id="an-ok" ${AN.franquiaId && AN.mes && vendas.length ? "" : "disabled"}>${icon("file-check")}Salvar documento de análise</button></div>
    </form>`;
  const rolagem = $("#layer .dialog")?.scrollTop || 0;
  noModal(html);
  const d = $("#layer .dialog"); if (d) d.scrollTop = rolagem;
  AN.itens.forEach((it, k) => { ligaBusca(`an-v${k}`, "Nenhuma venda encontrada. Digite o nome do cliente ou o número da apólice e escolha da lista."); $(`#an-v${k}`)?.addEventListener("change", e => { AN.itens[k].vendaId = e.target.value; desenhaAnalise(); }); });
  $("#f-an").onsubmit = salvaAnalise;
}
function maisVendaAnalise() { AN.itens.push({vendaId: "", comentario: ""}); desenhaAnalise(); $(`#an-v${AN.itens.length - 1}-b`)?.focus(); }
function tiraVendaAnalise(k) { AN.itens.splice(k, 1); desenhaAnalise(); }
async function salvaAnalise(e) {
  e.preventDefault();
  const err = $("#an-err"), msg = t => { err.textContent = t; err.hidden = false; };
  if (AN.itens.some(i => !i.vendaId)) return msg("Escolha a venda em cada bloco, ou tire o bloco que sobrou.");
  if (AN.itens.some(i => !i.comentario.trim())) return msg("Escreva o comentário de cada venda.");
  const corpo = {franquiaId: AN.franquiaId, mes: AN.mes, itens: AN.itens.map(i => ({vendaId: i.vendaId, comentario: i.comentario.trim()}))};
  const ok = await acao(() => AN.id ? api("PUT", `/analises/${AN.id}`, corpo) : api("POST", "/analises", corpo), "Documento de análise salvo", $("#an-ok"));
  if (ok) { closeDialog(); FV.aba = "analises"; if (location.hash.startsWith("#/vendas")) telaVendas(); }
}
// PDF do documento de análise: dados do franqueado, descrição do pedido e um bloco por venda com "Ver apólice" e "Ver regra de pagamento" (quando a venda tem regra)
function htmlPdfAnalise(a) {
  const f = franqById(a.franquiaId), ref = `${MESES_L[+a.mes.slice(5) - 1]} de ${a.mes.slice(0, 4)}`, n = a.itens.length;
  const usuario = (DB.usuarios || []).find(u => u.perfil === "franqueado" && u.franquiaId === f.id);
  const dados = [["Nome do franqueado", f.responsavel || nomeUni(f)], ["Nome da unidade", `${uniLabel(f)}${f.nome ? " · " + f.nome : ""}`], ["E-mail", f.email || usuario?.email || "—"], ["Sigla", f.sigla || "—"]];
  // documento gerado pelo Comparativo SplitC: o texto de cada venda é o motivo da divergência
  const spc = a.origem === "splitc", rotCom = spc ? "Motivo da divergência" : "Comentário do franqueado";
  const bloco = (i, k) => {
    // linha só da planilha (apólice não cadastrada): os dados vêm da planilha do SplitC
    if (i.plan) return `<div class="an-pdf-v pdf-avoid"><div class="an-pdf-vh"><div><span class="pr-over pr-muted">Venda ${k + 1} de ${n}</span><b>${esc(i.plan.cliente || "Cliente sem nome")}</b></div><span class="pg-sem">Apólice não cadastrada no sistema</span></div>
      <div class="an-pdf-info">${[["Fornecedor", i.plan.fornecedor || "—"], ["Produto", i.plan.produto || "—"], ["Contrato/apólice", i.plan.contrato || "—"], ["Bruto no SplitC", i.plan.bruto != null ? brl(i.plan.bruto) : "—"], ["Comissão no SplitC", i.plan.bruto != null ? brl(spcComissao(i.plan.bruto)) : "—"], ["Comissão provisionada", "Sem valor provisionado"]].map(([t, x], j) => `<div><span>${esc(t)}</span><b class="${j > 1 && /\d/.test(x) ? "num" : ""}">${esc(x)}</b></div>`).join("")}</div>
      <div class="an-pdf-com"><span>${rotCom}</span><p>${esc(i.comentario).replace(/\n/g, "<br>")}</p></div></div>`;
    const v = DB.vendas.find(x => x.id === i.vendaId), p = v && prodById(v.produtoId), pv = v && provisionado(v, a.mes);
    if (!v) return `<div class="an-pdf-v pdf-avoid"><div class="an-pdf-vh"><div><span class="pr-over pr-muted">Venda ${k + 1}</span><b>Venda removida do sistema</b></div><span class="pg-sem">Sem apólice</span></div><div class="an-pdf-com"><span>${rotCom}</span><p>${esc(i.comentario).replace(/\n/g, "<br>")}</p></div></div>`;
    // fornecedor com o logo (sem loading="lazy": o PDF é desenhado fora da tela)
    const fo = v.fornecedor ? ((DB.fornecedores || []).find(x => x.nome.toLowerCase() === v.fornecedor.toLowerCase()) || {nome: v.fornecedor}) : null;
    const logo = fo ? (logoSrc(fo) ? `<img class="an-pdf-logo" src="${logoSrc(fo)}" alt="">` : `<span class="an-pdf-logo sem">${esc(iniciais(fo.nome))}</span>`) : "";
    const info = [["Fornecedor", fo ? `<span class="an-pdf-forn">${logo}${esc(fo.nome)}</span>` : "—", true], ["Categoria", p?.nome || "—"], ["Produto", v.produtoParceiro || "—"],
      ["Data da venda", dataBR(v.data)], ["Número da apólice", v.numeroApolice || "—"], ["Comissão provisionada", pv ? brl(pv.rep) : "Sem valor provisionado"]];
    return `<div class="an-pdf-v pdf-avoid">
      <div class="an-pdf-vh"><div><span class="pr-over pr-muted">Venda ${k + 1} de ${n}</span><b>${esc(v.cliente || "Cliente sem nome")}</b></div>
        <div class="an-pdf-btns">${/^https?:\/\//i.test(v.bitrix || "") ? `<a class="pg-btn" href="${esc(v.bitrix)}" target="_blank" rel="noopener">Ver card do Bitrix</a>` : ""}
        ${v.apolice ? `<a class="pg-btn" href="${esc(location.origin + "/v2/comissoes/api/arquivos/" + encodeURIComponent(v.apolice.id))}" target="_blank" rel="noopener">Ver apólice</a>` : `<span class="pg-sem">Venda sem apólice anexada</span>`}
        ${v.regra ? `<a class="pg-btn" href="${esc(location.origin + "/v2/comissoes/api/arquivos/" + encodeURIComponent(v.regra.id))}" target="_blank" rel="noopener">Ver regra de pagamento</a>` : ""}</div></div>
      <div class="an-pdf-info">${info.map(([t, x, html], j) => `<div><span>${esc(t)}</span><b class="${j > 2 && /\d/.test(x) ? "num" : ""}">${html ? x : esc(x)}</b></div>`).join("")}</div>
      <div class="an-pdf-com"><span>${rotCom}</span><p>${esc(i.comentario).replace(/\n/g, "<br>")}</p></div>
    </div>`;
  };
  return `<div class="pdf-rel pdf-pag an-pdf">
    <div class="pr-head"><img src="${LOGO_BRANCO}" alt="best Franquias"><div class="pr-head-t"><div class="pr-over">Análise de comissões</div><div class="pr-tit">Solicitação de análise</div></div></div>
    <div class="pr-id">
      <div class="pr-quem">${fotoPdf(f)}<div><div class="pr-over pr-muted">Franqueado</div><div class="pr-nome">${esc(f.responsavel || nomeUni(f))}</div><span class="pr-pill">${esc(uniLabel(f))}</span></div></div>
      <div class="pr-ref"><div><span>Mês de análise</span><b>${MESES_L[+a.mes.slice(5) - 1]}</b></div><div><span>Ano de análise</span><b>${a.mes.slice(0, 4)}</b></div></div>
    </div>
    <div class="pr-sec">Dados do franqueado</div>
    <div class="pr-desc pdf-avoid">${dados.map(([t, x]) => `<div><span>${t}</span><b>${esc(x)}</b></div>`).join("")}</div>
    <div class="pr-sec">Descrição da solicitação</div>
    <p class="pg-intro">${spc ? `Análise de ${n} venda${n === 1 ? "" : "s"} da ${esc(uniLabel(f))} (${esc(f.responsavel || nomeUni(f))}) referente${n === 1 ? "" : "s"} a ${esc(ref)}, com divergência entre o sistema e a planilha do SplitC. Abaixo estão as vendas, com a comissão provisionada no sistema e o motivo da divergência em cada uma.`
      : `${esc(f.responsavel || nomeUni(f))}, da ${esc(uniLabel(f))}, solicita a análise de ${n} venda${n === 1 ? "" : "s"} referente${n === 1 ? "" : "s"} a ${esc(ref)}. Abaixo estão as vendas questionadas, com a comissão provisionada no sistema e o comentário do franqueado em cada uma.`}</p>
    <div class="pr-sec">Vendas questionadas</div>
    ${a.itens.map(bloco).join("")}
    <div class="pr-foot">Gerado em ${dataLonga(HOJE)} · Best Franquias${a.atualizadoEm ? ` · Documento editado em ${dataBR(a.atualizadoEm.slice(0, 10))}` : ""}</div>
  </div>`;
}
async function baixarPdfAnalise(id, btn) {
  const a = (DB.analises || []).find(x => x.id === id); if (!a) return;
  if (btn) btn.disabled = true;
  toast("Gerando PDF…");
  try { await salvaPdf(htmlPdfAnalise(a), `analise-unidade-${franqById(a.franquiaId).codigo}-${a.mes}.pdf`); toast("PDF baixado"); }
  catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
  finally { if (btn && btn.isConnected) btn.disabled = false; }
}

// Só a lista é redesenhada ao digitar na busca (o campo não perde o foco)
function listaVendas() {
  const alvo = $("#v-lista"); if (!alvo) return;
  // a busca acha o nome do cliente ou o contrato/apólice (o número ignora pontuação e espaços)
  const termo = normal(FV.b.trim()), num = FV.b.toUpperCase().replace(/[^A-Z0-9]/g, "");
  const achou = v => normal(v.cliente).includes(termo) || (!!num && String(v.numeroApolice || "").toUpperCase().replace(/[^A-Z0-9]/g, "").includes(num));
  const vendas = DB.vendas.filter(v => (!FV.f || v.franquiaId === FV.f) && (!FV.p || v.produtoId === FV.p) && (!termo || achou(v)));
  alvo.innerHTML = FV.aba === "parcelas" ? tabelaParcelas(vendas) : tabelaVendasRealizadas(vendas.filter(v => (!FV.mv || ymOf(v.data) === FV.mv) && (FV.nv !== "nova" || v.nova)));
}
// primeiro = mostra só o primeiro nome do franqueado (o nome completo fica no title)
const celUnidade = (f, primeiro, sigla) => `<td style="min-width:${primeiro ? 110 : 150}px"><span class="pessoa">${avatarUni(f)}<span><b class="num" style="color:var(--text-strong)">${esc(f?.codigo)}</b><div class="muted uni-nome" title="${esc(f ? nomeUni(f) : "")}">${esc(f ? (primeiro ? nomeUni(f).trim().split(/\s+/)[0] : nomeUni(f)) : "")}</div>${sigla ? `<div class="uni-sigla" title="Sigla da unidade">${f?.sigla ? esc(f.sigla) : '<span class="muted">Sem sigla</span>'}</div>` : ""}</span></span></td>`;
// Coluna Fornecedor (Vendas realizadas): logo pequeno e o nome; sem fornecedor, um traço
const celFornecedor = nome => { if (!nome) return '<span class="muted">—</span>';
  const f = (DB.fornecedores || []).find(x => x.nome.toLowerCase() === nome.toLowerCase()) || {nome};
  return `<span class="forn-cel">${logoForn(f, "logo-forn logo-forn-s")}<span>${esc(nome)}</span></span>`; };
function tabelaVendasRealizadas(vs) {
  const lista = vs.sort((a,b) => b.data.localeCompare(a.data)), tots = lista.map(totaisVenda);
  if (!lista.length) return `<div class="empty">Nenhuma venda com esses filtros.</div>`;
  return `<div class="tbl-wrap"><table class="tbl-cards compact tbl-vendas" style="min-width:${isFranq() ? 880 : 900}px"><thead><tr><th>Unidade</th><th>Cliente e categoria</th><th>Fornecedor</th><th>Produto</th><th>Data da venda</th><th>Contrato/apólice</th><th>Apólice</th><th>${isFranq() ? "Regra de pagamento" : "Regra de pagamento (IA)"}</th><th class="r">Parcelas</th>${isFranq() ? "" : `<th class="r">Fat. bruto</th><th class="r">Fat. líquido</th><th class="r">Royalties</th>`}<th class="r">Comissão</th><th></th></tr></thead><tbody>
      ${lista.map((v,i) => { const f = franqById(v.franquiaId), t = tots[i]; return `<tr>
        ${celUnidade(f, true)}
        <td>${v.nova && !isFranq() ? `<span class="tag-nova">Nova</span>` : ""}${cliCat(v)}</td>
        <td>${celFornecedor(v.fornecedor)}</td>
        ${celProdParc(v)}
        <td class="num" style="white-space:nowrap">${dataBR(v.data)}</td>
        <td class="num num-apo">${v.numeroApolice ? esc(v.numeroApolice) : '<span class="muted">—</span>'}</td>
        <td>${celArquivo(v, "apolice")}</td>
        <td>${isFranq() ? `<button type="button" class="badge b-brand rg-ver" onclick="verRegraVenda('${v.id}')" title="Ver como funciona a comissão desta venda">${icon("info")}Ver</button>` : celArquivo(v, "regra")}</td>
        <td class="r num">${!v.parcelas.length && !isFranq() ? `<button type="button" class="btn-add so-icone" onclick="dlgVenda(null,'${v.id}')" title="Venda sem parcelas: clique para inserir" aria-label="Inserir parcelas">${icon("plus")}</button>` : `<button type="button" class="parc-btn" onclick="dlgParcelas('${v.id}')" title="Ver as parcelas">${t.n}<span>${t.n ? t.nPagas + " paga" + (t.nPagas===1?"":"s") : "sem parcelas"}</span></button>`}</td>
        ${isFranq() ? "" : `<td class="r num">${brl(t.bruto)}</td><td class="r num">${brl(t.liq)}</td><td class="r num">${brl(t.roy)}</td>`}
        <td class="r num"><b style="color:var(--text-strong)">${brl(t.rep)}</b><div style="font-size:12px;white-space:nowrap" class="${t.pago ? "" : "muted"}">Pago: ${brl(t.pago)}</div></td>
        <td class="r"><button class="icon-btn" data-menu="v-${v.id}" title="Mais opções" aria-label="Mais opções" onclick="menuVenda(this,'${v.id}')">${icon("ellipsis-vertical")}</button></td></tr>`; }).join("")}
      </tbody></table></div>`;
}
// Colunas de arquivo (Apólice e Regra de pagamento): com arquivo, só o clipe, que abre o menu Ver / Baixar / Alterar / Excluir;
// sem arquivo, só o "+" para inserir. Alterar e excluir: administrador e operador (o franqueado só insere a apólice que falta).
const ARQ = {apolice: {nome: "apólice", campo: "apoliceId", rota: "apolice"}, regra: {nome: "regra de pagamento", campo: "regraId", rota: "regra"}};
const podeMexerArquivo = () => !isFranq() && !VER;
function celArquivo(v, tipo) {
  const a = v[tipo], T = ARQ[tipo];
  if (a) return `<button type="button" class="icon-btn clip-btn" data-menu="arq-${tipo}-${v.id}" onclick="menuArquivo(this,'${v.id}','${tipo}')" title="${esc(T.nome.charAt(0).toUpperCase() + T.nome.slice(1))}: ${esc(a.nome)}" aria-label="Opções da ${T.nome}" aria-haspopup="menu">${icon("paperclip")}</button>`;
  const insere = podeMexerArquivo() || (tipo === "apolice" && isFranq() && !VER);
  return insere ? `<button type="button" class="btn-add so-icone" onclick="anexarArquivo('${v.id}','${tipo}')" title="Sem ${T.nome}: clique para inserir" aria-label="Inserir ${T.nome}">${icon("plus")}</button>` : `<span class="muted">—</span>`;
}
function menuArquivo(btn, vid, tipo) {
  const v = DB.vendas.find(x => x.id === vid), a = v && v[tipo]; if (!a) return;
  const url = `/v2/comissoes/api/arquivos/${encodeURIComponent(a.id)}`;
  openMenu(btn, `<a href="${url}" target="_blank" rel="noopener" onclick="closeMenu()">${icon("eye")}Ver</a>
    <a href="${url}?baixar=1" download onclick="closeMenu()">${icon("download")}Baixar</a>
    ${podeMexerArquivo() ? `<button type="button" onclick="closeMenu();anexarArquivo('${vid}','${tipo}',true)">${icon("refresh-cw")}Alterar</button>
    <button type="button" style="color:var(--danger-ink)" onclick="closeMenu();excluirArquivo('${vid}','${tipo}')">${icon("trash-2")}Excluir</button>` : ""}`);
}
function anexarArquivo(vid, tipo, troca) {
  const T = ARQ[tipo], Nome = T.nome.charAt(0).toUpperCase() + T.nome.slice(1);
  escolheArquivo(f => acao(async () => { const id = await enviaArquivo({file: f}); await api("PATCH", `/vendas/${vid}/${T.rota}`, {[T.campo]: id}); }, `${Nome} ${troca ? "alterada" : "inserida"}`));
}
function excluirArquivo(vid, tipo) {
  const T = ARQ[tipo], v = DB.vendas.find(x => x.id === vid), Nome = T.nome.charAt(0).toUpperCase() + T.nome.slice(1);
  confirmar(`Excluir a ${T.nome}?`, `${esc(v?.cliente || "")}${v?.[tipo] ? " · " + esc(v[tipo].nome) : ""}. A venda fica sem o arquivo e você pode inserir outro depois.`, "Excluir",
    b => acao(async () => { await api("PATCH", `/vendas/${vid}/${T.rota}`, {[T.campo]: null}); closeDialog(); }, `${Nome} excluída`, b));
}
function escolheArquivo(fn, maxMb = 10) {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".pdf,image/*";
  inp.onchange = () => { const f = inp.files[0]; if (!f) return; if (f.size > maxMb * 1024 * 1024) return toast(`O arquivo passa de ${maxMb} MB.`, true); fn(f); };
  inp.click();
}
// Uma linha por parcela de cada venda, filtrada pelo mês da parcela
function tabelaParcelas(vs) {
  const ls = [];
  vs.forEach(v => { const mp = masterPctDe(DB, v.franquiaId), num = numeracao(v); v.parcelas.forEach((pc, i) => { if ((!FV.mp || pc.mes === FV.mp) && (!FV.pg || stOf(pc) === FV.pg)) ls.push({...pc, ...divide(pc.liquido, v.pct, mp), idx:i, n:num[i].n, de:num[i].de, venda:v}); }); });
  if (!ls.length) return `<div class="empty">Nenhuma parcela com esses filtros.</div>`;
  ls.sort((a,b) => a.mes.localeCompare(b.mes) || b.venda.data.localeCompare(a.venda.data));
  const ativ = ls.filter(conta); PARC_ATIV = ativ;
  return `<div class="tbl-wrap"><table class="tbl-cards compact tbl-vendas tbl-parc" style="min-width:${isFranq() ? 780 : 980}px"><thead><tr><th>Unidade</th><th>Cliente e categoria</th><th>Produto</th><th>Contrato/<wbr>apólice</th><th>Data da venda</th><th>Mês da parcela</th>${isFranq() ? "" : `<th class="r">Valores ${dica([SPC_LETRAS.B, SPC_LETRAS.L, SPC_LETRAS.R].join("\n"))}</th>`}<th class="r">Comissão provisionada</th><th class="r">Comissão recebida</th><th class="r">Status de pagamento</th>${isFranq() ? `<th class="c">Bitrix</th><th></th>` : `<th class="c">Editar e Bitrix</th>`}</tr></thead><tbody>
    ${ls.map(l => { const f = franqById(l.venda.franquiaId), np = !conta(l); return `<tr class="${np ? "linha-np" : ""}">
      ${celUnidade(f, true)}
      <td class="cli">${cliCat(l.venda, true)}</td>
      ${celProdParc(l.venda)}
      <td class="num apol">${celApolice(l.venda)}</td>
      <td class="num dt-venda">${l.venda.data ? dataBR(l.venda.data) : '<span class="muted">—</span>'}</td>
      <td><button type="button" class="parc-btn parc-mes" onclick="dlgParcelas('${l.venda.id}')" title="Ver todas as parcelas desta venda (venda de ${dataBR(l.venda.data)})">${mesMedio(l.mes)}<span>${np ? "não conta" : `${l.n}/${l.de}`}</span></button><div class="tipo-cel">${tagTipo(l)}${btnComentario(l.venda.id, l.idx, l, "lista")}</div></td>
      ${isFranq() ? "" : `<td class="r num" data-label="Valores">${valsBLR(l.bruto, l.liquido, l.roy)}</td>`}<td class="r num"><b style="color:var(--text-strong)">${brl(l.rep)}</b></td><td class="r">${celRecebida(l)}</td>
      <td class="r">${selStatus(l.venda.id, l.idx, l, "lista")}</td>${isFranq() ? `<td class="c">${celBitrix(l.venda)}</td>` : `<td class="c"><div class="parc-acoes"><button class="icon-btn" title="Editar as parcelas desta venda" aria-label="Editar as parcelas de ${esc(l.venda.cliente || "")}" onclick="dlgParcelasEditar('${l.venda.id}')">${icon("pencil")}</button>${celBitrix(l.venda)}</div></td>`}${isFranq() ? `<td class="r"><button class="icon-btn" data-menu="p-${l.venda.id}-${l.idx}" title="Mais opções" aria-label="Mais opções" onclick="menuParcela(this,'${l.venda.id}',${l.idx})">${icon("ellipsis-vertical")}</button></td>` : ""}</tr>`; }).join("")}
    </tbody>${isFranq() ? `<tfoot><tr><td colspan="6">Total · ${ativ.length} parcela${ativ.length === 1 ? "" : "s"}${ativ.length < ls.length ? ` <span class="muted" style="font-weight:500">(${ls.length - ativ.length} não paga${ls.length - ativ.length === 1 ? "" : "s"} fora)</span>` : ""}</td><td class="r num">${brl(sum(ativ,l=>l.rep))}</td><td class="r num" id="tot-receb">${totRecebida(ativ)}</td><td class="r" style="white-space:nowrap;font-weight:500">Pago: ${brl(sum(ativ.filter(l => stOf(l) === "pago"),l=>l.rep))}</td><td></td><td></td></tr></tfoot>` : `<tfoot><tr><td colspan="6">Total · ${ativ.length} parcela${ativ.length === 1 ? "" : "s"}${ativ.length < ls.length ? ` <span class="muted" style="font-weight:500">(${ls.length - ativ.length} não paga${ls.length - ativ.length === 1 ? "" : "s"} fora)</span>` : ""}</td><td class="r num" data-label="Valores">${valsBLR(sum(ativ,l=>l.bruto), sum(ativ,l=>l.liquido), sum(ativ,l=>l.roy))}</td><td class="r num">${brl(sum(ativ,l=>l.rep))}</td><td class="r num" id="tot-receb">${totRecebida(ativ)}</td><td class="r" style="white-space:nowrap;font-weight:500">Pago: ${brl(sum(ativ.filter(l => stOf(l) === "pago"),l=>l.rep))}</td><td></td></tr></tfoot>`}</table></div>`;
}
// Parcelas a receber: bruto, líquido e royalties numa coluna só (B, L e R, como no Comparativo SplitC), para a tabela caber sem rolar
const valsBLR = (b, l, r) => `<div class="parc-vals">${[["B", b], ["L", l], ["R", r]].map(([k, v]) => `<i data-tip="${esc(SPC_LETRAS[k])}">${k}</i><span>${brl(v)}</span>`).join("")}</div>`;
// Parcelas a receber: o número da apólice abre a apólice anexada à venda numa nova aba (sem número, "Ver apólice")
const celApolice = v => { const n = v.numeroApolice, a = v.apolice;
  if (a) return `<a class="pp-link apol-link" href="/v2/comissoes/api/arquivos/${encodeURIComponent(a.id)}" target="_blank" rel="noopener" title="Abrir a apólice anexada (${esc(a.nome)})">${n ? esc(n) : "Ver apólice"}</a>`;
  return n ? `<span title="Venda sem apólice anexada">${esc(n)}</span>` : '<span class="muted">—</span>'; };
// Coluna "Produto" (Vendas realizadas e Parcelas a receber): o nome abre o modal com a regra de pagamento do produto
const celProdParc = v => `<td class="prod-parc">${v.produtoParceiro ? `<button type="button" class="pp-link" onclick="verRegraVenda('${v.id}')" title="Ver a regra de comissão deste produto">${esc(v.produtoParceiro)}</button>`
  : v.fornecedor && CAT_SEM_PRODUTO.has(v.produtoId) ? `<button type="button" class="pp-link pp-unica" onclick="verRegraVenda('${v.id}')" title="Esta categoria não tem produto: ver a regra do fornecedor">Regra do fornecedor</button>` : '<span class="muted">—</span>'}</td>`;
// Parcelas a receber: comissão recebida, digitada na própria lista (administrador e operador; o franqueado só vê).
// Grava ao sair do campo, sem redesenhar a tela (o foco segue para o próximo campo).
const totRecebida = ls => { const c = ls.filter(l => l.recebida != null); return c.length ? brl(sum(c, l => l.recebida)) : '<span class="muted">—</span>'; };
// Recebida igual à provisionada (ao centavo): o campo fica verde
const recebOk = (rec, rep) => rec != null && Math.abs(rec - r2(rep)) < 0.005;
const celRecebida = l => isFranq() || VER
  ? (l.recebida != null ? `<span class="num ${recebOk(l.recebida, l.rep) ? "receb-ok-txt" : ""}">${brl(l.recebida)}</span>` : '<span class="muted">—</span>')
  : `<div class="input-affix receb ${recebOk(l.recebida, l.rep) ? "receb-ok" : ""}" title="${recebOk(l.recebida, l.rep) ? "Bate com a comissão provisionada" : ""}"><span class="pre">R$</span><input class="input num" data-rep="${r2(l.rep)}" inputmode="decimal" data-mask="dinheiro" value="${l.recebida != null ? fmtIn(l.recebida) : ""}" placeholder="0,00" aria-label="Comissão recebida de ${esc(l.venda.cliente || "")}, ${mesMedio(l.mes)}" onchange="salvaRecebida('${l.venda.id}',${l.idx},this)"></div>`;
let PARC_ATIV = []; // parcelas que contam na lista aberta (para refazer o total da comissão recebida)
const atualizaTotRecebida = () => { const t = $("#tot-receb"); if (t) t.innerHTML = totRecebida(PARC_ATIV); };
async function salvaRecebida(vid, idx, inp) {
  const v = DB.vendas.find(x => x.id === vid), pc = v && v.parcelas[idx]; if (!pc) return;
  const t = inp.value.trim(), val = t ? r2(parseBR(t)) : null;
  if (val === (pc.recebida ?? null)) return;
  inp.disabled = true;
  try {
    await api("PATCH", `/parcelas/${vid}/${idx}`, {recebida: val});
    pc.recebida = val;
    const l = PARC_ATIV.find(x => x.venda.id === vid && x.idx === idx); if (l) l.recebida = val;
    const ok = recebOk(val, Number(inp.dataset.rep)); inp.parentNode.classList.toggle("receb-ok", ok); inp.parentNode.title = ok ? "Bate com a comissão provisionada" : "";
    toast(val == null ? "Comissão recebida apagada" : "Comissão recebida salva");
  } catch (e) { if (e.message !== "Sessão expirada") toast(e.message, true); inp.value = pc.recebida != null ? fmtIn(pc.recebida) : ""; }
  finally { inp.disabled = false; }
  atualizaTotRecebida();
}
// Parcelas a receber: abre o card da venda no Bitrix (câmbio não tem card)
const celBitrix = v => v.bitrix ? `<a class="icon-btn bx-btn" href="${esc(v.bitrix)}" target="_blank" rel="noopener" title="Abrir o card da venda no Bitrix" aria-label="Abrir o card da venda de ${esc(v.cliente || "")} no Bitrix">${icon("external-link")}</a>`
  : `<span class="muted" title="${v.produtoId === "cambio" ? "Câmbio não tem card no Bitrix" : "Venda sem link do Bitrix"}">—</span>`;
const selStatus = (vid, idx, pc, onde) => isFranq()
  ? `<span class="badge ${stOf(pc) === "pago" ? "b-ok" : stOf(pc) === "nao_pago" ? "b-off" : "b-pend"}" ${pc.motivo ? `title="${esc(pc.motivo)}"` : ""}>${ST_NOME[stOf(pc)]}</span>${btnMotivo(vid, idx, pc, onde)}`
  : `<select class="select st-sel st-${stOf(pc)}" aria-label="Status de pagamento" onchange="mudaStatus('${vid}',${idx},this.value,'${onde}',this)">${Object.entries(ST_NOME).map(([k,n]) => `<option value="${k}" ${stOf(pc)===k?"selected":""}>${n}</option>`).join("")}</select>${btnMotivo(vid, idx, pc, onde)}`;
// Etiqueta do tipo do recebível: parcela (fechamento) ou recorrência; e o ícone do comentário, quando houver
const tagTipo = pc => pc.tipo === "recorrencia" ? `<span class="tag-tipo t-rec">Recorrência</span>` : `<span class="tag-tipo">Parcela</span>`;
const btnComentario = (vid, idx, pc, onde) => (pc.comentario || "").trim() ? `<button type="button" class="icon-btn com-ver" title="${esc(pc.comentario)}" aria-label="Ver comentário" onclick="verComentario('${vid}',${idx},'${onde}')">${icon("message-square-text")}</button>` : "";
function verComentario(vid, idx, onde) {
  const v = DB.vendas.find(x => x.id === vid), pc = v.parcelas[idx], p = prodById(v.produtoId);
  openDialog(`${dlgHead("Comentário " + (pc.tipo === "recorrencia" ? "da recorrência" : "da parcela"), `${esc(p.nome)} · ${esc(v.cliente || "")} · ${mesMedio(pc.mes)}`)}
    <div class="note" style="margin:0">${icon("message-square-text")}<div style="white-space:pre-wrap">${esc(pc.comentario || "")}</div></div>
    <div class="dialog-foot" style="margin-top:20px"><button type="button" class="btn btn-primary" id="cm-v">${onde === "modal" ? "Voltar" : "Fechar"}</button></div>`);
  $("#cm-v").onclick = () => onde === "modal" ? dlgParcelas(vid) : closeDialog();
}
// Ícone ao lado do "Não pago": abre a justificativa (com Editar para quem pode alterar)
const btnMotivo = (vid, idx, pc, onde) => stOf(pc) === "nao_pago" ? `<button type="button" class="icon-btn st-mot" title="Ver motivo do não pagamento" aria-label="Ver motivo do não pagamento" onclick="verMotivo('${vid}',${idx},'${onde}')">${icon("message-square-text")}</button>` : "";
function verMotivo(vid, idx, onde) {
  const v = DB.vendas.find(x => x.id === vid), pc = v.parcelas[idx], p = prodById(v.produtoId);
  const volta = () => onde === "modal" ? dlgParcelas(vid) : closeDialog();
  openDialog(`${dlgHead("Motivo do não pagamento", `${esc(p.nome)} · ${esc(v.cliente || "")} · ${mesMedio(pc.mes)}`)}
    <div class="note" style="margin:0">${icon("info")}<div style="white-space:pre-wrap">${pc.motivo ? esc(pc.motivo) : `<span class="muted">Nenhum motivo informado.</span>`}</div></div>
    <div class="dialog-foot" style="margin-top:20px"><button type="button" class="btn btn-ghost" id="mt-v">${onde === "modal" ? "Voltar" : "Fechar"}</button>${isFranq() ? "" : `<button type="button" class="btn btn-primary" id="mt-e">${icon("pencil")}Editar</button>`}</div>`);
  $("#mt-v").onclick = volta;
  if (!isFranq()) $("#mt-e").onclick = () => mudaStatus(vid, idx, "nao_pago", onde);
}
// "Não pago" pede o motivo antes de gravar; depois volta para onde estava (modal de parcelas ou lista)
function mudaStatus(vid, idx, status, onde, sel) {
  const volta = () => onde === "modal" ? dlgParcelas(vid) : null;
  const grava = (motivo, btn) => acao(() => api("PATCH", `/parcelas/${vid}/${idx}`, {status, motivo}), status === "nao_pago" ? "Parcela marcada como não paga" : "Status: " + ST_NOME[status], btn).then(ok => { if (ok) { if (onde !== "modal") closeDialog(); volta(); } else if (sel) render(); });
  if (status !== "nao_pago") return grava("");
  const pc = DB.vendas.find(v => v.id === vid).parcelas[idx];
  openDialog(`${dlgHead("Parcela não paga", "Ela deixa de contar como parcela a pagar: sai dos totais e da contagem de parcelas.")}
    <form id="f-np"><div class="field"><label for="np-m">Motivo do não pagamento</label><textarea class="input textarea" id="np-m" rows="3" maxlength="500" required placeholder="Ex.: cliente cancelou o contrato">${esc(pc.motivo || "")}</textarea></div>
    <div class="err" id="np-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" id="np-c">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div></form>`);
  $("#np-c").onclick = () => { if (onde === "modal") dlgParcelas(vid); else { closeDialog(); render(); } };
  $("#f-np").onsubmit = e => { e.preventDefault(); const m = $("#np-m").value.trim(); if (!m) { const er = $("#np-err"); er.hidden = false; er.textContent = "Informe o motivo."; return; } grava(m, e.submitter); };
}
// Análise por produto: % das vendas de cada produto, seguindo os filtros de unidade e mês (o filtro de produto não entra)
function analiseProdutos() {
  const base = DB.vendas.filter(v => (!FV.f || v.franquiaId === FV.f) && (!FV.mv || ymOf(v.data) === FV.mv));
  const f = FV.f && franqById(FV.f);
  const quem = (f ? uniLabel(f) + " · " + nomeUni(f) : "Todas as unidades") + (FV.mv ? " · " + mesLongo(FV.mv) : ", todos os meses");
  const linhasP = DB.produtos.map(p => {
    const vs = base.filter(v => v.produtoId === p.id), ts = vs.map(totaisVenda);
    return {p, n: vs.length, liq: sum(ts, t => t.liq), rep: sum(ts, t => t.rep), roy: sum(ts, t => t.roy)};
  }).sort((a,b) => b.n - a.n || b.liq - a.liq); // todos os produtos, mesmo sem vendas

  const total = base.length;
  // % inteiros que somam 100 (maiores restos)
  const exatos = linhasP.map(x => total ? x.n / total * 100 : 0), pcs = exatos.map(Math.floor);
  let falta = total ? 100 - pcs.reduce((s, x) => s + x, 0) : 0;
  exatos.map((e, k) => [e - pcs[k], k]).sort((a, b) => b[0] - a[0]).forEach(([, k]) => { if (falta > 0) { pcs[k]++; falta--; } });
  const tot = k => sum(linhasP, x => x[k]);
  return `<div class="card"><div class="card-head"><div><h2>Vendas por produto</h2><div class="muted" style="font-size:13px">${esc(quem)} · ${total} venda${total === 1 ? "" : "s"}. Use os filtros de unidade e mês abaixo.</div></div></div>
    <div class="prod-an">
      <div class="prod-an-h"><span>Produto</span><span></span><span class="r">Vendas</span><span class="r">% das vendas</span><span class="r">Fat. líquido</span><span class="r">Comissão</span><span class="r">Royalties</span></div>
      ${linhasP.map((x, k) => `<div class="prod-an-l">
        <span class="prod" title="${esc(x.p.nome)}"><span class="dot" style="background:${x.p.cor}"></span><span class="prod-an-n">${esc(x.p.nome)}</span></span>
        <span class="prod-an-bar" aria-hidden="true"><i style="width:${exatos[k]}%;background:${x.p.cor}"></i></span>
        <span class="r num" data-l="Vendas">${x.n}</span><b class="r num" data-l="% das vendas">${pcs[k]}%</b><span class="r num" data-l="Fat. líquido">${brl(x.liq)}</span><span class="r num" data-l="Comissão">${brl(x.rep)}</span><span class="r num" data-l="Royalties">${brl(x.roy)}</span></div>`).join("")}
      <div class="prod-an-l prod-an-t"><b>Total</b><span></span><b class="r num" data-l="Vendas">${total}</b><b class="r num" data-l="% das vendas">${total ? "100%" : "0%"}</b><b class="r num" data-l="Fat. líquido">${brl(tot("liq"))}</b><b class="r num" data-l="Comissão">${brl(tot("rep"))}</b><b class="r num" data-l="Royalties">${brl(tot("roy"))}</b></div>
    </div></div>`;
}
function menuVenda(btn, id) {
  const v = DB.vendas.find(x => x.id === id);
  if (isFranq()) return openMenu(btn, `<button onclick="closeMenu();dlgDetalhesVenda('${id}')">${icon("receipt-text")}Detalhes da venda</button>
    ${v.apolice ? `<a href="/v2/comissoes/api/arquivos/${encodeURIComponent(v.apolice.id)}" target="_blank" rel="noopener" onclick="closeMenu()">${icon("paperclip")}Abrir apólice</a>` : ""}`);
  openMenu(btn, `<button onclick="closeMenu();dlgParcelas('${id}')">${icon("menu")}Ver parcelas</button>
    <button onclick="closeMenu();dlgVenda(null,'${id}')">${icon("pencil")}Editar</button>
    ${v.bitrix ? `<a href="${esc(v.bitrix)}" target="_blank" rel="noopener" onclick="closeMenu()">${icon("external-link")}Abrir no Bitrix</a>` : ""}
    ${v.apolice ? `<a href="/v2/comissoes/api/arquivos/${encodeURIComponent(v.apolice.id)}" target="_blank" rel="noopener" onclick="closeMenu()">${icon("paperclip")}Abrir apólice</a>` : ""}
    <button class="danger" onclick="closeMenu();dlgExcluirVenda('${id}')">${icon("trash-2")}Excluir</button>`);
}
// Parcelas de um mês do gráfico (cliente, produto, parcela, status e comissão); o total é o valor da barra.
// Franqueado: no gráfico dele. Administrador e operador: na opção "Comissão dos franqueados", com a coluna da unidade.
function dlgComissaoMes(m) {
  const d = CHART_DATA.geral; if (!d) return;
  const ls = d.ls.filter(l => l.mes === m).sort((a, b) => a.venda.data.localeCompare(b.venda.data) || (a.venda.cliente || "").localeCompare(b.venda.cliente || ""));
  const tipo = VAL === "real" ? "realizada" : "projetada";
  const badge = l => stOf(l) === "pago" ? `<span class="badge b-ok">Pago</span>` : `<span class="badge b-pend">Pendente</span>`;
  const uni = !isFranq(), fu = PF.f && franqById(PF.f);
  openDialog(`${dlgHead("Comissão de " + mesLongo(m), `${uni ? (fu ? esc(uniLabel(fu)) + " · " : "Todas as unidades · ") : ""}Comissão ${tipo} · ${ls.length} parcela${ls.length === 1 ? "" : "s"}${m > MES_ATUAL ? " · previsto" : ""}`)}
    ${ls.length ? `<div class="tbl-wrap" style="margin:0;padding:0"><table class="tbl-cards compact"><thead><tr>${uni ? "<th>Unidade</th>" : ""}<th>Cliente</th><th>Produto</th><th>Parcela</th><th>Status</th><th class="r">Comissão</th></tr></thead><tbody>
    ${ls.map(l => `<tr>${uni ? celUnidade(franqById(l.venda.franquiaId)) : ""}<td><b style="color:var(--text-strong);font-weight:600">${esc(l.venda.cliente || "—")}</b><div class="muted" style="font-size:12px">venda de ${dataBR(l.venda.data)}</div></td><td>${prodTag(l.venda.produtoId, "")}</td><td><div class="tipo-cel"><span class="num">${l.n}/${l.de}</span>${tagTipo(l)}</div></td><td>${badge(l)}</td><td class="r num"><b style="color:var(--text-strong)">${brl(l.rep)}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="${uni ? 5 : 4}">Total do mês</td><td class="r num">${brl(sum(ls, l => l.rep))}</td></tr></tfoot></table></div>` : `<div class="empty">Nenhuma parcela neste mês.</div>`}
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, uni ? "wide2" : true);
}
// Franqueado: detalhamento da venda, do faturamento bruto até a comissão (em destaque)
function dlgDetalhesVenda(id) {
  const v = DB.vendas.find(x => x.id === id); if (!v) return;
  const f = franqById(v.franquiaId), p = prodById(v.produtoId), t = totaisVenda(v), imp = r2(t.bruto - t.liq);
  const lin = (nome, valor, ajuda, cls = "") => `<div class="det-l ${cls}"><div><span>${nome}</span>${ajuda ? `<small>${ajuda}</small>` : ""}</div><span class="num">${valor}</span></div>`;
  openDialog(`${dlgHead("Detalhes da venda", `${esc(p.nome)} · ${esc(v.cliente || "")} · ${dataBR(v.data)}`)}
    <div class="det-venda">
      ${lin("Faturamento bruto", brl(t.bruto), "O que o fornecedor paga por esta venda.")}
      ${lin("Imposto", "− " + brl(imp), `${pctf(p.imposto ?? 21)} sobre o faturamento bruto.`, "det-menos")}
      ${lin("Faturamento líquido", brl(t.liq), "Faturamento bruto menos o imposto.", "det-sub")}
      ${lin("Royalties", "− " + brl(t.roy), `${pctf(r2(100 - v.pct))} do faturamento líquido, para a franqueadora.`, "det-menos")}
      <div class="det-com"><div><span>Comissão</span><small>${pctf(v.pct)} do faturamento líquido, para a sua unidade.</small></div><b class="num">${brl(t.rep)}</b></div>
      <div class="det-pago muted">${t.n} parcela${t.n === 1 ? "" : "s"} · ${t.nPagas} paga${t.nPagas === 1 ? "" : "s"} · Comissão já paga: <b class="num">${brl(t.pago)}</b></div>
    </div>
    <div class="dialog-foot" style="margin-top:20px">${t.n ? `<button class="btn btn-ghost" onclick="dlgParcelas('${id}')">${icon("menu")}Ver parcelas</button>` : ""}<button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`);
}
function menuParcela(btn, vid, idx) { openMenu(btn, `<button onclick="closeMenu();dlgDetalhesParcela('${vid}',${idx})">${icon("receipt-text")}Detalhes da parcela</button>`); }
function dlgDetalhesParcela(vid, idx) {
  const v = DB.vendas.find(x => x.id === vid), pc = v?.parcelas[idx]; if (!pc) return;
  const p = prodById(v.produtoId), d = divide(pc.liquido, v.pct, masterPctDe(DB, v.franquiaId)), imp = r2(pc.bruto - pc.liquido), num = numeracao(v)[idx];
  const lin = (nome, valor, ajuda, cls = "") => `<div class="det-l ${cls}"><div><span>${nome}</span>${ajuda ? `<small>${ajuda}</small>` : ""}</div><span class="num">${valor}</span></div>`;
  const st = stOf(pc), badge = st === "pago" ? `<span class="badge b-ok">Pago</span>` : st === "nao_pago" ? `<span class="badge b-off">Não pago</span>` : `<span class="badge b-pend">Pendente</span>`;
  openDialog(`${dlgHead("Detalhes da parcela", `${esc(p.nome)} · ${esc(v.cliente || "")} · ${mesMedio(pc.mes)}${conta(pc) ? ` · ${pc.tipo === "recorrencia" ? "recorrência" : "parcela"} ${num.n}/${num.de}` : ""}`)}
    <div class="det-venda">
      <div class="det-pago" style="margin:0 0 8px">${tagTipo(pc)}${(pc.comentario || "").trim() ? `<div class="muted" style="margin-top:6px;white-space:pre-wrap">Comentário: ${esc(pc.comentario)}</div>` : ""}</div>
      ${lin("Faturamento bruto", brl(pc.bruto), "O que o fornecedor paga nesta parcela.")}
      ${lin("Imposto", "− " + brl(imp), `${pctf(p.imposto ?? 21)} sobre o faturamento bruto.`, "det-menos")}
      ${lin("Faturamento líquido", brl(pc.liquido), "Faturamento bruto menos o imposto.", "det-sub")}
      ${lin("Royalties", "− " + brl(d.roy), `${pctf(r2(100 - v.pct))} do faturamento líquido, para a franqueadora.`, "det-menos")}
      <div class="det-com"><div><span>Comissão</span><small>${pctf(v.pct)} do faturamento líquido, para a sua unidade.</small></div><b class="num">${brl(d.rep)}</b></div>
      <div class="det-pago">${badge}${st === "pago" && pc.pagoEm ? ` <span class="muted">em ${dataBR(pc.pagoEm)}</span>` : ""}${st === "nao_pago" && pc.motivo ? `<div class="muted" style="margin-top:6px">Motivo: ${esc(pc.motivo)}</div>` : ""}</div>
    </div>
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-ghost" onclick="dlgDetalhesVenda('${vid}')">${icon("receipt-text")}Detalhes da venda</button><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`);
}
function dlgParcelas(id) {
  const v = DB.vendas.find(x => x.id === id); if (!v) return closeDialog();
  const f = franqById(v.franquiaId), p = prodById(v.produtoId), mp = masterPctDe(DB, v.franquiaId), num = numeracao(v);
  const ls = v.parcelas.map((pc,i) => ({...pc, ...divide(pc.liquido, v.pct, mp), idx:i, n:num[i].n, de:num[i].de}));
  const ativ = ls.filter(conta), t = totaisVenda(v), pend = ativ.filter(l => stOf(l) === "pendente").length;
  noModal(`${dlgHead("Parcelas · " + esc(p.nome), `${esc(uniLabel(f))} · ${esc(nomeUni(f))} · ${esc(v.cliente || "")}`)}
    <div class="tbl-wrap" style="margin:0;padding:0"><table class="tbl-cards compact" style="min-width:${isFranq() ? 620 : 760}px"><thead><tr><th>Parcela</th><th>Mês</th><th class="r">Bruto</th><th class="r">Líquido</th><th class="r">Royalties</th><th class="r">Comissão</th><th class="r">Status de pagamento</th></tr></thead><tbody>
    ${ls.map(l => `<tr class="${conta(l) ? "" : "linha-np"}"><td><div class="tipo-cel"><span class="num">${conta(l) ? `${l.n}/${l.de}` : "—"}</span>${tagTipo(l)}</div></td><td>${mesMedio(l.mes)}</td><td class="r num">${brl(l.bruto)}</td><td class="r num">${brl(l.liquido)}</td><td class="r num">${brl(l.roy)}</td><td class="r num"><b>${brl(l.rep)}</b></td>
      <td class="r"><div class="st-com">${selStatus(id, l.idx, l, "modal")}${btnComentario(id, l.idx, l, "modal")}</div></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="2">Total${ativ.length < ls.length ? ` <span class="muted" style="font-weight:500">(sem as não pagas)</span>` : ""}</td><td class="r num">${brl(t.bruto)}</td><td class="r num">${brl(t.liq)}</td><td class="r num">${brl(t.roy)}</td><td class="r num">${brl(t.rep)}</td><td class="r" style="font-weight:500;white-space:nowrap">Pago: ${brl(t.pago)}</td></tr></tfoot></table></div>
    ${v.observacoes ? `<div class="note obs-neg" style="margin:16px 0 0">${icon("info")}<div class="obs-neg-c"><div class="obs-neg-h"><b>Observações da negociação</b><button type="button" class="btn btn-ghost btn-s" aria-expanded="false" aria-controls="obs-neg-t" onclick="alternaObs(this)">Ver</button></div><div id="obs-neg-t" class="obs-neg-t" hidden>${esc(v.observacoes).replace(/\n/g, "<br>")}</div></div></div>` : ""}
    ${ls.length ? "" : `<div class="empty">Esta venda ainda não tem pagamentos cadastrados.${isFranq() ? "" : " Use Editar para adicionar os meses."}</div>`}
    <div class="dialog-foot" style="margin-top:20px">${isFranq() ? "" : `<button class="btn btn-ghost" onclick="dlgParcelasEditar('${id}')">${icon("pencil")}Editar</button>`}${pend && !isFranq() ? `<button class="btn btn-ghost" onclick="pagarTodas('${id}',this)">${icon("check-check")}Marcar pendentes como pagas</button>` : ""}<button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, "wide2");
}
// Troca o conteúdo do modal já aberto (sem abrir outro nem repetir a animação); sem modal aberto, abre um
function noModal(html, wide) {
  const d = $("#layer .dialog");
  if (!d) return openDialog(html, wide);
  d.className = "dialog " + (wide === true ? "wide" : wide || ""); d.innerHTML = html;
}
// Edição das parcelas no próprio modal de Parcelas: os campos da tabela ficam editáveis (mês, bruto, na nota, status)
// e dá para adicionar e remover parcelas. Grava só as parcelas (PUT /vendas/:id/parcelas); "Editar venda" lê as mesmas.
function dlgParcelasEditar(id) {
  const v = DB.vendas.find(x => x.id === id); if (!v) return closeDialog();
  const f = franqById(v.franquiaId), p = prodById(v.produtoId), mp = masterPctDe(DB, v.franquiaId), imp = p?.imposto ?? 21;
  // a tabela edita as parcelas de fechamento; a recorrência (vitalício) é editada no bloco de baixo, como no formulário da venda
  const rows = v.parcelas.filter(pc => pc.tipo !== "recorrencia").map(pc => ({...pc, status: stOf(pc), brutoOrig: pc.bruto}));
  const {ant: recAnt, rec} = recDe(v); let R;
  // líquido: o gravado vale até o bruto mudar (vendas antigas); depois, bruto menos o imposto do produto
  const liq = r => r.bruto === r.brutoOrig && r.liquido > 0 ? r.liquido : r2(r.bruto * (1 - imp/100));
  const mesesDe = m => OPC_MESES.includes(m) ? OPC_MESES : [m, ...OPC_MESES].sort();
  const calc = r => { const d = divide(liq(r), v.pct, mp); return [liq(r), d.roy, d.rep]; };
  const draw = () => {
    const num = (() => { const n = rows.filter(conta).length; let k = 0; return rows.map(r => conta(r) ? `${++k}/${n}` : "—"); })();
    noModal(`${dlgHead("Parcelas · " + esc(p.nome), `${esc(uniLabel(f))} · ${esc(nomeUni(f))} · ${esc(v.cliente || "")}`)}
      <form id="f-parc" novalidate>
      <div class="tbl-wrap" style="margin:0;padding:0"><table class="tbl-cards compact parc-ed"><thead><tr><th>Parcela</th><th>Mês</th><th>Bruto</th><th class="r">Líquido</th><th class="r">Royalties</th><th class="r">Comissão</th><th>Status de pagamento</th><th></th><th></th></tr></thead><tbody>
      ${rows.map((r, i) => { const [l, roy, rep] = calc(r); return `<tr class="${conta(r) ? "" : "linha-np"}">
        <td class="num">${num[i]}</td>
        <td><select class="select" data-i="${i}" data-k="mes" aria-label="Mês da parcela ${i + 1}">${mesesDe(r.mes).map(m => `<option value="${m}" ${r.mes === m ? "selected" : ""}>${mesMedio(m)}</option>`).join("")}</select></td>
        <td><div class="input-affix"><span class="pre">R$</span><input class="input num" data-i="${i}" data-k="bruto" inputmode="decimal" data-mask="dinheiro" value="${r.bruto ? fmtIn(r.bruto) : ""}" placeholder="0,00" aria-label="Bruto da parcela ${i + 1}"></div></td>
        <td class="r num" data-c="l${i}">${brl(l)}</td><td class="r num" data-c="r${i}">${brl(roy)}</td><td class="r num"><b data-c="c${i}">${brl(rep)}</b></td>
        <td><select class="select st-sel st-${r.status}" data-i="${i}" data-k="status" aria-label="Status de pagamento da parcela ${i + 1}">${Object.entries(ST_NOME).map(([k, n]) => `<option value="${k}" ${r.status === k ? "selected" : ""}>${n}</option>`).join("")}</select>
          ${r.status === "nao_pago" ? `<input class="input pe-mot" data-i="${i}" data-k="motivo" maxlength="500" value="${esc(r.motivo || "")}" placeholder="Motivo do não pagamento" aria-label="Motivo do não pagamento da parcela ${i + 1}">` : ""}</td>
        <td class="r">${btnComParc(r, i)}</td>
        <td class="r"><button type="button" class="icon-btn del" data-del="${i}" title="Remover esta parcela" aria-label="Remover a parcela ${i + 1}">${icon("trash-2")}</button></td></tr>
        ${r.abreCom || (r.comentario || "").trim() ? `<tr class="pe-com-row"><td colspan="9">${campoComParc(r, i)}</td></tr>` : ""}`; }).join("")}
      </tbody><tfoot><tr><td colspan="2">Total${rows.some(r => !conta(r)) ? ` <span class="muted" style="font-weight:500">(sem as não pagas)</span>` : ""}</td><td class="num" data-c="tb"></td><td class="r num" data-c="tl"></td><td class="r num" data-c="tr"></td><td class="r num" data-c="tc"></td><td colspan="3"></td></tr></tfoot></table></div>
      ${rows.length ? "" : `<div class="empty">Nenhuma parcela de fechamento. Use Adicionar parcela.</div>`}
      ${AVISO_MES_PARC()}
      <button type="button" class="btn btn-ghost btn-s" id="pe-add" style="margin-top:12px">${icon("plus")}Adicionar parcela</button>
      <div class="muted" style="font-size:13px;margin:12px 0 16px">Líquido = bruto menos ${pctf(imp)} de imposto. Comissão da venda: ${pctf(v.pct)}. Pago e status de cada mês da recorrência continuam sendo alterados na lista de parcelas.</div>
      ${blocoRec(rec)}
      <div class="err" id="pe-err" hidden></div>
      <div class="dialog-foot" style="margin-top:20px"><button type="button" class="btn btn-ghost" id="pe-c">Cancelar</button><button class="btn btn-primary" type="submit">${icon("check")}Salvar alterações</button></div>
      </form>`, "wide2");
    const form = $("#f-parc"), cel = k => form.querySelector(`[data-c="${k}"]`);
    R = ligaRec(rec, recAnt, () => imp, () => v.pct, () => mp); R.upd();
    const somas = () => { const ok = rows.filter(r => conta(r) && r.bruto > 0), ds = ok.map(calc);
      cel("tb").textContent = brl(sum(ok, r => r.bruto)); cel("tl").textContent = brl(sum(ds, d => d[0])); cel("tr").textContent = brl(sum(ds, d => d[1])); cel("tc").textContent = brl(sum(ds, d => d[2])); };
    somas();
    form.addEventListener("input", e => {
      const i = e.target.dataset.i, k = e.target.dataset.k; if (i == null) return;
      const r = rows[+i]; $("#pe-err").hidden = true;
      if (k === "motivo") { r.motivo = e.target.value; return; }
      if (k === "comentario") { r.comentario = e.target.value; return; }
      if (k !== "bruto") return;
      r.bruto = parseBR(e.target.value);
      const [l, roy, rep] = calc(r);
      cel("l" + i).textContent = brl(l); cel("r" + i).textContent = brl(roy); cel("c" + i).textContent = brl(rep);
      somas();
    });
    form.addEventListener("change", e => {
      const i = e.target.dataset.i, k = e.target.dataset.k; if (i == null) return;
      if (k === "mes") { rows[+i].mes = e.target.value; rows.sort((a, b) => a.mes.localeCompare(b.mes)); draw(); }
      if (k === "status") { rows[+i].status = e.target.value; draw(); if (e.target.value === "nao_pago") $("#f-parc").querySelector(`[data-k="motivo"][data-i="${i}"]`)?.focus(); }
    });
    form.addEventListener("click", e => {
      const del = e.target.closest("[data-del]"), com = e.target.closest("[data-com]");
      if (del) { rows.splice(+del.dataset.del, 1); draw(); }
      if (com) { const r = rows[+com.dataset.com]; r.abreCom = !r.abreCom || !!(r.comentario || "").trim(); draw(); $("#f-parc").querySelector(`[data-k="comentario"][data-i="${com.dataset.com}"]`)?.focus(); }
    });
    $("#pe-add").onclick = () => {
      const last = rows[rows.length - 1];
      rows.push({mes: last ? addM(last.mes, 1) : MES_ATUAL, bruto: last ? last.bruto : 0, brutoOrig: null, liquido: 0, pago: false, pagoEm: null, naNota: false, status: "pendente", motivo: "", tipo: "fechamento"});
      draw(); const ins = $("#f-parc").querySelectorAll('input[data-k="bruto"]'); ins[ins.length - 1]?.focus();
    };
    $("#pe-c").onclick = () => dlgParcelas(id);
    form.onsubmit = async e => {
      e.preventDefault();
      const er = $("#pe-err"), fail = m => { er.hidden = false; er.textContent = m; };
      if (rows.some(r => !(r.bruto > 0))) return fail("Informe o bruto de todas as parcelas (ou remova as que não valem).");
      if (rows.some(r => r.status === "nao_pago" && !(r.motivo || "").trim())) return fail("Informe o motivo das parcelas não pagas.");
      R.ler();
      if (rec.bruto > 0 && !rec.inicio) return fail("Escolha o mês de início da recorrência.");
      const parcelas = rows.map(r => ({mes: r.mes, bruto: r2(r.bruto), liquido: liq(r), pago: r.status === "pago", pagoEm: r.status === "pago" ? r.pagoEm || null : null, naNota: !!r.naNota, status: r.status, motivo: r.status === "nao_pago" ? r.motivo.trim() : "", cnpjId: r.cnpjId || null, tipo: "fechamento", comentario: (r.comentario || "").trim()}))
        .concat(R.parcelas()).sort((a, b) => a.mes.localeCompare(b.mes));
      if (await acao(() => api("PUT", `/vendas/${id}/parcelas`, {parcelas, recorrencia: R.meta()}), "Parcelas atualizadas", e.submitter)) dlgParcelas(id);
    };
  };
  draw();
}
// Observações da negociação (modal Parcelas): fechadas por padrão; "Ver" abre o texto e vira "Ocultar"
function alternaObs(btn) {
  const t = $("#obs-neg-t"), abrir = t.hidden;
  t.hidden = !abrir; btn.textContent = abrir ? "Ocultar" : "Ver"; btn.setAttribute("aria-expanded", abrir);
}
async function pagarTodas(vid, btn) {
  const v = DB.vendas.find(x => x.id === vid);
  if (await acao(async () => { for (const [i, pc] of v.parcelas.entries()) if (stOf(pc) === "pendente") await api("PATCH", `/parcelas/${vid}/${i}`, {status: "pago"}); }, "Parcelas marcadas como pagas", btn)) dlgParcelas(vid);
}

// Comentário por parcela (particularidades): ícone que abre o campo; fica aberto quando já tem texto
const btnComParc = (r, i) => { const tem = !!(r.comentario || "").trim();
  return `<button type="button" class="icon-btn com-btn ${tem ? "on" : ""}" data-com="${i}" title="${tem ? "Comentário: " + esc(r.comentario) : "Adicionar comentário"}" aria-label="Comentário da parcela ${i + 1}">${icon("message-square-text")}</button>`; };
const campoComParc = (r, i) => r.abreCom || (r.comentario || "").trim() ? `<input class="input rep-com" data-i="${i}" data-k="comentario" maxlength="500" value="${esc(r.comentario || "")}" placeholder="Comentário desta parcela (particularidades)" aria-label="Comentário da parcela ${i + 1}">` : "";
const OUTRO = "__outro__";
// Produtos dos parceiros (nomes da tabela de regras, sem percentuais), carregados uma vez: GET /api/produtos-parceiro
let PP = null;
async function carregaPP() { if (!PP) try { PP = await api("GET", "/produtos-parceiro"); } catch (e) { PP = {}; } return PP; }
// O nome do fornecedor no sistema e na tabela de regras nem sempre é igual ("Caixa Econômica Federal" × "Caixa",
// "Banco Bari" × "Bari (categoria Select)"): vale o nome igual (sem o que está entre parênteses); senão, a primeira palavra.
const PP_GERAIS = new Set(["banco", "seguros", "seguradora", "saude", "sa", "de", "do", "da", "e"]);
const ppChave = s => cmpNorm(s).replace(/\([^)]*\)/g, " ").split(/[^a-z0-9]+/).filter(w => w && !PP_GERAIS.has(w));
// Regras da tabela que são do fornecedor escolhido: nome igual (sem o que está entre parênteses) ou, senão, a primeira palavra
// Categorias em que a tabela de regras não tem produtos (a regra é uma só por fornecedor)
const CAT_SEM_PRODUTO = new Set(["seguros", "cambio"]);
function regrasDoFornecedor(regras, forn) {
  const a = ppChave(forn); if (!a.length) return [];
  const base = s => cmpNorm(s).replace(/\([^)]*\)/g, " ").replace(/\s+/g, " ").trim();
  const iguais = regras.filter(r => base(r.fornecedor) === base(forn));
  return iguais.length ? iguais : regras.filter(r => { const b = ppChave(r.fornecedor); return b.length && (b[0] === a[0] || b.join("") === a.join("")); });
}
// Categoria sem produtos na tabela (Ramos elementares, Câmbio): o fornecedor tem uma regra só, que vale para a venda
const temRegraUnica = (pid, forn) => !!(PP && pid && forn && regrasDoFornecedor((PP._regraUnica?.[pid] || []).map(f => ({fornecedor: f})), forn).length);
function produtosDoParceiro(pid, forn) {
  if (!PP || !pid || !forn) return [];
  const regras = PP[pid] || [], a = ppChave(forn); if (!a.length) return [];
  const base = s => cmpNorm(s).replace(/\([^)]*\)/g, " ").replace(/\s+/g, " ").trim();
  let doForn = regras.filter(r => base(r.fornecedor) === base(forn));
  if (!doForn.length) doForn = regras.filter(r => { const b = ppChave(r.fornecedor); return b.length && (b[0] === a[0] || b.join("") === a.join("")); });
  const varios = new Set(doForn.map(r => r.fornecedor)).size > 1;
  return [...new Set(doForn.map(r => frase(r.produto) + (varios && base(r.fornecedor) !== base(forn) ? ` (${r.fornecedor})` : "")))];
}
/* ---- Recorrência (vitalício): bloco usado no formulário da venda e na edição das parcelas ---- */
// Bruto mensal digitado direto ou calculado: valor-base mensal × % (quando os dois estão preenchidos)
function recDe(v) {
  const ant = v ? v.parcelas.filter(p => p.tipo === "recorrencia").sort((a, b) => a.mes.localeCompare(b.mes)) : [];
  return {ant, rec: {bruto: ant[0]?.bruto || 0, inicio: ant[0]?.mes || "", meses: ant.length || 12, base: v?.recBase || 0, pct: v?.recPct || 0, comentario: ant[0]?.comentario || ""}};
}
const blocoRec = rec => `<div class="rep-box">
      <div class="rep-head"><div class="overline" style="color:var(--roxo-escuro)">Comissão de recorrência</div><h3>Valor fixo todo mês</h3><div class="muted" style="font-size:13px">O bruto mensal cai todo mês, a partir do mês de início, pelo número de meses escolhido. Se o parceiro paga um % sobre um valor (mensalidade, prêmio), informe o valor-base e o %, e o bruto mensal é calculado. Deixe em branco se não houver recorrência.</div></div>
      <div class="rec-grid rec-grid-pct">
        <div class="field"><label for="v-rec-b">Valor-base mensal <span class="muted" style="font-weight:400">(opcional)</span></label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="v-rec-b" inputmode="decimal" data-mask="dinheiro" value="${rec.base ? fmtIn(rec.base) : ""}" placeholder="0,00"></div></div>
        <div class="field"><label for="v-rec-p">% sobre o valor-base</label><div class="input-affix"><input class="input num" id="v-rec-p" inputmode="decimal" data-mask="pct" value="${rec.pct ? String(rec.pct).replace(".", ",") : ""}" placeholder="0,00"><span class="suf">%</span></div></div>
        <div class="field"><label for="v-rec-v">Bruto mensal</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="v-rec-v" inputmode="decimal" data-mask="dinheiro" value="${rec.bruto ? fmtIn(rec.bruto) : ""}" placeholder="0,00"></div><span class="help" id="v-rec-vh"></span></div>
        <div class="field"><label for="v-rec-i">A partir de</label><select class="select" id="v-rec-i"><option value="">Selecione o mês</option>${(OPC_MESES.includes(rec.inicio) || !rec.inicio ? OPC_MESES : [rec.inicio, ...OPC_MESES].sort()).map(m => `<option value="${m}" ${rec.inicio===m?"selected":""}>${mesMedio(m)}</option>`).join("")}</select></div>
        <div class="field"><label for="v-rec-n">Por quantos meses</label><input class="input num" id="v-rec-n" type="number" min="1" max="120" step="1" value="${rec.meses}"></div>
      </div>
      <div class="field" style="margin-bottom:8px"><label for="v-rec-c">Comentário da recorrência <span class="muted" style="font-weight:400">(opcional)</span></label><input class="input" id="v-rec-c" maxlength="500" placeholder="Particularidades desta recorrência" value="${esc(rec.comentario || "")}"></div>
      <div class="rep-calc" id="v-rec-calc" style="padding-left:0"></div>
      <div class="rep-sum" id="v-rec-sum"></div>
    </div>`;
// Liga o bloco: lê os campos, recalcula o bruto pelo % e gera as parcelas (mantendo pago, na nota e motivo dos meses que já existiam)
function ligaRec(rec, recAnt, imposto, pct, mp) {
  const estado = new Map(recAnt.map(p => [p.mes, p]));
  const calcula = () => rec.base > 0 && rec.pct > 0;
  const ler = () => {
    rec.base = parseBR($("#v-rec-b").value); rec.pct = Math.min(100, parseBR($("#v-rec-p").value));
    if (calcula()) { rec.bruto = r2(rec.base * rec.pct / 100); $("#v-rec-v").value = fmtIn(rec.bruto); }
    else rec.bruto = parseBR($("#v-rec-v").value);
    $("#v-rec-v").readOnly = calcula();
    $("#v-rec-vh").textContent = calcula() ? `${brl(rec.base)} × ${pctf(rec.pct)}` : "";
    rec.inicio = $("#v-rec-i").value; rec.meses = Math.max(1, Math.min(120, parseInt($("#v-rec-n").value, 10) || 0)); rec.comentario = $("#v-rec-c").value;
  };
  const parcelas = () => {
    if (!(rec.bruto > 0) || !rec.inicio) return [];
    const liq = r2(rec.bruto * (1 - imposto()/100));
    return Array.from({length: rec.meses}, (_, i) => { const mes = addM(rec.inicio, i), a = estado.get(mes);
      return {mes, bruto: r2(rec.bruto), liquido: liq, pago: !!a?.pago, pagoEm: a?.pagoEm || null, naNota: !!a?.naNota, status: a ? stOf(a) : "pendente", motivo: a?.motivo || "", cnpjId: a?.cnpjId || null, tipo: "recorrencia", comentario: (rec.comentario || "").trim()}; });
  };
  const meta = () => calcula() && parcelas().length ? {base: rec.base, pct: rec.pct} : null;
  const upd = () => {
    ler();
    const ps = parcelas(), d = divide(ps[0]?.liquido || 0, pct(), mp()), ds = ps.map(p => divide(p.liquido, pct(), mp()));
    $("#v-rec-calc").innerHTML = ps.length ? `<span>Por mês: Líquido <b class="num">${brl(ps[0].liquido)}</b></span><span>Royalties <b class="num">${brl(d.roy)}</b></span><span>Comissão <b class="num">${brl(d.rep)}</b></span><span>${ps.length} ${ps.length === 1 ? "mês" : "meses"}: de ${mesCurto(ps[0].mes)} a ${mesCurto(ps[ps.length-1].mes)}</span>`
      : (rec.bruto > 0 && !rec.inicio ? `<span style="color:var(--danger-ink)">Escolha o mês de início.</span>` : `<span>Sem recorrência nesta venda.</span>`);
    $("#v-rec-sum").innerHTML = ps.length ? `<div>Bruto<b class="num">${brl(sum(ps,p=>p.bruto))}</b></div><div>Líquido<b class="num">${brl(sum(ps,p=>p.liquido))}</b></div><div>Royalties<b class="num">${brl(sum(ds,x=>x.roy))}</b></div><div>Comissão<b class="num">${brl(sum(ds,x=>x.rep))}</b></div>` : "";
    $("#v-rec-sum").hidden = !ps.length;
  };
  ["v-rec-b","v-rec-p","v-rec-v","v-rec-i","v-rec-n","v-rec-c"].forEach(id => { $("#"+id).addEventListener("input", upd); $("#"+id).addEventListener("change", upd); });
  return {ler, parcelas, meta, upd};
}
// Marca em vermelho os campos pendentes (ids) e leva a tela até o primeiro; a marca sai quando o campo é preenchido
function marcaInvalidos(form, ids) {
  form.querySelectorAll(".invalido").forEach(el => el.classList.remove("invalido"));
  const els = ids.map(id => document.getElementById(id)).filter(Boolean);
  els.forEach(el => el.classList.add("invalido"));
  if (els[0]) { els[0].scrollIntoView({block: "center", behavior: "smooth"}); els[0].focus({preventScroll: true}); }
}
// pre (opcional, só em venda nova): {franquiaId, produtoId, fornecedor, cliente, data, arquivo, parcelas:[{mes,bruto}], rec:{bruto,inicio,meses}, obs}
function dlgVenda(fixFranquia, editId, pre = null) {
  const ed = editId ? DB.vendas.find(v => v.id === editId) : null;
  if (ed) pre = null;
  const impPre = pre ? (prodById(pre.produtoId)?.imposto ?? 21) : 21;
  const ativas = DB.franquias.filter(f => f.ativa || (ed && f.id === ed.franquiaId));
  const rows = ed ? ed.parcelas.filter(p => p.tipo !== "recorrencia").map(p => ({...p, liqManual:true}))
    : pre && pre.parcelas ? pre.parcelas.map(p => ({mes:p.mes, bruto:r2(p.bruto), liquido:r2(p.bruto * (1 - impPre/100)), pago:false, pagoEm:null})) : [];
  // Recorrência: um valor bruto que cai todo mês, por N meses a partir do mês de início
  const {ant: recAnt, rec: recEd} = recDe(ed);
  const rec = pre && pre.rec ? {base: 0, pct: 0, comentario: "", ...pre.rec} : recEd;
  let arquivo = ed ? ed.apolice : pre ? pre.arquivo || null : null, regra = ed ? ed.regra || null : null;
  const fSel = ed ? ed.franquiaId : pre ? pre.franquiaId : fixFranquia;
  const ob = '<span class="obrig" aria-hidden="true">*</span>';
  openDialog(`${dlgHead(ed ? "Editar venda" : "Nova venda", "Campos com * são obrigatórios. Royalties e comissão são calculados sozinhos.")}
  <form id="f-venda" novalidate>
    <div class="grid2">
      <div class="field"><label for="v-f">Unidade ${ob}</label><select class="select" id="v-f" required><option value="">Selecione a unidade</option>${ativas.map(f => `<option value="${f.id}" ${fSel===f.id?"selected":""}>${esc(f.codigo)} · ${esc(nomeUni(f))}</option>`).join("")}</select></div>
      <div class="field"><label for="v-p">Categoria ${ob}</label><select class="select" id="v-p" required><option value="">Selecione a categoria</option>${DB.produtos.map(p => `<option value="${p.id}" ${(ed ? ed.produtoId : pre?.produtoId)===p.id?"selected":""}>${esc(p.nome)}</option>`).join("")}</select></div>
    </div>
    <div class="grid2">
      <div class="field"><label for="v-forn">Fornecedor <span id="v-forn-ob">${ob}</span></label><select class="select" id="v-forn"></select><input class="input" id="v-forn-o" placeholder="Escreva o nome do fornecedor" maxlength="120" style="margin-top:8px" hidden><span class="help" id="v-forn-h"></span></div>
      <div class="field"><label for="v-pp">Produto <span class="muted" style="font-weight:400">(opcional)</span></label><select class="select" id="v-pp"></select><input class="input" id="v-pp-o" placeholder="Escreva o nome do produto" maxlength="160" style="margin-top:8px" hidden><span class="help">Os produtos do fornecedor na categoria, como na tela Comissões.</span></div>
    </div>
    <div class="grid2">
      <div class="field"><label for="v-data">Data da venda ${ob}</label><input class="input" id="v-data" type="date" value="${ed ? ed.data : pre?.data || ""}" required></div>
      <div class="field"><label for="v-cli">Cliente ${ob}</label><input class="input" id="v-cli" placeholder="Nome do cliente" value="${esc(ed?.cliente || pre?.cliente || "")}" required><span class="help">Aparece no relatório enviado ao franqueado.</span></div>
    </div>
    <div class="grid2">
      <div class="field"><label for="v-bx" class="lbl-acao"><span>Link do card no Bitrix <span id="v-bx-ob">${ob}</span></span><a id="v-bx-abrir" class="lbl-link" href="#" target="_blank" rel="noopener" title="Abrir o card do Bitrix em uma nova aba">${icon("external-link")}Abrir</a></label><input class="input" id="v-bx" type="url" placeholder="https://…bitrix24.com.br/crm/deal/details/…" value="${esc(ed?.bitrix || "")}" required><span class="help" id="v-bx-h"></span></div>
      <div class="field"><label for="v-nap">Número da apólice/contrato <span class="muted" style="font-weight:400">(opcional)</span></label><input class="input num" id="v-nap" maxlength="40" placeholder="Ex.: 0123456789" value="${esc(ed?.numeroApolice || "")}"></div>
    </div>
    <div class="field"><label for="v-cnpj">CNPJ para a nota fiscal</label><select class="select" id="v-cnpj"></select><span class="help" id="v-cnpj-h"></span></div>
    <div class="field"><label for="v-obs">Observações da negociação</label><textarea class="input textarea" id="v-obs" rows="3" maxlength="2000" placeholder="Condições combinadas, detalhes do cliente…">${esc(ed?.observacoes || pre?.obs || "")}</textarea></div>
    <div class="field"><label>Regra de pagamento (IA) <span class="muted" style="font-weight:400">(opcional)</span></label><label class="drop" id="v-rg-drop" for="v-rg"></label><input id="v-rg" type="file" accept=".pdf,image/*" hidden></div>
    <div class="field"><label>Apólice <span class="muted" style="font-weight:400">(opcional)</span></label><label class="drop" id="v-drop" for="v-ap"></label><input id="v-ap" type="file" accept=".pdf,image/*" hidden></div>
    <div class="muted" style="font-size:13px;margin:0 2px 10px" id="v-regra"></div>
    <div class="rep-box">
      <div class="rep-head"><div class="overline" style="color:var(--roxo-escuro)">Comissão de fechamento</div><h3>Pagamento de comissão mês a mês</h3><div class="muted" style="font-size:13px">Um valor por mês, que você lança à mão.</div></div>
      ${AVISO_MES_PARC()}
      <div class="rep-cols c4c"><span></span><span>Mês</span><span>Bruto</span><span></span><span></span></div>
      <div id="v-rep"></div>
      <div class="rep-sum" id="v-sum"></div>
    </div>
    ${blocoRec(rec)}
    <div class="err" id="v-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">${icon("check")}${ed ? "Salvar alterações" : "Cadastrar venda"}</button></div>
  </form>`, "wide2");
  dropArquivo($("#v-drop"), $("#v-ap"), () => arquivo, a => arquivo = a, true);
  dropArquivo($("#v-rg-drop"), $("#v-rg"), () => regra, a => regra = a, true);
  const box = $("#v-rep");
  const imposto = () => prodById($("#v-p").value)?.imposto ?? 21;
  // a comissão vem da unidade; ao editar, vale a que ficou gravada na venda
  const pctAtual = () => ed && $("#v-f").value === ed.franquiaId ? ed.pct : (franqById($("#v-f").value)?.comissao ?? 65);
  const mpAtual = () => masterPctDe(DB, $("#v-f").value);
  const calcTxt = r => { const d = divide(r.liquido || 0, pctAtual(), mpAtual()); return `<span>Líquido <b class="num">${brl(r.liquido || 0)}</b></span><span>Royalties <b class="num">${brl(d.roy)}</b></span><span>Comissão <b class="num">${brl(d.rep)}</b></span>`; };
  const draw = () => {
    box.innerHTML = (rows.length ? rows.map((r,i) => `<div class="rep-item"><div class="rep-row c4c">
        <span class="rep-n num">${i+1}</span>
        <select class="select sel-mes" data-i="${i}" data-k="mes" aria-label="Mês ${i+1}">${(OPC_MESES.includes(r.mes) ? OPC_MESES : [r.mes, ...OPC_MESES].sort()).map(m => `<option value="${m}" ${r.mes===m?"selected":""}>${mesMedio(m)}</option>`).join("")}</select>
        <div class="input-affix"><span class="pre">R$</span><input class="input num" data-i="${i}" data-k="bruto" inputmode="decimal" data-mask="dinheiro" value="${r.bruto ? fmtIn(r.bruto) : ""}" placeholder="Bruto" aria-label="Bruto ${i+1}"></div>
        ${btnComParc(r, i)}
        <button type="button" class="icon-btn del" data-del="${i}" aria-label="Remover este mês">${icon("trash-2")}</button>
      </div>${campoComParc(r, i)}<div class="rep-calc" data-calc="${i}"></div></div>`).join("") : `<div class="muted" style="font-size:14px;padding:2px 0 10px">Nenhum mês adicionado ainda.</div>`)
      + `<button type="button" class="btn btn-ghost btn-s" data-add>${icon("plus")}Adicionar mês</button>`;
  };
  const upd = () => {
    const f = franqById($("#v-f").value), p = prodById($("#v-p").value);
    $("#v-regra").textContent = `Bruto é o que o fornecedor paga. O líquido é o bruto menos ${pctf(imposto())} de imposto${p ? " (" + p.nome + ")" : ""}. Comissão ${f ? "da unidade: " + pctf(pctAtual()) + (mpAtual() ? " · master: " + pctf(mpAtual()) + " dos royalties" : "") : "definida no cadastro da unidade"}.`;
    rows.forEach((r,i) => { const el = box.querySelector(`[data-calc="${i}"]`); if (el) el.innerHTML = (stOf(r) === "pago" ? `<span class="badge b-ok">${icon("circle-check")}Paga</span>` : stOf(r) === "nao_pago" ? `<span class="badge b-off">Não paga</span>` : "") + calcTxt(r); });
    const ok = rows.filter(r => r.liquido > 0), ds = ok.map(r => divide(r.liquido, pctAtual(), mpAtual()));
    $("#v-sum").innerHTML = `<div>Bruto<b class="num">${brl(sum(ok,r=>r.bruto))}</b></div><div>Líquido<b class="num">${brl(sum(ok,r=>r.liquido))}</b></div><div>Royalties<b class="num">${brl(sum(ds,d=>d.roy))}</b></div><div>Comissão<b class="num">${brl(sum(ds,d=>d.rep))}</b></div>`;
    updRec();
  };
  const R = ligaRec(rec, recAnt, imposto, pctAtual, mpAtual), updRec = R.upd, lerRec = R.ler, parcelasRec = R.parcelas;
  box.addEventListener("input", e => {
    const i = e.target.dataset.i; if (i == null) return;
    const k = e.target.dataset.k, r = rows[+i];
    if (k === "bruto") { r.bruto = parseBR(e.target.value); r.liquido = r2(r.bruto * (1 - imposto()/100)); }
    else if (k === "mes") { r.mes = e.target.value; rows.sort((x, y) => x.mes.localeCompare(y.mes)); draw(); }
    else r[k] = e.target.value;
    upd();
  });
  box.addEventListener("click", e => {
    const add = e.target.closest("[data-add]"), del = e.target.closest("[data-del]");
    if (add) {
      const last = rows[rows.length-1];
      rows.push({mes: last ? addM(last.mes, 1) : MES_ATUAL, bruto: last ? last.bruto : 0, liquido: last ? last.liquido : 0, liqManual: last ? last.liqManual : false, pago:false, pagoEm:null});
      draw(); upd(); const ins = box.querySelectorAll('input[data-k="bruto"]'); ins[ins.length-1]?.focus();
    }
    if (del) { rows.splice(+del.dataset.del, 1); draw(); upd(); }
    const com = e.target.closest("[data-com]");
    if (com) { const r = rows[+com.dataset.com]; r.abreCom = !r.abreCom || !!(r.comentario || "").trim(); draw(); upd(); box.querySelector(`[data-k="comentario"][data-i="${com.dataset.com}"]`)?.focus(); }
  });
  $("#v-f").addEventListener("change", upd);
  $("#f-venda").addEventListener("input", e => { $("#v-err").hidden = true; e.target.classList?.remove("invalido"); });
  $("#f-venda").addEventListener("change", e => { if (e.target.value) e.target.classList?.remove("invalido"); });
  // fornecedor: só depois do produto, e só os ligados a ele (em Configurações → Fornecedores)
  const fornecedores = () => {
    const pid = $("#v-p").value, sel = $("#v-forn");
    let atual = sel.value || (ed && ed.produtoId === pid ? ed.fornecedor : pre && pre.produtoId === pid && pre.fornecedor ? pre.fornecedor : "");
    if (atual && atual !== OUTRO && !fornecedoresDe(pid).some(f => f.nome === atual) && !(ed && ed.fornecedor === atual)) { $("#v-forn-o").value = atual; atual = OUTRO; }
    const lista = fornecedoresDe(pid).map(f => f.nome);
    if (ed && ed.produtoId === pid && ed.fornecedor && !lista.includes(ed.fornecedor)) lista.unshift(ed.fornecedor);
    const vazio = !pid ? "Escolha a categoria primeiro" : lista.length ? "Selecione o fornecedor" : "Nenhum fornecedor cadastrado para esta categoria";
    const outro = atual === OUTRO;
    sel.innerHTML = `<option value="">${vazio}</option>` + lista.map(n => `<option value="${esc(n)}" ${n === atual ? "selected" : ""}>${esc(n)}</option>`).join("") + (pid ? `<option value="${OUTRO}" ${outro ? "selected" : ""}>Outros</option>` : "");
    sel.disabled = !pid;
    $("#v-forn-ob").hidden = !!pid && !lista.length;
    $("#v-forn-o").hidden = sel.value !== OUTRO;
    $("#v-forn-h").textContent = pid && !lista.length && sel.value !== OUTRO ? "Nenhum fornecedor cadastrado para esta categoria: escolha \"Outros\" para escrever o nome." : "";
  };
  $("#v-forn").addEventListener("change", () => { const o = $("#v-forn").value === OUTRO; $("#v-forn-o").hidden = !o; if (o) $("#v-forn-o").focus(); fornecedores(); });
  // Produto do parceiro: depende da categoria e do fornecedor (lista da tabela de regras, como na tela Comissões)
  let ppIni = ed?.produtoParceiro || "";
  const produtosParc = (limpa) => {
    const sel = $("#v-pp"); if (!sel) return;
    const pid = $("#v-p").value, fv = $("#v-forn").value, forn = fv === OUTRO ? $("#v-forn-o").value.trim() : fv;
    const opts = produtosDoParceiro(pid, forn);
    let atual = limpa && sel.value !== OUTRO ? "" : sel.value || ppIni;
    if (PP && ppIni) ppIni = "";
    if (atual && atual !== OUTRO && !opts.includes(atual)) { $("#v-pp-o").value = atual; atual = OUTRO; }
    const vazio = !pid ? "Escolha a categoria primeiro" : !forn ? "Escolha o fornecedor primeiro" : !PP ? "Carregando os produtos…" : opts.length ? "Selecione o produto" : temRegraUnica(pid, forn) ? "Sem produto nesta categoria: vale a regra do fornecedor" : "Nenhum produto na tabela para este fornecedor";
    sel.innerHTML = `<option value="">${vazio}</option>` + opts.map(n => `<option value="${esc(n)}" ${n === atual ? "selected" : ""}>${esc(n)}</option>`).join("") + (pid && forn ? `<option value="${OUTRO}" ${atual === OUTRO ? "selected" : ""}>Outros</option>` : "");
    sel.disabled = !pid || !forn;
    $("#v-pp-o").hidden = sel.value !== OUTRO;
  };
  $("#v-p").addEventListener("change", () => produtosParc(true));
  $("#v-forn").addEventListener("change", () => produtosParc(true));
  $("#v-forn-o").addEventListener("input", () => produtosParc(true));
  $("#v-pp").addEventListener("change", () => { const o = $("#v-pp").value === OUTRO; $("#v-pp-o").hidden = !o; if (o) $("#v-pp-o").focus(); });
  carregaPP().then(() => produtosParc(false));
  // Câmbio não tem card no Bitrix: o campo fica vazio e bloqueado
  // botão "Abrir" ao lado do rótulo: abre o link digitado em nova aba (só com link válido)
  const linkBitrix = () => { const a = $("#v-bx-abrir"), v = $("#v-bx").value.trim(), ok = !$("#v-bx").disabled && /^https?:\/\/\S+$/i.test(v); a.href = ok ? v : "#"; a.classList.toggle("off", !ok); a.setAttribute("aria-disabled", !ok); };
  $("#v-bx-abrir").addEventListener("click", e => { if ($("#v-bx-abrir").classList.contains("off")) e.preventDefault(); });
  $("#v-bx").addEventListener("input", linkBitrix);
  const ajustaBitrix = () => { const sem = $("#v-p").value === "cambio", bx = $("#v-bx"); bx.disabled = sem; if (sem) bx.value = ""; bx.placeholder = sem ? "Câmbio não tem card no Bitrix" : "https://…bitrix24.com.br/crm/deal/details/…"; $("#v-bx-ob").hidden = sem; $("#v-bx-abrir").hidden = sem; linkBitrix(); };
  ajustaBitrix();
  // CNPJ da nota: vazio = o CNPJ padrão da categoria (Configurações → Categorias); escolher um CNPJ vale só para esta venda
  const cnpjOpts = () => {
    const sel = $("#v-cnpj"), p = prodById($("#v-p").value), atual = sel.options.length ? sel.value : ed?.cnpjId || "", pad = p && cnpjById(p.cnpjId);
    sel.disabled = !!p?.semNota;
    if (p?.semNota) { sel.innerHTML = `<option value="">${esc(p.nome)} não emite nota fiscal</option>`; $("#v-cnpj-h").textContent = "Esta categoria não entra na solicitação de nota ao franqueado."; return; }
    sel.innerHTML = `<option value="">${pad ? "Padrão da categoria: " + esc(cnpjLabel(pad)) : p ? "Categoria sem CNPJ padrão: selecione" : "Escolha a categoria primeiro"}</option>` + (DB.config.cnpjs || []).map(c => `<option value="${esc(c.id)}" ${atual === c.id ? "selected" : ""}>${esc(cnpjLabel(c))}</option>`).join("");
    $("#v-cnpj-h").textContent = pad ? "Vem da categoria. Troque só se a nota desta venda for para outro CNPJ." : "O franqueado emite a nota de faturamento desta venda para este CNPJ. O padrão de cada categoria fica em Configurações → Categorias.";
  };
  cnpjOpts();
  $("#v-p").addEventListener("change", () => { rows.forEach(r => { if (r.bruto) r.liquido = r2(r.bruto * (1 - imposto()/100)); }); fornecedores(); ajustaBitrix(); cnpjOpts(); draw(); upd(); });
  fornecedores(); draw(); upd();
  $("#f-venda").onsubmit = async e => {
    e.preventDefault();
    // campos com problema ficam em vermelho; a tela vai até o primeiro deles
    const er = $("#v-err"), fail = (m, ids = []) => { er.hidden = false; er.textContent = m; marcaInvalidos($("#f-venda"), ids); if (!ids.length) er.scrollIntoView({block:"nearest"}); };
    if ($("#v-forn").value === OUTRO && !$("#v-forn-o").value.trim()) return fail("Escreva o nome do fornecedor.", ["v-forn-o"]);
    const faltam = [["v-f","unidade"],["v-p","produto"],["v-forn","fornecedor"],["v-data","data da venda"],["v-cli","cliente"],["v-bx","link do Bitrix"]].filter(([id]) => !$("#"+id).disabled && !$("#"+id).value.trim());
    if (faltam.length) return fail("Preencha: " + faltam.map(([,n]) => n).join(", ") + ".", faltam.map(([id]) => id));
    if (!$("#v-bx").disabled && !/^https?:\/\//i.test($("#v-bx").value.trim())) return fail("O link do Bitrix precisa começar com https://", ["v-bx"]);
    lerRec();
    if (rec.bruto > 0 && !rec.inicio) return fail("Escolha o mês de início da recorrência.", ["v-rec-i"]);
    const ok = rows.filter(r => r.liquido > 0).sort((a,b) => a.mes.localeCompare(b.mes));
    const parcelas = ok.map(r => ({mes:r.mes, bruto:r2(r.bruto), liquido:r2(r.liquido), pago:!!r.pago, pagoEm:r.pagoEm || null, naNota:!!r.naNota, status: stOf(r), motivo: r.motivo || "", cnpjId: r.cnpjId || null, tipo:"fechamento", comentario: (r.comentario || "").trim()})).concat(parcelasRec()).sort((a,b) => a.mes.localeCompare(b.mes));
    er.hidden = true;
    await acao(async () => {
      const apoliceId = await enviaArquivo(arquivo), regraId = await enviaArquivo(regra);
      const dados = {franquiaId:$("#v-f").value, produtoId:$("#v-p").value, fornecedor: $("#v-forn").value === OUTRO ? $("#v-forn-o").value.trim() : $("#v-forn").value.trim(), fornecedorOutro: $("#v-forn").value === OUTRO, valor: ed ? ed.valor : 0, data:$("#v-data").value, cliente:$("#v-cli").value.trim(), bitrix:$("#v-bx").value.trim(), numeroApolice:$("#v-nap").value.trim(), produtoParceiro: $("#v-pp").value === OUTRO ? $("#v-pp-o").value.trim() : $("#v-pp").value, cnpjId: $("#v-cnpj").disabled ? null : $("#v-cnpj").value || null, observacoes:$("#v-obs").value.trim(), regraId, apoliceId, parcelas, recorrencia: R.meta()};
      ed ? await api("PUT", "/vendas/" + ed.id, dados) : await api("POST", "/vendas", dados);
      closeDialog();
    }, ed ? "Venda atualizada" : "Venda cadastrada", e.submitter);
  };
}
function dlgExcluirVenda(id) {
  confirmar("Excluir venda?", "As parcelas dela também serão apagadas, inclusive as já marcadas como pagas.", "Excluir",
    btn => acao(async () => { await api("DELETE", "/vendas/" + id); closeDialog(); }, "Venda excluída", btn));
}

/* ---- Comissões (guia, só administrador) ---- */
// Para quem vai vender: escolha o produto e o fornecedor e veja quanto paga, como paga e se tem recorrência.
// Regras e guia vêm de GET /api/regras-comissao (confidencial, só administrador), a mesma tabela usada pelo simulador.
const COM_CATS = ["consorcio", "re", "cambio", "saude", "vida", "credito", "previdencia"];
const COM_ESTORNO = {consorcio: "Consórcio", vida: "Vida", previdencia: "Previdência"};
let COM = {cat: "consorcio", forn: ""};
const pctFr = f => pctf(r2(f * 10000) / 100); // fração → "2,3%"
const frase = s => titulo(s).replace(/\br\$/g, "R$");
// "1ª: 1,13% · 2ª a 11ª: 0,13%" (junta parcelas seguidas com o mesmo %)
function faixasParcelas(ps, nome = "parcela", plural = nome + "s") {
  // junta pelo % já arredondado (0,2091% e 0,209% aparecem iguais)
  const g = []; ps.forEach((v, i) => { const u = g[g.length - 1]; if (u && pctFr(u.v) === pctFr(v)) u.ate = i; else g.push({v, de: i, ate: i}); });
  return g.filter(x => x.v > 0).map(x => `${x.de === x.ate ? `${x.de + 1}ª ${nome}` : `${x.de + 1}ª a ${x.ate + 1}ª ${plural}`}: ${pctFr(x.v)}`).join(" · ");
}
// Texto simples de cada regra: quanto paga, como paga e se é recorrente
function resumoRegra(cat, r) {
  if (r.manual) return {regra: "Regra especial", como: "Os percentuais não estão na tabela: confira a observação ou fale com o parceiro.", rec: "—"};
  if (cat === "consorcio") { const tot = r.parcelas.reduce((a, x) => a + x, 0), n = r.parcelas.filter(x => x > 0).length;
    return {regra: `${pctFr(tot)} da carta no total`, como: faixasParcelas(r.parcelas), rec: `Parcelada em ${n} parcela${n === 1 ? "" : "s"}`}; }
  if (cat === "saude") { const ps = r.parcelas || [], n = ps.length, todas100 = ps.every(x => x === 1);
    const ini = n ? (todas100 ? `100% das ${n === 1 ? "1ª parcela" : n + " primeiras parcelas"}` : faixasParcelas(ps)) : "";
    return {regra: [ini, r.vitalicio ? `${pctFr(r.vitalicio)} de cada parcela depois` : ""].filter(Boolean).join(" + ") || "—", como: "Sobre o valor líquido da mensalidade", rec: r.vitalicio ? "Sim, vitalícia" : "Não"}; }
  if (cat === "vida") { const vit = (r.anos || []).some(a => a > 0);
    return {regra: r.texto ? frase(r.texto) : `${pctFr(r.mes1)} na 1ª parcela`, como: r.anual ? "Apólice com pagamento anual" : "Sobre o prêmio pago pelo cliente", rec: vit ? `Sim: até ${pctFr(Math.max(...r.anos))} de cada parcela a partir do 2º ano` : "Não"}; }
  if (cat === "previdencia") { const ap = isNaN(Number(r.aporte)) ? frase(r.aporte || "") : pctFr(Number(r.aporte));
    return {regra: faixasParcelas(r.parcelas, "contribuição", "contribuições"), como: ap ? `Sobre aportes: ${ap}` : "", rec: "Não"}; }
  if (cat === "credito") return {regra: r.pctTexto ? frase(r.pctTexto) : `${pctFr(r.pct)} do valor financiado`, como: !r.intermediario || /direto/i.test(r.intermediario) ? "Direto com o parceiro" : `Por intermediador: ${frase(r.intermediario)}`, rec: "Não, pagamento único"};
  if (cat === "cambio") return {regra: `${pctFr(r.repasse)} do spread`, como: `Ex.: spread de ${pctFr(r.spread)} = ${pctFr(r.repasse * r.spread)} do volume operado`, rec: "Não, por operação"};
  if (cat === "re") return {regra: `${pctFr(r.comissaoMin)} a ${pctFr(r.comissaoMax)} do prêmio`, como: `Escolhida na cotação; a plataforma repassa ${pctFr(r.repasse)}${r.tributacao ? ` depois de ${pctFr(r.tributacao)} de tributos` : ""}`, rec: "Depende: única, parcelada ou esgotamento"};
  return {regra: "—", como: "", rec: "—"};
}
// Comportamento padrão do fornecedor na categoria: o que é mais comum entre as regras dele (e a faixa, quando dá para medir)
function padraoFornecedor(cat, C, forn, regras) {
  const rs = regras.map(r => resumoRegra(cat, r)), moda = k => { const c = {}; rs.forEach(x => { if (x[k]) c[x[k]] = (c[x[k]] || 0) + 1; }); const top = Object.entries(c).sort((a, b) => b[1] - a[1])[0]; return top ? {v: top[0], n: top[1]} : null; };
  const reg = moda("regra"), como = moda("como"), rec = moda("rec"), N = rs.length;
  const nums = cat === "consorcio" ? regras.filter(r => !r.manual).map(r => r.parcelas.reduce((a, x) => a + x, 0)) : cat === "credito" ? regras.filter(r => r.pct).map(r => r.pct) : cat === "saude" ? regras.filter(r => !r.manual && r.vitalicio > 0).map(r => r.vitalicio) : [];
  const parc = cat === "consorcio" ? regras.filter(r => !r.manual).map(r => r.parcelas.filter(x => x > 0).length) : [];
  const faixa = (a, f) => { if (!a.length) return ""; const mi = Math.min(...a), ma = Math.max(...a); return pctFr(mi) === pctFr(ma) ? f(mi) : `${f(mi)} a ${f(ma)}`; };
  const linhas = [];
  if (cat === "consorcio" && nums.length) linhas.push(["Comissão", `${faixa(nums, pctFr)} da carta no total`], ["Parcelas", `${Math.min(...parc) === Math.max(...parc) ? Math.min(...parc) : Math.min(...parc) + " a " + Math.max(...parc)} parcelas`]);
  else if (cat === "credito" && nums.length) linhas.push(["Comissão", `${faixa(nums, pctFr)} do valor financiado`]);
  else if (cat === "saude" && nums.length) linhas.push(["Depois do agenciamento", `${faixa(nums, pctFr)} de cada parcela`]);
  const vale = x => x && (N === 1 || x.n * 2 > N); // maioria das regras
  if (vale(reg)) linhas.push([linhas.length ? "Regra mais comum" : "Comissão", reg.v + (N > 1 ? ` (${reg.n === N ? "todas as" : reg.n + " de"} ${N} regras)` : "")]);
  else if (!linhas.length) linhas.push(["Comissão", `Varia conforme o produto (${N} regras): veja abaixo`]);
  if (vale(como) && cat !== "saude" && cat !== "vida") linhas.push(["Como paga", como.v]);
  if (cat === "consorcio") linhas.push(["Recorrência", "Parcelada: paga nas parcelas do cliente, não é vitalícia"]);
  else if (vale(rec)) linhas.push(["Recorrência", rec.v + (N > 1 && rec.n < N ? ` (${rec.n} de ${N} regras)` : "")]);
  else if (rec) { const com = rs.filter(x => /^sim/i.test(x.rec)).length; linhas.push(["Recorrência", com ? `${com} de ${N} regras com recorrência` : "Varia conforme o produto"]); }
  return `<div class="com-padrao"><div class="com-padrao-t"><b>${esc(forn)}</b><span>Comportamento padrão em ${esc(C.nome.toLowerCase())}</span></div>
    <div class="com-padrao-l">${linhas.map(([k, v]) => `<div><small>${esc(k)}</small><p>${esc(v)}</p></div>`).join("")}</div></div>`;
}
// Quadro "Fornecedores de <categoria>": um cartão por fornecedor com logo, nome e a comissão das regras dele
// (mínima, média e máxima). Cada categoria mede a comissão de um jeito (COM_MEDIDA); regras especiais ficam fora das contas.
const somaParcelas = r => (r.parcelas || []).reduce((a, x) => a + x, 0);
const COM_MEDIDA = {
  consorcio: {val: somaParcelas, sub: "% da carta, somando as parcelas", col: "Comissão total", nota: "Percentual total sobre o valor da carta, antes dos impostos (faturamento bruto)."},
  re: {sub: "% do prêmio, escolhida na cotação; e quanto a plataforma repassa", col: "Comissão", nota: "A comissão é escolhida na cotação, dentro da faixa do fornecedor; a plataforma repassa o percentual indicado."},
  cambio: {val: r => r.repasse, sub: "% do spread repassado", col: "Comissão", nota: "Percentual do spread da operação que é repassado."},
  saude: {val: somaParcelas, sub: "agenciamento: % da mensalidade, somando as parcelas iniciais; 100% é uma mensalidade", col: "Comissão", nota: "Agenciamento sobre a mensalidade nas primeiras parcelas e, quando houver, o vitalício de cada parcela depois."},
  vida: {val: r => r.mes1, sub: "% da 1ª parcela do prêmio", col: "Comissão", nota: "Percentual sobre o prêmio pago pelo cliente."},
  credito: {val: r => r.pct, sub: "% do valor financiado", col: "Comissão", nota: "Percentual sobre o valor financiado, pago uma vez."},
  previdencia: {val: somaParcelas, sub: "% da contribuição mensal, somando as parcelas", col: "Comissão", nota: "Percentual sobre a contribuição mensal, nas primeiras contribuições."},
};
const fornDoSistema = nome => { const fs = DB.fornecedores || []; return regrasDoFornecedor(fs.map(f => ({...f, fornecedor: f.nome})), nome)[0] || {nome}; };
// % do cartão: valores muito pequenos (ex.: 0,001% da Icatu) aparecem com 3 casas, para não virar "0%"
const pctCard = f => f > 0 && f < 0.0001 ? (f * 100).toLocaleString("pt-BR", {maximumFractionDigits: 3}) + "%" : pctFr(f);
function numsCard(cat, rs) {
  const ok = rs.filter(r => !r.manual);
  if (cat === "re") { if (!ok.length) return null; // faixa escolhida na cotação: mínima, máxima e o repasse da plataforma
    const rep = [...new Set(ok.map(r => pctFr(r.repasse)))];
    return [["Mínima", pctFr(Math.min(...ok.map(r => r.comissaoMin)))], ["Máxima", pctFr(Math.max(...ok.map(r => r.comissaoMax)))], ["Repasse", rep.length === 1 ? rep[0] : "Varia"]]; }
  const ts = ok.map(COM_MEDIDA[cat].val).filter(x => typeof x === "number" && x > 0);
  const med = ts.length ? ts.reduce((a, x) => a + x, 0) / ts.length : 0;
  // Média sem casas decimais (234,67% → 235%); abaixo de 10% (consórcio, crédito) mantém as casas, senão 2,28% viraria 2%
  return ts.length ? [["Mínima", pctCard(Math.min(...ts))], ["Média", med >= 0.1 ? pctf(Math.round(med * 100)) : pctCard(med)], ["Máxima", pctCard(Math.max(...ts))]] : null;
}
// Agrupa as regras da tabela pelo fornecedor cadastrado na categoria (Configurações → Fornecedores): as variações do nome
// na tabela (Amil Dental, Amil PF, Seguros Unimed…) entram no cadastrado; o mais específico ganha (NotreDame Intermédica
// antes de Intermédica). O que não é de nenhum cadastrado fica com o nome da tabela, sem o que está entre parênteses.
const COM_PID = {re: "seguros"};
// Nomes da tabela que são outro fornecedor cadastrado com outro nome (pela 1ª palavra): AALC é a AACL (grafia trocada);
// GNDI e NDI são a NotreDame Intermédica
const COM_ALIAS_TABELA = {aalc: "AACL Classes Laboriosas", gndi: "NotreDame Intermédica", ndi: "NotreDame Intermédica"};
const fornsCadCat = cat => { const pid = COM_PID[cat] || cat; return (DB.fornecedores || []).filter(f => (f.produtos || []).includes(pid)).map(f => ({f, k: ppChave(f.nome)})).filter(x => x.k.length); };
// fornecedor cadastrado na categoria a que a regra da tabela pertence (ou null)
function fornDaRegra(r, fs) {
  const t = ppChave(r.fornecedor), tj = t.join(""), al = COM_ALIAS_TABELA[t[0]]; let best = al ? fs.find(x => cmpNorm(x.f.nome) === cmpNorm(al))?.f || null : null, bs = best ? 1000 : 0;
  fs.forEach(({f, k}) => { let i = 0; while (i < k.length && i < t.length && k[i] === t[i]) i++;
    const sc = k.join("") === tj ? 100 : i === k.length ? 50 + i : tj.startsWith(k.join("")) ? 40 + k.length : i;
    if (sc > bs) { bs = sc; best = f; } });
  return best;
}
// Fornecedor habilitado para a unidade franqueada na categoria (Configurações → Fornecedores → Ver fornecedores)
const fornHabilitado = (f, pid) => !(f.desabilitado || []).includes(pid);
// Regras da tabela que aparecem na Regra de comissões e no Simulador: sai a regra do fornecedor cadastrado que não está
// habilitado na categoria. Nome da tabela sem fornecedor cadastrado continua aparecendo.
function regrasCat(cat) {
  const pid = COM_PID[cat] || cat, fs = fornsCadCat(cat);
  return (REGRAS?.[cat] || []).filter(r => { const f = fornDaRegra(r, fs); return !f || fornHabilitado(f, pid); });
}
function gruposFornecedores(cat) {
  const fs = fornsCadCat(cat);
  const grupos = new Map(), sobra = [];
  const add = (nome, forn, r) => { if (!grupos.has(nome)) grupos.set(nome, {nome, forn, regras: []}); grupos.get(nome).regras.push(r); };
  regrasCat(cat).forEach(r => { const best = fornDaRegra(r, fs); if (best) add(best.nome, best, r); else sobra.push(r); });
  // Sem cadastro: junta as grafias do mesmo nome (Blue Med e Bluemed, Prevent Senior e Prevent Sênior) e as variações que
  // começam pelo nome mais curto (Bluemed SP → Bluemed, Med Senior PME → Med Senior)
  const base = r => r.fornecedor.replace(/\s*\([^)]*\)/g, "").trim() || r.fornecedor, chaves = [];
  sobra.map(r => ({r, k: ppChave(r.fornecedor)})).sort((a, b) => a.k.length - b.k.length || base(a.r).length - base(b.r).length).forEach(({r, k}) => {
    const kj = k.join(""), g = chaves.find(c => { const cj = c.k.join(""); return cj === kj || (c.k.length && c.k.every((w, i) => k[i] === w)) || (cj.length >= 5 && kj.startsWith(cj)); });
    if (g) add(g.nome, g.forn, r); else { const nome = base(r), forn = fornDoSistema(nome); chaves.push({k, nome, forn}); add(nome, forn, r); }
  });
  return [...grupos.values()].sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
}
function quadroFornecedores(cat, C, regras) {
  const M = COM_MEDIDA[cat]; if (!M || !regras.length) return "";
  const gs = gruposFornecedores(cat), forns = gs.map(g => g.nome);
  const cards = gs.map(g => { const f = g.nome, lin = numsCard(cat, g.regras);
    return `<button type="button" class="cf-card" onclick="dlgFornecedorCat('${cat}', this.dataset.f)" data-f="${esc(f)}" data-busca="${esc(semAcentoTxt(f))}" title="Ver os produtos e a comissão de ${esc(f)}">
      <span class="cf-top">${logoForn(g.forn)}<b>${esc(f)}</b></span>
      ${lin ? `<span class="cf-nums">${lin.map(([k, v]) => `<span><small>${k}</small>${v}</span>`).join("")}</span>` : `<span class="muted" style="font-size:13px">Regra especial: sem % na tabela</span>`}
    </button>`; }).join("");
  // Com muitos fornecedores (plano de saúde): lista suspensa com todos, em que também dá para digitar e filtrar os cartões
  const caixa = forns.length > 12 ? `<div class="cf-busca">${busca("cf-f", "Buscar fornecedor", forns.map(f => ({valor: f, rotulo: f})), "", "Digite ou escolha da lista")}<span class="muted cf-vazio" hidden>Nenhum fornecedor com esse nome.</span></div>` : "";
  return `<div class="card"><h2 style="margin:0 0 2px">Fornecedores de ${esc(C.nome.toLowerCase())} (${forns.length})</h2>
    <div class="muted" style="font-size:13px">Comissão de cada fornecedor (${esc(M.sub)}): ${cat === "re" ? "mínima e máxima entre as regras dele, e o repasse" : "mínima, média e máxima entre os produtos dele"}. Clique no fornecedor para ver os produtos.</div>
    ${caixa}<div class="cf-grid">${cards}</div></div>`;
}
const semAcentoTxt = s => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
// Filtra os cartões: fornecedor escolhido na lista = só ele; texto digitado = os que contêm o texto; vazio = todos
function filtrarCardsForn() {
  const b = $("#cf-f-b"), h = $("#cf-f"); if (!b || !h) return;
  const card = b.closest(".card"), escolhido = h.value && b.value === h.value ? h.value : "", q = semAcentoTxt(b.value.trim()); let n = 0;
  card.querySelectorAll(".cf-card").forEach(c => { const v = escolhido ? c.dataset.f === escolhido : !q || c.dataset.busca.includes(q); c.hidden = !v; if (v) n++; });
  card.querySelector(".cf-vazio").hidden = n > 0;
}
function ligaBuscaForn() {
  if (!$("#cf-f-b")) return;
  ligaBusca("cf-f", "");
  const b = $("#cf-f-b"), h = $("#cf-f");
  b.addEventListener("input", filtrarCardsForn); h.addEventListener("change", filtrarCardsForn); b.addEventListener("blur", () => setTimeout(filtrarCardsForn));
}
function dlgFornecedorCat(cat, f) {
  const M = COM_MEDIDA[cat], C = REGRAS?.guia?.categorias?.[cat] || {nome: cat}, g = gruposFornecedores(cat).find(x => x.nome === f) || {regras: [], forn: fornDoSistema(f)}, rs = g.regras, fo = g.forn;
  // Nome como está na tabela, quando é uma variação (Amil Dental, Amil PF…): aparece embaixo do produto
  const variacao = r => cmpNorm(r.fornecedor) !== cmpNorm(f) ? `<small class="cf-var">${esc(r.fornecedor)}</small>` : "";
  const valor = r => r.manual ? "Regra especial" : cat === "consorcio" ? pctFr(somaParcelas(r)) : resumoRegra(cat, r).regra;
  openDialog(`${dlgHead(`<span class="pessoa">${logoForn(fo)}${esc(f)}</span>`, `${esc(C.nome)} · ${rs.length} produto${rs.length === 1 ? "" : "s"}`)}
    <div class="cf-lista"><div class="cf-lh"><span>Produto</span><span>${esc(M.col)}</span></div>
      ${rs.map(r => `<div class="cf-li"><span>${esc(frase(r.produto || C.nome))}${variacao(r)}</span><b class="${cat === "consorcio" ? "num" : ""}">${esc(valor(r))}</b></div>`).join("")}
    </div>
    <p class="muted" style="font-size:12.5px;margin:12px 0 0">${esc(M.nota)}</p>
    <div class="dialog-foot" style="margin-top:18px"><button type="button" class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`);
}
// Arte de produtos e fornecedores: um arquivo para baixar na Regra de comissões, trocado em Configurações → Arte
const urlArte = a => `/v2/comissoes/api/arquivos/${encodeURIComponent(a.id)}?baixar=1`;
function botaoArte() {
  const a = DB.config.arte, miolo = `${icon("download")}Arte de produtos e fornecedores`;
  return a ? `<a class="btn btn-primary btn-s" href="${urlArte(a)}" download title="Baixar ${esc(a.nome)}">${miolo}</a>`
    : `<button type="button" class="btn btn-ghost btn-s" onclick="semArte()">${miolo}</button>`;
}
function semArte() { CTAB = "arte"; location.hash = "#/config"; toast("Ainda não há arquivo. Envie a arte aqui."); }
function trocarArte(btn) {
  const troca = !!DB.config.arte;
  escolheArquivo(f => acao(async () => { const id = await enviaArquivo({file: f}, "/arte/envio"); await api("PUT", "/arte", {arquivoId: id}); }, troca ? "Arte trocada" : "Arte enviada", btn), 50);
}
function excluirArte() {
  confirmar("Excluir a arte?", `${esc(DB.config.arte.nome)}. O botão da Regra de comissões fica sem arquivo até você enviar outro.`, "Excluir",
    b => acao(async () => { await api("PUT", "/arte", {arquivoId: null}); closeDialog(); }, "Arte excluída", b));
}
async function telaComissoes() {
  if (!REGRAS) {
    shell("comissoes", `<div class="page-head"><div><div class="overline">Guia</div><h1>Regra de comissões</h1></div></div><div class="card"><div class="empty">Carregando as regras de comissão…</div></div>`);
    try { REGRAS = await api("GET", "/regras-comissao"); } catch (e) { $(".card .empty").textContent = e.message; return; }
  }
  const G = REGRAS.guia || {geral: {passos: [], atencao: []}, categorias: {}}, cat = COM.cat, C = G.categorias[cat] || {nome: cat};
  const regras = regrasCat(cat), forns = [...new Set(regras.map(r => r.fornecedor))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  if (!forns.includes(COM.forn)) COM.forn = forns[0] || "";
  const doForn = regras.filter(r => r.fornecedor === COM.forn);
  const obsComum = doForn.length > 1 && doForn[0].obs && doForn.every(r => r.obs === doForn[0].obs) ? doForn[0].obs : "";
  const estornos = COM_ESTORNO[cat] ? (REGRAS.estornos || []).filter(e => e.aba.includes(COM_ESTORNO[cat]) && e.fornecedor.toLowerCase() === COM.forn.toLowerCase()) : [];
  const recCls = {sim: "b-ok", parcelada: "b-brand", nao: "b-pend", depende: "b-late"}[C.recorrente] || "b-pend";
  shell("comissoes", `
    <div class="page-head"><div><div class="overline">Guia</div><h1>Regra de comissões</h1><p class="muted">Escolha o produto e o fornecedor para ver quanto paga, como paga e se tem recorrência.</p></div>${botaoArte()}</div>
    <div class="com-topo">
      <div class="seg com-seg" role="group" aria-label="Produto">${COM_CATS.map(k => `<button class="${k === cat ? "on" : ""}" onclick="COM.cat='${k}';COM.forn='';telaComissoes()">${esc(G.categorias[k]?.nome || k)}</button>`).join("")}</div>
      <h2 style="margin:18px 0 2px">${esc(C.nome)}</h2><div class="muted" style="font-size:14px">${esc(C.resumo || "")}</div>
    </div>
    <div class="card">
      <h2 style="margin:0 0 2px">Comportamento comum geral para pagamento</h2>
      <div class="com-fatos" style="margin-top:14px">
        <div><small>Incide sobre</small><p>${esc(C.base || "—")}</p></div>
        <div><small>Como é pago</small><p>${esc(C.como || "—")}</p></div>
        <div><small>Tem recorrência?</small><p><span class="badge ${recCls}">${esc(C.recorrenteTexto || "—")}</span></p></div>
        <div><small>Quando o parceiro paga</small><p>${esc(C.quando || "—")}</p></div>
      </div>
      ${(C.atencao || []).length ? `<ul class="com-atencao">${C.atencao.map(a => `<li>${esc(a)}</li>`).join("")}</ul>` : ""}
    </div>
    ${quadroFornecedores(cat, C, regras)}
    <div class="card">
      <h2 style="margin:0 0 14px">Regra por fornecedor</h2>
      <div class="com-forn">
        <div class="field" style="margin:0"><label for="com-f">Fornecedor</label><select class="select" id="com-f" onchange="COM.forn=this.value;telaComissoes()">${forns.map(f => `<option value="${esc(f)}" ${f === COM.forn ? "selected" : ""}>${esc(f)}</option>`).join("")}</select></div>
      </div>
      ${doForn.length ? padraoFornecedor(cat, C, COM.forn, doForn) : ""}
      ${obsComum ? `<div class="note" style="margin:14px 0 0">${icon("info")}<div>${esc(frase(obsComum))}</div></div>` : ""}
      ${doForn.length ? `<div class="overline" style="margin-top:18px">Todas as regras de ${esc(COM.forn)} (${doForn.length})</div>` : ""}
      <div class="com-regras">${doForn.map(r => { const x = resumoRegra(cat, r); return `<div class="com-regra">
        <div class="com-regra-h"><b>${esc(frase(r.produto || C.nome))}</b></div>
        <div class="com-regra-pct">${esc(x.regra)}</div>
        ${x.como ? `<div class="com-regra-l"><span>Como paga</span>${esc(x.como)}</div>` : ""}
        <div class="com-regra-l"><span>Recorrência</span>${esc(x.rec)}</div>
        ${r.obs && !obsComum ? `<div class="com-regra-obs">${esc(frase(r.obs))}</div>` : ""}
      </div>`; }).join("") || `<div class="empty">Nenhuma regra cadastrada para este fornecedor.</div>`}</div>
      ${estornos.length ? `<div class="note" style="margin:16px 0 0">${icon("info")}<div><b>Estorno (${esc(COM.forn)})</b>${estornos.map(e => `<div>${esc(frase(e.produto || ""))}${e.produto ? ": " : ""}${esc(frase(e.texto || ""))}</div>`).join("")}</div></div>` : ""}
      <div class="muted" style="font-size:12px;margin-top:14px">Fonte: Regras de Comissionamento (tabela de repasse Be.Smart) e Guia de Comissionamento. Os percentuais são do faturamento bruto, antes dos impostos. Uso interno.</div>
    </div>`);
  ligaBuscaForn();
}

/* ---- Regra de pagamento de uma venda (modal; no acesso do franqueado, coluna "Regra de pagamento" → Ver) ---- */
// A API devolve só a regra da venda (categoria + fornecedor + produto); os textos são os mesmos da tela Comissões.
const cardRegra = (cat, C, r, comObs = true, comForn = false) => { const x = resumoRegra(cat, r); return `<div class="com-regra">
  <div class="com-regra-h"><b>${esc(frase(r.produto || C.nome))}</b>${comForn ? `<div class="muted" style="font-size:12px">${esc(r.fornecedor)}</div>` : ""}</div>
  <div class="com-regra-pct">${esc(x.regra)}</div>
  ${x.como ? `<div class="com-regra-l"><span>Como paga</span>${esc(x.como)}</div>` : ""}
  <div class="com-regra-l"><span>Recorrência</span>${esc(x.rec)}</div>
  ${comObs && r.obs ? `<div class="com-regra-obs">${esc(frase(r.obs))}</div>` : ""}
</div>`; };
async function verRegraVenda(vid) {
  const v = DB.vendas.find(x => x.id === vid); if (!v) return;
  const p = prodById(v.produtoId), sub = [p?.nome, v.fornecedor, v.produtoParceiro].filter(Boolean).map(esc).join(" · ");
  openDialog(`${dlgHead("Regra de pagamento", sub)}<div class="empty" id="rg-c">Carregando a regra desta venda…</div>`);
  let R; try { R = await api("GET", `/vendas/${encodeURIComponent(vid)}/regra-comissao`); } catch (e) { $("#rg-c").textContent = e.message; return; }
  if (!$("#rg-c")) return; // fechou o modal enquanto carregava
  const C = R.categoria || {nome: p?.nome || ""}, rs = R.regras || [];
  let corpo;
  if (!v.fornecedor) corpo = `<div class="note" style="margin:0">${icon("info")}<div>Esta venda não tem fornecedor, então não há uma regra do parceiro para mostrar.</div></div>`;
  else if (!rs.length) corpo = `<div class="note" style="margin:0">${icon("info")}<div>Não encontramos a regra de ${esc(v.fornecedor)} em ${esc(C.nome.toLowerCase())} na tabela de comissões. Fale com a franqueadora para entender o cálculo desta venda.</div></div>`;
  else if (R.achouProduto) { const varias = new Set(rs.map(r => r.fornecedor)).size > 1; corpo = `<div class="rg-regras">${rs.map(r => cardRegra(R.cat, C, r, true, varias)).join("")}</div>`; }
  else corpo = `${v.produtoParceiro ? "" : `<div class="note" style="margin:0 0 4px">${icon("info")}<div>O produto desta venda não foi informado. Abaixo está o comportamento padrão de ${esc(R.fornecedor)} em ${esc(C.nome.toLowerCase())}.</div></div>`}
    ${rs.length <= 3 ? padraoFornecedor(R.cat, C, R.fornecedor, rs) : padraoFornecedor(R.cat, C, R.fornecedor, rs).replace(": veja abaixo", "")}${rs.length <= 3 ? `<div class="rg-regras" style="margin-top:12px">${rs.map(r => cardRegra(R.cat, C, r)).join("")}</div>` : ""}`;
  const fatos = R.categoria ? `<div class="overline" style="margin-top:18px">Como funciona em ${esc(C.nome.toLowerCase())}</div>
    <div class="com-fatos rg-fatos"><div><small>Incide sobre</small><p>${esc(C.base || "—")}</p></div><div><small>Recorrência</small><p>${esc(C.recorrenteTexto || "—")}</p></div><div><small>Quando o parceiro paga</small><p>${esc(C.quando || "—")}</p></div></div>` : "";
  $("#rg-c").outerHTML = `<div>${corpo}${fatos}
    <p class="muted" style="font-size:12.5px;margin:14px 0 0">Os percentuais acima são do faturamento bruto (o que o parceiro paga), antes dos impostos. Do líquido, a comissão da unidade nesta venda é ${pctf(v.pct)}.</p></div>
    <div class="dialog-foot" style="margin-top:20px">${v.regra ? `<a class="btn btn-ghost" style="margin-right:auto" href="/v2/comissoes/api/arquivos/${encodeURIComponent(v.regra.id)}" target="_blank" rel="noopener">${icon("file-text")}Ver documento completo</a>` : ""}<button type="button" class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`;
}

/* ---- Simulador de comissão (manual, só administrador) ---- */
// Escolha categoria, fornecedor e regra, informe os valores e veja as parcelas: bruto (% da regra sobre o valor-base),
// imposto, líquido, royalties e a comissão da unidade. Usa as mesmas regras da tela Comissões e o cálculo do sistema.
const SMC_PID = {consorcio: "consorcio", credito: "credito", cambio: "cambio", saude: "saude", vida: "vida", re: "seguros", previdencia: "previdencia"};
let SMC = {cat: "consorcio", forn: "", regra: 0, base: 0, franquiaId: "", inicio: addM(MES_ATUAL, 1), vitMeses: 12, anual: false, spread: 0.013, comRe: 0.1, parcRe: 1, feito: false};
function smcCalcular() {
  const pid = SMC_PID[SMC.cat], salva = SIM;
  SIM = {produtoId: pid, fornecedor: SMC.forn, regra: SMC.regra, base: SMC.base, franquiaId: SMC.franquiaId, inicio: SMC.inicio, vitMeses: SMC.vitMeses, anual: SMC.anual, spread: SMC.spread, comRe: SMC.comRe, parcRe: SMC.parcRe};
  try { const {L, aviso} = simular(); return {L: L.map(valoresLinha), aviso}; } finally { SIM = salva; }
}
function smcLer() {
  const v = id => $("#" + id)?.value;
  if ($("#smc-b")) SMC.base = parseBR(v("smc-b"));
  if ($("#smc-u")) SMC.franquiaId = v("smc-u");
  if ($("#smc-i")) SMC.inicio = v("smc-i");
  if ($("#smc-sp")) SMC.spread = parseBR(v("smc-sp")) / 100;
  if ($("#smc-cr")) SMC.comRe = Math.min(50, Math.max(0, parseBR(v("smc-cr")))) / 100;
  if ($("#smc-pr")) SMC.parcRe = Math.max(1, Math.min(24, parseInt(v("smc-pr"), 10) || 1));
  if ($("#smc-vm")) SMC.vitMeses = +v("smc-vm");
  if ($("#smc-an")) SMC.anual = v("smc-an") === "anual";
}
// "Entenda o cálculo": passo a passo em texto simples, a partir da regra e dos valores simulados
function smcExplica(cat, r, C, fech, vit, pctU, impPct) {
  const b = SMC.base, t = k => sum(fech, l => l[k]), bruto = t("bruto"), forn = esc(SMC.forn), n = fech.length;
  const passos = [];
  // 1) a operação e a regra do parceiro → quanto a Be.Smart recebe
  if (!r || r.manual) passos.push(["Faturamento bruto", `Esta regra não tem percentuais na tabela, então o valor informado (<b>${brl(b)}</b>) entra direto como faturamento bruto da Be.Smart.`]);
  else if (cat === "cambio") { const rec = r2(b * SMC.spread);
    passos.push(["A operação", `Câmbio de <b>${brl(b)}</b> com spread de <b>${pctFr(SMC.spread)}</b>. O spread é a margem da operação: ${brl(b)} × ${pctFr(SMC.spread)} = <b>${brl(rec)}</b> de receita.`]);
    passos.push(["Quanto a Be.Smart recebe", `O banco (${forn}) fica com uma parte do spread e repassa <b>${pctFr(r.repasse)}</b> à Be.Smart: ${brl(rec)} × ${pctFr(r.repasse)} = <b>${brl(bruto)}</b>. Esse é o faturamento bruto.`]); }
  else if (cat === "consorcio") { const tot = r.parcelas.reduce((a, x) => a + x, 0);
    passos.push(["A operação", `Carta de crédito de <b>${brl(b)}</b>. A comissão é um % da carta, pago pela administradora (${forn}) aos poucos, junto com as parcelas do cliente.`]);
    passos.push(["Quanto a Be.Smart recebe", `Pela regra, são <b>${pctFr(tot)} da carta no total</b>, divididos em ${n} parcela${n === 1 ? "" : "s"} (${esc(faixasParcelas(r.parcelas))}). ${brl(b)} × ${pctFr(tot)} = <b>${brl(bruto)}</b> de faturamento bruto ao longo de ${n} ${n === 1 ? "mês" : "meses"}.`]); }
  else if (cat === "credito") passos.push(["A operação", `Crédito de <b>${brl(b)}</b>. O parceiro (${forn}) paga <b>${pctFr(r.pct)}</b> sobre o valor financiado, uma única vez: ${brl(b)} × ${pctFr(r.pct)} = <b>${brl(bruto)}</b>. Esse é o faturamento bruto da Be.Smart.`]);
  else if (cat === "saude") { const k = (r.parcelas || []).length, ag = sum(fech, l => l.bruto);
    passos.push(["A operação", `Mensalidade de <b>${brl(b)}</b> (valor líquido, sem IOF). A operadora (${forn}) paga a Be.Smart em duas fases.`]);
    passos.push(["Agenciamento", (r.parcelas || []).every(x => x === 1)
      ? `A Be.Smart recebe <b>100%</b> ${k === 1 ? "da primeira mensalidade" : `de cada uma das ${k} primeiras mensalidades`} paga${k === 1 ? "" : "s"} pelo cliente: ${k > 1 ? `${k} × ` : ""}${brl(b)} = <b>${brl(ag)}</b> de faturamento bruto.`
      : `Nas primeiras mensalidades pagas pelo cliente a Be.Smart recebe ${esc(faixasParcelas(r.parcelas, "mensalidade", "mensalidades"))} do valor: <b>${brl(ag)}</b> de faturamento bruto.`]);
    if (r.vitalicio > 0) passos.push(["Corretagem (recorrência)", `Depois disso, <b>${pctFr(r.vitalicio)}</b> de cada mensalidade enquanto o plano estiver ativo: ${brl(b)} × ${pctFr(r.vitalicio)} = <b>${brl(r2(b * r.vitalicio))}</b> por mês.`]); }
  else if (cat === "vida") {
    passos.push(["A operação", `Prêmio ${SMC.anual ? "anual" : "mensal"} de <b>${brl(b)}</b>, pago pelo cliente à seguradora (${forn}). A regra: <b>${esc(frase(r.texto || ""))}</b>.`]);
    passos.push(["Quanto a Be.Smart recebe", SMC.anual ? `No 1º ano, ${pctFr(r.mes1)} do prêmio: <b>${brl(bruto)}</b> de faturamento bruto.` : `No 1º ano (12 parcelas), a Be.Smart recebe ${pctFr(r.mes1)} da 1ª parcela${r.mes2 === r.demais ? "" : `, ${pctFr(r.mes2)} da 2ª`} e ${pctFr(r.demais)} das demais. Total de <b>${brl(bruto)}</b> de faturamento bruto.`]);
    if (vit.length) passos.push(["A partir do 2º ano (recorrência)", `Continua pagando <b>${pctFr(vit[0].pct || 0)}</b> do prêmio enquanto a apólice estiver ativa: ${brl(vit[0].bruto)} por ${SMC.anual ? "ano" : "mês"} de faturamento bruto.`]); }
  else if (cat === "re") { const com = r2(b * SMC.comRe), trib = r2(com * r.tributacao), base2 = r2(com - trib);
    passos.push(["A operação", `Prêmio líquido de <b>${brl(b)}</b>. Na cotação foi escolhida comissão de <b>${pctFr(SMC.comRe)}</b>: ${brl(b)} × ${pctFr(SMC.comRe)} = <b>${brl(com)}</b> gerados.`]);
    passos.push(["Quanto a Be.Smart recebe", `${r.tributacao ? `A plataforma (${forn}) desconta ${pctFr(r.tributacao)} de tributos (− ${brl(trib)}), sobrando ${brl(base2)}, e` : `A plataforma (${forn})`} repassa <b>${pctFr(r.repasse)}</b> à Be.Smart: <b>${brl(bruto)}</b> de faturamento bruto${n > 1 ? `, em ${n} vezes` : ""}.`]); }
  else if (cat === "previdencia") passos.push(["A operação", `Contribuição de <b>${brl(b)}</b>. A seguradora (${forn}) paga à Be.Smart um % das primeiras contribuições (${esc(faixasParcelas(r.parcelas, "contribuição", "contribuições"))}): <b>${brl(bruto)}</b> de faturamento bruto.${r.aporte ? ` Sobre aportes extras: ${esc(isNaN(Number(r.aporte)) ? frase(r.aporte) : pctFr(Number(r.aporte)))}.` : ""}`]);
  // 2) impostos, 3) divisão, 4) quando
  passos.push(["Impostos", `Sobre o faturamento bruto, a Best paga <b>${pctf(impPct)}</b> de impostos (ISS, PIS, COFINS, IRPJ e CSLL): − <b>${brl(t("imp"))}</b>. Sobra <b>${brl(t("liq"))}</b> de faturamento líquido.`]);
  passos.push(["Divisão do líquido", `A unidade fica com <b>${pctf(pctU)}</b> do líquido: <b>${brl(t("rep"))}</b> de comissão. Os outros ${pctf(r2(100 - pctU))} (<b>${brl(t("roy"))}</b>) são royalties da franqueadora.`]);
  passos.push(["Quando chega", `${esc(C.quando || "Quando o parceiro paga")}. A comissão só é paga à unidade depois que a Best recebe do parceiro${C.recorrente === "sim" ? "; cancelamento ou inadimplência encerram a recorrência e podem gerar estorno" : "; cancelamento ou inadimplência podem gerar estorno"}.`]);
  return `<div class="card smc-exp"><div class="card-head" style="margin-bottom:6px"><div><h2>Entenda o cálculo</h2><div class="muted" style="font-size:13px">Passo a passo da simulação, com base na regra de ${forn}${r ? " · " + esc(frase(r.produto || "")) : ""}.</div></div></div>
    <ol class="smc-passos">${passos.map(([tit, txt]) => `<li><b>${tit}</b><p>${txt}</p></li>`).join("")}</ol>
    <div class="smc-resumo">De <b>${brl(bruto)}</b> que a Be.Smart recebe, a unidade fica com <b>${brl(t("rep"))}</b>${vit.length ? ` nas ${n} parcelas, mais <b>${brl(vit[0].rep)}</b> por ${cat === "vida" && SMC.anual ? "ano" : "mês"} de recorrência` : ""}.</div></div>`;
}
async function telaSimular() {
  if (!REGRAS) {
    shell("simular", `<div class="page-head"><div><div class="overline">Comissões</div><h1>Simulador</h1></div></div><div class="card"><div class="empty">Carregando as regras de comissão…</div></div>`);
    try { REGRAS = await api("GET", "/regras-comissao"); } catch (e) { $(".card .empty").textContent = e.message; return; }
  }
  const G = REGRAS.guia?.categorias || {}, cat = SMC.cat, pid = SMC_PID[cat], C = G[cat] || {nome: cat};
  const regras = regrasCat(cat), forns = [...new Set(regras.map(r => r.fornecedor))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  if (!forns.includes(SMC.forn)) { SMC.forn = forns[0] || ""; SMC.regra = 0; }
  const doForn = regras.filter(r => r.fornecedor === SMC.forn), r = doForn[SMC.regra] || doForn[0];
  const B = SIM_BASE[pid] || {rot: "Valor-base", ajuda: ""};
  const temVit = !!r && !r.manual && ((cat === "vida" && (r.anos || []).some(a => a > 0)) || (cat === "saude" && r.vitalicio > 0));
  const f = franqById(SMC.franquiaId), pctU = f ? f.comissao : 65;
  const campo = (id, rot, html, ajuda = "") => `<div class="field"><label for="${id}">${rot}</label>${html}${ajuda ? `<span class="help">${ajuda}</span>` : ""}</div>`;
  const dinheiro = (id, val) => `<div class="input-affix"><span class="pre">R$</span><input class="input num" id="${id}" inputmode="decimal" data-mask="dinheiro" value="${val ? fmtIn(val) : ""}" placeholder="0,00"></div>`;
  const pctIn = (id, val) => `<div class="input-affix"><input class="input num" id="${id}" inputmode="decimal" data-mask="pct" value="${String(r2(val * 100)).replace(".", ",")}" style="padding-right:34px"><span class="pre" style="left:auto;right:12px">%</span></div>`;
  let res = "", explica = "";
  if (SMC.feito) {
    const {L, aviso} = smcCalcular();
    if (!L.length) res = `<div class="empty">Informe ${B.rot.toLowerCase()} para simular.</div>`;
    else {
      const fech = L.filter(l => l.tipo !== "vitalicio"), vit = L.filter(l => l.tipo === "vitalicio"), t = k => sum(fech, l => l[k]);
      const iguais = fech.every(l => l.rep === fech[0].rep), x = r ? resumoRegra(cat, r) : null;
      explica = smcExplica(cat, r, C, fech, vit, pctU, prodById(pid)?.imposto ?? 21);
      const linha = l => `<tr><td>${esc(l.rot)}</td><td class="num">${mesMedio(l.mes)}</td><td class="r num">${l.pct == null ? "—" : pctFr(l.pct)}</td><td class="r num">${brl(l.bruto)}</td><td class="r num">${brl(l.liq)}</td><td class="r num">${brl(l.roy)}</td><td class="r num"><b style="color:var(--text-strong)">${brl(l.rep)}</b></td></tr>`;
      res = `
        <div class="smc-tiles">
          <div class="smc-dest"><small>Comissão total da unidade</small><b class="num">${brl(t("rep"))}</b><span>${fech.length} ${fech.length === 1 ? "pagamento" : "parcelas"}${vit.length ? " (sem contar a recorrência)" : ""}</span></div>
          <div><small>${iguais ? "Por parcela" : "1ª parcela"}</small><b class="num">${brl(fech[0].rep)}</b><span>${iguais ? (fech.length > 1 ? `${fech.length}× o mesmo valor` : "pagamento único") : "os valores mudam a cada parcela"}</span></div>
          <div><small>Recorrência</small><b class="num">${vit.length ? brl(vit[0].rep) + "/mês" : "Não"}</b><span>${vit.length ? `depois das parcelas; ${vit.length} meses projetados = ${brl(sum(vit, l => l.rep))}` : "sem comissão depois das parcelas"}</span></div>
          <div><small>Faturamento bruto</small><b class="num">${brl(t("bruto"))}</b><span>impostos ${brl(t("imp"))} · líquido ${brl(t("liq"))} · royalties ${brl(t("roy"))}</span></div>
        </div>
        ${x ? `<div class="note" style="margin:14px 0 0">${icon("info")}<div><b>Forma de pagamento:</b> ${esc(x.regra)}${x.como ? ` · ${esc(x.como)}` : ""}. Comissão da unidade: ${pctf(pctU)} do líquido; impostos de ${pctf(prodById(pid)?.imposto ?? 21)}.</div></div>` : ""}
        ${aviso ? `<div class="note" style="margin:10px 0 0;background:var(--warning-soft);color:var(--warning-ink)">${icon("info")}<div>${esc(aviso)}</div></div>` : ""}
        <div class="tbl-wrap" style="margin-top:14px"><table class="tbl-cards compact smc-tab"><thead><tr><th>Parcela</th><th>Mês</th><th class="r">% da regra</th><th class="r">Bruto</th><th class="r">Líquido</th><th class="r">Royalties</th><th class="r">Comissão</th></tr></thead><tbody>
          ${fech.map(linha).join("")}
          ${vit.length ? `<tr class="smc-sep"><td colspan="7">Recorrência (projeção de ${vit.length} meses enquanto ${cat === "vida" ? "a apólice estiver ativa" : "o plano estiver ativo"})</td></tr>` + vit.map(linha).join("") : ""}
        </tbody><tfoot><tr><td colspan="3">Total${vit.length ? " das parcelas" : ""}</td><td class="r num">${brl(t("bruto"))}</td><td class="r num">${brl(t("liq"))}</td><td class="r num">${brl(t("roy"))}</td><td class="r num">${brl(t("rep"))}</td></tr>
          ${vit.length ? `<tr><td colspan="6">Total com a recorrência projetada</td><td class="r num">${brl(r2(t("rep") + sum(vit, l => l.rep)))}</td></tr>` : ""}</tfoot></table></div>`;
    }
  }
  shell("simular", `
    <div class="page-head"><div><div class="overline">Comissões</div><h1>Simulador</h1><p class="muted">Preencha o produto, o fornecedor e os valores para ver como a comissão é paga e quanto a unidade recebe.</p></div></div>
    <div class="smc-cats" role="group" aria-label="Categoria">${Object.keys(SMC_PID).map(k => `<button type="button" class="${k === cat ? "on" : ""}" aria-pressed="${k === cat}" data-cat="${k}">${esc(G[k]?.nome || k)}</button>`).join("")}</div>
    <div class="smc">
      <div class="card"><form id="f-smc" novalidate>
        <div class="grid2">
          ${campo("smc-f", "Fornecedor", `<select class="select" id="smc-f">${forns.map(n => `<option value="${esc(n)}" ${n === SMC.forn ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`)}
          ${campo("smc-r", "Produto / regra", `<select class="select" id="smc-r">${doForn.map((x, i) => `<option value="${i}" ${i === SMC.regra ? "selected" : ""}>${esc(frase(x.produto || C.nome))}</option>`).join("")}</select>`)}
        </div>
        ${r ? `<div class="muted" style="font-size:13px;margin:-4px 2px 12px">${esc(resumoRegra(cat, r).regra)}</div>` : ""}
        <div class="grid2">
          ${campo("smc-b", cat === "vida" && SMC.anual ? B.rotAnual : B.rot, dinheiro("smc-b", SMC.base), B.ajuda)}
          ${cat === "cambio" ? campo("smc-sp", "Spread da operação", pctIn("smc-sp", SMC.spread), `O banco repassa ${r ? pctFr(r.repasse) : "parte"} do spread.`) : ""}
          ${cat === "re" ? campo("smc-cr", "Comissão escolhida na cotação", pctIn("smc-cr", SMC.comRe), "De 10% a 50% do prêmio.") : ""}
          ${cat === "vida" ? campo("smc-an", "Pagamento da apólice", `<select class="select" id="smc-an"><option value="mensal" ${SMC.anual ? "" : "selected"}>Mensal</option><option value="anual" ${SMC.anual ? "selected" : ""}>Anual</option></select>`) : ""}
        </div>
        <div class="grid2">
          ${cat === "re" ? campo("smc-pr", "Em quantas vezes a plataforma paga", `<input class="input num" id="smc-pr" type="number" min="1" max="24" value="${SMC.parcRe}">`, "1 = pagamento único.") : ""}
          ${temVit ? campo("smc-vm", "Projetar a recorrência por", `<select class="select" id="smc-vm">${[12, 24, 36, 60].map(n => `<option value="${n}" ${n === SMC.vitMeses ? "selected" : ""}>${n} meses</option>`).join("")}</select>`) : ""}
        </div>
        <div class="grid2">
          ${campo("smc-u", "Unidade", `<select class="select" id="smc-u"><option value="">Padrão (65% de comissão)</option>${DB.franquias.filter(x => x.ativa).map(x => `<option value="${x.id}" ${x.id === SMC.franquiaId ? "selected" : ""}>${esc(x.codigo)} · ${esc(nomeUni(x))} (${pctf(x.comissao)})</option>`).join("")}</select>`, "A comissão da unidade é um % do líquido.")}
          ${campo("smc-i", "Mês da 1ª parcela", `<select class="select" id="smc-i">${OPC_MESES.map(m => `<option value="${m}" ${m === SMC.inicio ? "selected" : ""}>${mesMedio(m)}</option>`).join("")}</select>`)}
        </div>
        <div class="dialog-foot" style="margin-top:6px"><button type="button" class="btn btn-ghost" id="smc-limpa">Limpar</button><button class="btn btn-primary" type="submit">${icon("calculator")}Simular</button></div>
      </form></div>
      <div class="card smc-res">
        <div class="card-head" style="margin-bottom:10px"><div><h2>Resultado</h2><div class="muted" style="font-size:13px">${esc(C.nome)} · ${esc(SMC.forn)}${r ? " · " + esc(frase(r.produto || "")) : ""}</div></div></div>
        ${res || `<div class="empty">Preencha os dados e clique em <b>Simular</b>.</div>`}
      </div>
    </div>
    ${explica}`);
  const form = $("#f-smc");
  document.querySelectorAll(".smc-cats [data-cat]").forEach(b => b.onclick = () => { smcLer(); SMC.cat = b.dataset.cat; SMC.forn = ""; SMC.regra = 0; SMC.base = 0; SMC.feito = false; telaSimular(); });
  $("#smc-f").onchange = e => { smcLer(); SMC.forn = e.target.value; SMC.regra = 0; SMC.feito = false; telaSimular(); };
  $("#smc-r").onchange = e => { smcLer(); SMC.regra = +e.target.value; SMC.feito = false; telaSimular(); };
  if ($("#smc-an")) $("#smc-an").onchange = () => { smcLer(); SMC.feito = false; telaSimular(); };
  $("#smc-limpa").onclick = () => { SMC = {...SMC, base: 0, franquiaId: "", inicio: addM(MES_ATUAL, 1), vitMeses: 12, anual: false, spread: 0.013, comRe: 0.1, parcRe: 1, feito: false}; telaSimular(); };
  form.onsubmit = e => { e.preventDefault(); smcLer(); SMC.feito = true; telaSimular(); setTimeout(() => $(".smc-res")?.scrollIntoView({behavior: "smooth", block: "nearest"}), 50); };
}

/* ---- Comparativo SplitC ---- */
// Confere a planilha baixada do SplitC com as parcelas cadastradas da unidade no mês.
// Colunas usadas (achadas pelo nome do cabeçalho; se não achar, pela letra):
//   B "Sigla que recebeu" → unidade (franquias.sigla) · C "SplitC - competência" (aaaa-mm) → mês da parcela
//   E "SplitC - comissão escritório" → bruto · F "SplitC - % assessor" → comissão da unidade (%)
//   H "SplitC - valor assessor (líquido)" → comissão · I "FP: CLIENTE" → cliente · M "FP: PARCELA" → nº da parcela
//   O "FP: CONTRATO" → número da apólice/contrato da venda
// A planilha é lida no navegador (XLSX ou CSV) e guardada inteira como a planilha do mês (POST /api/splitc).
const MESES_NOME = ["Janeiro","Fevereiro","Março","Abril","Maio","Junho","Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"];
// Colunas da planilha do SplitC. "fixa": vale sempre a letra (confirmado pela Best): B = APOLICE (a chave do cruzamento)
// e F = bruto. As outras são achadas pelo nome do cabeçalho ou, sem ele, pela letra.
const CMP_COLS = {
  contrato: {letra: "B", fixa: true, nomes: ["apolice"]},
  bruto: {letra: "F", fixa: true, nomes: []},
  sigla: {letra: null, nomes: ["sigla que recebeu", "sigla"]},
  competencia: {letra: "C", nomes: ["splitc - competencia", "competencia"]},
  cliente: {letra: "I", nomes: ["fp: cliente", "cliente"]},
  parcela: {letra: "M", nomes: ["fp: parcela", "parcela"]},
  // "FP: CONTRATO" traz o nome da seguradora colado no fim (ex.: 2739649PORTO): só entra sem a apólice, e as letras do fim viram o fornecedor
  contratoFp: {letra: null, nomes: ["fp: contrato", "contrato"]},
  fornecedor: {letra: null, nomes: ["seguradora", "fornecedor", "parceiro", "administradora", "operadora", "fp: seguradora", "fp: fornecedor", "fp: parceiro"]},
  produto: {letra: null, nomes: ["splitc - produto", "fp: produto", "produto"]},
};
const CMP_TOL = 0.05; // diferença aceita por arredondamento (R$)
// Janelas de pagamento mensal: 4 janelas por mês (GET/POST /api/splitc); ab = meses abertos na sanfona. mesId = mês aberto na análise (undefined = o mais recente);
// cache = meses já baixados (id → dados); unidade = filtro ("" = todas, "_sem" = linhas sem unidade); filtro = quadro clicado
let SPC = {lista: null, ab: null, mesId: undefined, cache: {}, unidade: "", filtro: "", vis: [], reg: null};
// Comissão a partir do bruto da planilha (a planilha não traz a comissão): bruto × 0,79 (sem os 21% de imposto) × 0,65
const SPC_LIQ = 0.79, SPC_PCT = 0.65;
const spcComissao = b => b == null ? null : r2(b * SPC_LIQ * SPC_PCT);

/* leitura da planilha (XLSX é um zip com XML; o navegador descompacta com DecompressionStream) */
async function cmpDescompacta(bytes, metodo) {
  if (metodo === 0) return bytes;
  if (metodo !== 8) throw new Error("Planilha com compactação não suportada.");
  const ds = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw")));
  return new Uint8Array(await ds.arrayBuffer());
}
async function cmpZip(buf) {
  const u = new Uint8Array(buf), dv = new DataView(buf), arquivos = {};
  let fim = -1;
  for (let i = u.length - 22; i >= Math.max(0, u.length - 65557); i--) if (dv.getUint32(i, true) === 0x06054b50) { fim = i; break; }
  if (fim < 0) throw new Error("Não consegui abrir a planilha. Confira se é um arquivo XLSX ou CSV.");
  const total = dv.getUint16(fim + 10, true); let p = dv.getUint32(fim + 16, true);
  const dec = new TextDecoder();
  for (let k = 0; k < total; k++) {
    if (dv.getUint32(p, true) !== 0x02014b50) break;
    const metodo = dv.getUint16(p + 10, true), tam = dv.getUint32(p + 20, true), nl = dv.getUint16(p + 28, true), el = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true), loc = dv.getUint32(p + 42, true);
    const nome = dec.decode(u.subarray(p + 46, p + 46 + nl));
    arquivos[nome] = {metodo, tam, loc};
    p += 46 + nl + el + cl;
  }
  const ler = async nome => { const a = arquivos[nome]; if (!a) return null; const ini = a.loc + 30 + dv.getUint16(a.loc + 26, true) + dv.getUint16(a.loc + 28, true); return dec.decode(await cmpDescompacta(u.subarray(ini, ini + a.tam), a.metodo)); };
  return {ler, nomes: Object.keys(arquivos)};
}
const cmpColIdx = ref => { const l = String(ref).replace(/\d+/g, ""); let n = 0; for (const ch of l) n = n * 26 + (ch.charCodeAt(0) - 64); return n - 1; };
async function cmpLerXlsx(buf) {
  const z = await cmpZip(buf), xml = s => new DOMParser().parseFromString(s, "application/xml");
  const ss = await z.ler("xl/sharedStrings.xml"), textos = ss ? [...xml(ss).getElementsByTagName("si")].map(si => [...si.getElementsByTagName("t")].map(t => t.textContent).join("")) : [];
  // primeira aba do arquivo
  let caminho = "xl/worksheets/sheet1.xml";
  const wb = await z.ler("xl/workbook.xml"), rels = await z.ler("xl/_rels/workbook.xml.rels");
  if (wb && rels) {
    const aba = xml(wb).getElementsByTagName("sheet")[0], rid = aba && (aba.getAttribute("r:id") || aba.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", "id"));
    const rel = rid && [...xml(rels).getElementsByTagName("Relationship")].find(r => r.getAttribute("Id") === rid);
    if (rel) { const alvo = rel.getAttribute("Target").replace(/^\//, ""); caminho = alvo.startsWith("xl/") ? alvo : "xl/" + alvo; }
  }
  const folha = await z.ler(caminho) || await z.ler(z.nomes.find(n => /^xl\/worksheets\/sheet\d+\.xml$/.test(n)) || "");
  if (!folha) throw new Error("A planilha não tem nenhuma aba com dados.");
  return [...xml(folha).getElementsByTagName("row")].map(row => {
    const linha = [];
    [...row.getElementsByTagName("c")].forEach(c => {
      const t = c.getAttribute("t"), v = c.getElementsByTagName("v")[0]?.textContent ?? "";
      const val = t === "s" ? (textos[+v] ?? "") : t === "inlineStr" ? [...c.getElementsByTagName("t")].map(x => x.textContent).join("") : t === "str" || t === "b" || t === "e" ? v : (v === "" ? "" : Number(v));
      linha[cmpColIdx(c.getAttribute("r"))] = val;
    });
    return linha;
  });
}
function cmpLerCsv(texto) {
  const prim = texto.split(/\r?\n/)[0] || "", sep = (prim.match(/;/g) || []).length >= (prim.match(/,/g) || []).length ? ";" : ",";
  const linhas = []; let lin = [], campo = "", aspas = false;
  for (let i = 0; i < texto.length; i++) {
    const ch = texto[i];
    if (aspas) { if (ch === '"') { if (texto[i + 1] === '"') { campo += '"'; i++; } else aspas = false; } else campo += ch; }
    else if (ch === '"') aspas = true;
    else if (ch === sep) { lin.push(campo); campo = ""; }
    else if (ch === "\n" || ch === "\r") { if (ch === "\r" && texto[i + 1] === "\n") i++; lin.push(campo); linhas.push(lin); lin = []; campo = ""; }
    else campo += ch;
  }
  if (campo || lin.length) { lin.push(campo); linhas.push(lin); }
  return linhas;
}
const cmpNorm = s => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();
// dinheiro: número da planilha ou texto ("R$ 1.234,56", "1234.56")
const cmpNum = v => { if (typeof v === "number") return v; let t = String(v ?? "").replace(/[R$\s]/g, ""); if (!t) return null; if (t.includes(",")) t = t.replace(/\./g, "").replace(",", "."); const n = Number(t.replace(/[^\d.-]/g, "")); return Number.isFinite(n) ? n : null; };
// %: 0,65 / 65 / "65%" → 65
const cmpPct = v => { const temPct = /%/.test(String(v)); const n = cmpNum(String(v ?? "").replace("%", "")); if (n == null) return null; return !temPct && Math.abs(n) <= 1 ? r2(n * 100) : r2(n); };
// competência: "2026-08", "2026-08-01", "08/2026", ou data do Excel (número de dias desde 1899-12-30)
function cmpMes(v) {
  if (typeof v === "number" && v > 20000) { const d = new Date(Date.UTC(1899, 11, 30) + Math.round(v) * 864e5); return d.getUTCFullYear() + "-" + String(d.getUTCMonth() + 1).padStart(2, "0"); }
  const t = String(v ?? "").trim(); let m;
  if ((m = t.match(/^(\d{4})[-/.](\d{1,2})/))) return m[1] + "-" + m[2].padStart(2, "0");
  if ((m = t.match(/^(\d{1,2})[-/.](\d{4})$/))) return m[2] + "-" + m[1].padStart(2, "0");
  if ((m = t.match(/^\d{1,2}[-/.](\d{1,2})[-/.](\d{4})/))) return m[2] + "-" + m[1].padStart(2, "0");
  return "";
}
const cmpParcelaN = v => { const m = String(v ?? "").match(/\d+/); return m ? +m[0] : null; };
const cmpContrato = v => String(v ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "").replace(/^0+/, "");
// Contrato/apólice e fornecedor da linha: a apólice vem da coluna APOLICE; sem ela, do FP: CONTRATO sem as letras do fim.
// O fornecedor vem da coluna da seguradora/fornecedor ou, sem ela, das letras do fim do FP: CONTRATO (ex.: 2739649PORTO → PORTO).
function cmpContratoFornecedor(apolice, fp, forn) {
  const sep = t => String(t ?? "").trim().match(/^(.*?\d)\s*([A-Za-zÀ-ÿ]{3}[A-Za-zÀ-ÿ _.-]*)$/);
  const ap = String(apolice ?? "").trim(), f = String(fp ?? "").trim(), ma = sep(ap), mf = sep(f);
  return {contrato: ma ? ma[1].trim() : ap || (mf ? mf[1].trim() : f), fornecedor: String(forn ?? "").trim() || (ma ? ma[2].trim() : mf ? mf[2].trim() : "")};
}
// Lê o arquivo e devolve as linhas tratadas
async function cmpLerPlanilha(file) {
  const nome = file.name.toLowerCase();
  let rows;
  if (nome.endsWith(".csv")) rows = cmpLerCsv(await file.text());
  else if (nome.endsWith(".xlsx")) rows = await cmpLerXlsx(await file.arrayBuffer());
  else throw new Error("Use a planilha em XLSX ou CSV (no Excel: Salvar como → Pasta de Trabalho do Excel ou CSV).");
  // cabeçalho: a primeira linha que tenha o nome de pelo menos 3 das colunas
  let h = rows.findIndex(r => r && Object.values(CMP_COLS).filter(c => r.some(x => c.nomes.includes(cmpNorm(x)))).length >= 3);
  const idx = {};
  // a coluna é achada pelo nome do cabeçalho (na ordem de preferência dos nomes) ou, sem cabeçalho, pela letra
  Object.entries(CMP_COLS).forEach(([k, c]) => {
    if (c.fixa) { idx[k] = cmpColIdx(c.letra); return; }
    let i = -1; if (h >= 0) for (const n of c.nomes) { i = rows[h].findIndex((x, j) => cmpNorm(x) === n && !Object.values(CMP_COLS).some(o => o.fixa && cmpColIdx(o.letra) === j)); if (i >= 0) break; }
    idx[k] = i;
  });
  // sem o nome no cabeçalho, vale a letra, se aquela coluna não foi achada pelo nome para outro campo
  const usadas = new Set(Object.values(idx).filter(i => i >= 0));
  Object.entries(CMP_COLS).forEach(([k, c]) => { if (idx[k] < 0 && c.letra && !usadas.has(cmpColIdx(c.letra))) { idx[k] = cmpColIdx(c.letra); usadas.add(idx[k]); } });
  const dados = rows.slice(h >= 0 ? h + 1 : 1).filter(r => r && r.some(x => String(x ?? "").trim() !== ""));
  return dados.map(r => ({
    sigla: String(r[idx.sigla] ?? "").trim().toUpperCase(), competencia: cmpMes(r[idx.competencia]), cliente: String(r[idx.cliente] ?? "").trim(),
    ...cmpContratoFornecedor(r[idx.contrato], r[idx.contratoFp], r[idx.fornecedor]), parcela: String(r[idx.parcela] ?? "").trim(),
    bruto: cmpNum(r[idx.bruto]), produto: String(r[idx.produto] ?? "").trim(),
  }));
}

/* cruzamento com o sistema */
// Parcelas do sistema com a mesma conta do resto do sistema (comissão = líquido × % da venda)
function cmpParcelasVenda(v) {
  const mp = masterPctDe(DB, v.franquiaId), num = numeracao(v);
  return v.parcelas.map((pc, i) => { const d = divide(pc.liquido, v.pct, mp); return {venda: v, idx: i, mes: pc.mes, n: num[i].n, de: num[i].de, bruto: pc.bruto, liquido: pc.liquido, rep: d.rep, pct: v.pct, status: stOf(pc), pc}; });
}
// Contrato com mais de 12 caracteres: mostra só os 12 últimos ("…") e abre o número completo num modal
const CMP_CT_MAX = 12;
const cmpCtCurto = ct => { ct = String(ct); return ct.length <= CMP_CT_MAX ? esc(ct) : `<button type="button" class="cmp-ct-btn" data-ct="${esc(ct)}" onclick="cmpDlgCt(this.dataset.ct)" title="Ver o contrato completo"><span class="cmp-ct-ret">…</span>${esc(ct.slice(-CMP_CT_MAX))}</button>`; };
function cmpDlgCt(ct) {
  openDialog(`${dlgHead("Contrato")}
    <div class="cmp-ct-full num">${esc(ct)}</div>
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-ghost" onclick="navigator.clipboard?.writeText(${esc(JSON.stringify(ct))}).then(()=>toast('Contrato copiado'))">${icon("copy")}Copiar</button><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, "cmp-div-dlg");
}
// Cruza a planilha do mês com o sistema. A única chave é o CONTRATO (= número da apólice da venda; nunca o nome do cliente).
// Cruzamento de dados: "ok" (a apólice tem parcela do mês no sistema e está na planilha), "sis" (parcela do mês que conta e não veio
// na planilha) ou "plan" (a planilha traz um pagamento que não está no sistema). Cada parcela do sistema liga a uma linha só:
// a do mesmo nº de parcela ou, senão, a de bruto mais próximo. O mês de cada linha é a competência dela (ou o mês da planilha).
function spcCruzar(reg) {
  const porSigla = new Map(DB.franquias.filter(f => f.sigla).map(f => [f.sigla.toUpperCase(), f]));
  const usadas = new Set(), res = [], chave = x => x.venda.id + ":" + x.idx;
  const perto = b => (x, y) => Math.abs((x.bruto || 0) - (b || 0)) - Math.abs((y.bruto || 0) - (b || 0));
  reg.linhas.forEach((l, i) => {
    const fSig = porSigla.get(String(l.sigla || "").toUpperCase()) || null, mes = l.competencia || reg.mes, ct = cmpContrato(l.contrato), n = cmpParcelaN(l.parcela);
    const base = {k: "p" + i, l, mes, f: fSig};
    if (!ct) return res.push({...base, cruz: "plan", nota: "linha sem contrato"});
    let vendas = DB.vendas.filter(v => cmpContrato(v.numeroApolice) === ct);
    const daUni = fSig ? vendas.filter(v => v.franquiaId === fSig.id) : [];
    if (daUni.length) vendas = daUni;
    if (!vendas.length) return res.push({...base, cruz: "plan", nota: "contrato não cadastrado no sistema"});
    const cands = vendas.flatMap(cmpParcelasVenda).filter(x => x.mes === mes && !usadas.has(chave(x)));
    const s = cands.filter(x => n != null && x.n === n)[0] || cands.sort(perto(l.bruto))[0];
    // a apólice está no sistema, mas não sobrou parcela no mês: ou a parcela do mês já ligou a outra linha da planilha
    // (linha repetida ou um segundo pagamento) ou a venda não tem parcela neste mês
    if (!s) { const repetida = vendas.flatMap(cmpParcelasVenda).some(x => x.mes === mes && usadas.has(chave(x)));
      return res.push({...base, cruz: "semp", repetida, nota: repetida ? "parcela do mês já ligada a outra linha" : "venda encontrada, sem parcela neste mês", venda: vendas[0], f: franqById(vendas[0].franquiaId) || fSig}); }
    usadas.add(chave(s));
    res.push({...base, cruz: "ok", s, venda: s.venda, f: franqById(s.venda.franquiaId) || fSig, outraUni: !!fSig && s.venda.franquiaId !== fSig.id});
  });
  DB.vendas.flatMap(cmpParcelasVenda).filter(x => x.mes === reg.mes && x.status !== "nao_pago" && !usadas.has(chave(x)))
    .forEach(s => res.push({k: `s:${s.venda.id}:${s.idx}`, cruz: "sis", s, venda: s.venda, f: franqById(s.venda.franquiaId), mes: reg.mes, l: null}));
  res.forEach(r => {
    r.com = r.l ? spcComissao(r.l.bruto) : null;
    r.valor = r.s && r.l && r.l.bruto != null ? (Math.abs(r.l.bruto - r.s.bruto) <= CMP_TOL && Math.abs(r.com - r.s.rep) <= CMP_TOL ? "igual" : "div") : "";
    r.marca = (reg.marcas || {})[r.k] || null;
  });
  return res;
}

// Janelas de pagamento: clicar na planilha abre os dados lidos dela num modal; o download fica só dentro do modal
async function spcVerPlanilha(id, nome, mes, em, por) {
  const baixar = `/v2/comissoes/api/arquivos/${encodeURIComponent(id)}?baixar=1`;
  openDialog(`${dlgHead(esc(nome), `Planilha de ${esc(mesLongo(mes))} · enviada em ${esc(dataBR(em))}${por ? " por " + esc(por) : ""}`)}
    <div id="spc-pl-corpo"><div class="empty">Lendo a planilha…</div></div>
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-ghost" onclick="closeDialog()">Fechar</button><a class="btn btn-primary" href="${baixar}" download>${icon("download")}Baixar planilha</a></div>`, "spc-pl-dlg");
  const corpo = $("#spc-pl-corpo");
  try {
    const r = await fetch(`/v2/comissoes/api/arquivos/${encodeURIComponent(id)}`, {credentials: "same-origin"});
    if (!r.ok) throw new Error(r.status === 404 ? "A planilha não foi encontrada." : "Não consegui abrir a planilha.");
    const ls = await cmpLerPlanilha(new File([await r.blob()], nome));
    if (!corpo.isConnected) return;
    const porSigla = new Map(DB.franquias.filter(f => f.sigla).map(f => [f.sigla.toUpperCase(), f]));
    corpo.innerHTML = `<div class="spc-pl-res"><span><b class="num">${ls.length}</b> linha${ls.length === 1 ? "" : "s"}</span><span>Bruto total <b class="num">${brl(sum(ls, l => l.bruto || 0))}</b></span></div>
      ${ls.length ? `<div class="tbl-wrap spc-pl-tab"><table class="compact"><thead><tr><th class="r">#</th><th>Sigla</th><th>Competência</th><th>Cliente</th><th>Contrato/apólice</th><th>Fornecedor</th><th>Parcela</th><th>Produto</th><th class="r">Bruto</th></tr></thead><tbody>
        ${ls.map((l, i) => `<tr><td class="r muted num">${i + 1}</td><td>${spcCelSigla(l.sigla, porSigla)}</td>
          <td>${l.competencia ? esc(mesMedio(l.competencia)) : '<span class="muted">—</span>'}</td><td>${esc(l.cliente) || '<span class="muted">—</span>'}</td><td class="num">${esc(l.contrato) || '<span class="muted">—</span>'}</td>
          <td>${esc(l.fornecedor) || '<span class="muted">—</span>'}</td><td class="num">${esc(l.parcela) || '<span class="muted">—</span>'}</td><td>${esc(l.produto) || '<span class="muted">—</span>'}</td><td class="r num">${l.bruto != null ? brl(l.bruto) : '<span class="muted">—</span>'}</td></tr>`).join("")}
      </tbody></table></div>` : `<div class="empty">A planilha não tem linhas com dados.</div>`}`;
  } catch (e) { if (corpo.isConnected) corpo.innerHTML = `<div class="note warn" style="margin:0">${icon("info")}<div>${esc(e.message)} Você ainda pode baixar o arquivo.</div></div>`; }
}

// Sigla da planilha com a unidade ligada a ela embaixo (ou "sem unidade")
const spcCelSigla = (sg, porSigla) => sg ? `<b>${esc(sg)}</b>${porSigla.get(sg) ? `<div class="muted" style="font-size:11.5px">${esc(porSigla.get(sg).codigo)} · ${esc(nomeUni(porSigla.get(sg)).split(" ")[0])}</div>` : `<div class="spc-pl-sem">sem unidade</div>`}` : '<span class="muted">—</span>';

// Comparativo entre planilhas: o usuário escolhe a planilha anterior e a atual (XLSX ou CSV) e a tela mostra as linhas que
// aparecem numa e não na outra. É feito só no navegador: nada é gravado. A identidade da linha é a mesma do "Adicionar ao mês"
// (spcChaveLinha); o que sobra dos dois lados com o mesmo contrato e parcela vira "Alterada", com os campos que mudaram.
const SPC_CMP_CAMPOS = [["sigla", "Sigla"], ["competencia", "Competência"], ["cliente", "Cliente"], ["contrato", "Contrato/apólice"], ["fornecedor", "Fornecedor"], ["parcela", "Parcela"], ["produto", "Produto"], ["bruto", "Bruto", "r"]];
const SPC_CMP_LADOS = {ant: "Planilha anterior", atu: "Planilha atual"};
function dlgCmpPlanilhas() {
  SPC.cmp = {ant: null, atu: null, aba: ""};
  openDialog(`${dlgHead("Comparativo entre planilhas", "Escolha a planilha anterior e a atual para ver as linhas que aparecem em uma e não aparecem na outra. A comparação é só na tela: nada é gravado.")}
    <div class="spc-cmp-arqs">${Object.keys(SPC_CMP_LADOS).map(k => `<div class="spc-cmp-slot" id="spc-cmp-${k}" role="button" tabindex="0" onclick="spcCmpEscolher('${k}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();spcCmpEscolher('${k}')}"
      ondragover="event.preventDefault();this.classList.add('arrasta')" ondragleave="this.classList.remove('arrasta')" ondrop="event.preventDefault();this.classList.remove('arrasta');spcCmpArquivo('${k}', event.dataTransfer.files[0])"></div>`).join("")}</div>
    <div id="spc-cmp-res"></div>
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, "spc-pl-dlg spc-cmp-dlg");
  Object.keys(SPC_CMP_LADOS).forEach(k => spcCmpSlot(k)); spcCmpRes();
}
function spcCmpSlot(k, carregando, erro) {
  const el = $("#spc-cmp-" + k); if (!el) return;
  const x = SPC.cmp[k];
  el.classList.toggle("ok", !!x && !carregando);
  el.innerHTML = `<div class="spc-cmp-lado">${k === "ant" ? "1" : "2"} · ${SPC_CMP_LADOS[k]}</div>${carregando ? `<div class="spc-cmp-vazio">${icon("file-spreadsheet")}<span>Lendo ${esc(carregando)}…</span></div>`
    : x ? `<div class="spc-cmp-arq">${icon("file-spreadsheet")}<div><b>${esc(x.nome)}</b><span class="muted"><span class="num">${x.linhas.length}</span> linha${x.linhas.length === 1 ? "" : "s"} · bruto <span class="num">${brl(sum(x.linhas, l => l.bruto || 0))}</span></span></div><span class="spc-cmp-trocar">${icon("refresh-cw")}Trocar</span></div>`
    : `<div class="spc-cmp-vazio">${icon("upload")}<span><b>Escolher arquivo</b> ou arraste aqui<br><span class="muted">XLSX ou CSV</span></span></div>`}${erro ? `<div class="err" style="margin-top:8px">${esc(erro)}</div>` : ""}`;
}
function spcCmpEscolher(k) {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".xlsx,.csv";
  inp.onchange = () => spcCmpArquivo(k, inp.files[0]);
  inp.click();
}
async function spcCmpArquivo(k, file) {
  if (!file || !SPC.cmp) return;
  if (file.size > 20 * 1024 * 1024) return spcCmpSlot(k, "", "A planilha passa de 20 MB.");
  spcCmpSlot(k, file.name);
  try {
    const linhas = await cmpLerPlanilha(file);
    if (!linhas.length) throw new Error("A planilha não tem linhas com dados.");
    if (!SPC.cmp) return;
    SPC.cmp[k] = {nome: file.name, linhas}; SPC.cmp.aba = "";
    spcCmpSlot(k);
  } catch (e) { spcCmpSlot(k, "", e.message); }
  spcCmpRes();
}
// Diferença entre as duas planilhas: iguais, só na atual, só na anterior e alteradas (mesmo contrato e parcela, outro dado)
function spcCmpDiff(ant, atu) {
  const livres = new Map(), usadas = new Set(), iguais = [], soAtu0 = [];
  ant.forEach((l, i) => { const k = spcChaveLinha(l); if (!livres.has(k)) livres.set(k, []); livres.get(k).push(i); });
  atu.forEach(l => { const f = livres.get(spcChaveLinha(l)); if (f && f.length) { usadas.add(f.shift()); iguais.push(l); } else soAtu0.push(l); });
  const soAnt0 = ant.filter((l, i) => !usadas.has(i));
  const ck = l => { const c = cmpContrato(l.contrato); return c ? c + "|" + String(l.parcela ?? "").trim() : ""; };
  const pool = new Map(), tirados = new Set(), alt = [], soAtu = [];
  soAnt0.forEach((l, i) => { const k = ck(l); if (!k) return; if (!pool.has(k)) pool.set(k, []); pool.get(k).push(i); });
  soAtu0.forEach(l => { const f = pool.get(ck(l)); if (ck(l) && f && f.length) { const i = f.shift(); tirados.add(i); alt.push({a: soAnt0[i], b: l}); } else soAtu.push(l); });
  return {iguais, soAtu, soAnt: soAnt0.filter((l, i) => !tirados.has(i)), alt};
}
const spcCmpVal = (c, v) => c === "bruto" ? (v == null ? "" : String(Math.round(v * 100))) : c === "cliente" ? cmpNorm(v) : c === "contrato" ? cmpContrato(v) : String(v ?? "").trim().toUpperCase();
const spcCmpTxt = (c, v) => c === "bruto" ? (v == null ? "" : brl(v)) : c === "competencia" ? (v ? mesMedio(v) : "") : String(v ?? "");
function spcCmpRes() {
  const box = $("#spc-cmp-res"), c = SPC.cmp; if (!box || !c) return;
  if (!c.ant || !c.atu) { box.innerHTML = `<div class="spc-cmp-dica">${icon("info")}<span>${!c.ant && !c.atu ? "Escolha as duas planilhas" : `Falta a ${c.ant ? "planilha atual" : "planilha anterior"}`} para ver a diferença.</span></div>`; return; }
  const d = spcCmpDiff(c.ant.linhas, c.atu.linhas);
  const grupos = [
    {k: "atu", t: "Só na planilha atual", s: "aparecem na atual e não na anterior", ls: d.soAtu, cls: "n", ic: "plus"},
    {k: "ant", t: "Só na planilha anterior", s: "estavam na anterior e não vieram na atual", ls: d.soAnt, cls: "s", ic: "minus"},
    {k: "alt", t: "Alteradas", s: "mesmo contrato e parcela, com outro dado", ls: d.alt, cls: "a", ic: "pencil"},
    {k: "igu", t: "Iguais nas duas", s: "a mesma linha nas duas planilhas", ls: d.iguais, cls: "i", ic: "check"},
  ];
  if (!c.aba || !grupos.some(g => g.k === c.aba)) c.aba = (grupos.find(g => g.ls.length) || grupos[0]).k;
  const g = grupos.find(x => x.k === c.aba), porSigla = new Map(DB.franquias.filter(f => f.sigla).map(f => [f.sigla.toUpperCase(), f]));
  const bruto = x => x.b ? x.b.bruto || 0 : x.bruto || 0;
  const cel = (cp, l) => cp === "sigla" ? spcCelSigla(l.sigla, porSigla) : spcCmpTxt(cp, l[cp]) ? (cp === "contrato" || cp === "parcela" || cp === "bruto" ? `<span class="num">${esc(spcCmpTxt(cp, l[cp]))}</span>` : esc(spcCmpTxt(cp, l[cp]))) : '<span class="muted">—</span>';
  const linha = (x, i) => g.k === "alt"
    ? `<tr><td class="r muted num">${i + 1}</td>${SPC_CMP_CAMPOS.map(([cp, , al]) => spcCmpVal(cp, x.a[cp]) === spcCmpVal(cp, x.b[cp]) ? `<td class="${al || ""}">${cel(cp, x.b)}</td>`
      : `<td class="${al || ""} spc-cmp-mud"><div class="spc-cmp-de" title="Planilha anterior">${esc(spcCmpTxt(cp, x.a[cp])) || "vazio"}</div><div class="spc-cmp-para" title="Planilha atual">${esc(spcCmpTxt(cp, x.b[cp])) || "vazio"}</div></td>`).join("")}</tr>`
    : `<tr><td class="r muted num">${i + 1}</td>${SPC_CMP_CAMPOS.map(([cp, , al]) => `<td class="${al || ""}">${cel(cp, x)}</td>`).join("")}</tr>`;
  box.innerHTML = `<div class="spc-cmp-quadros">${grupos.map(x => `<button type="button" class="spc-cmp-q q-${x.cls} ${x.k === c.aba ? "sel" : ""}" onclick="SPC.cmp.aba='${x.k}';spcCmpRes()">
      <span class="spc-cmp-qt">${icon(x.ic)}${x.t}</span><b class="num">${x.ls.length}</b><span class="spc-cmp-qs">${x.s}</span>${x.ls.length ? `<span class="spc-cmp-qb">bruto <span class="num">${brl(sum(x.ls, bruto))}</span></span>` : ""}</button>`).join("")}</div>
    ${!d.soAtu.length && !d.soAnt.length && !d.alt.length ? `<div class="spc-cmp-dica ok">${icon("circle-check")}<span>As duas planilhas têm as mesmas linhas.</span></div>` : ""}
    <div class="spc-cmp-tit"><b>${g.t}</b> <span class="muted">· ${g.ls.length} linha${g.ls.length === 1 ? "" : "s"}${g.k === "alt" ? " · em cada campo que mudou, em cima o valor da planilha anterior (riscado) e embaixo o da atual" : ""}</span></div>
    ${g.ls.length ? `<div class="tbl-wrap spc-pl-tab"><table class="compact"><thead><tr><th class="r">#</th>${SPC_CMP_CAMPOS.map(([, t, al]) => `<th class="${al || ""}">${t}</th>`).join("")}</tr></thead><tbody>${g.ls.map(linha).join("")}</tbody></table></div>`
      : `<div class="empty" style="padding:24px">Nenhuma linha neste grupo.</div>`}`;
}

/* janelas de pagamento do mês: uma sanfona por mês, com 4 janelas de até 4 arquivos */
const SPC_MAX = 4;
const SPC_JANELAS = [[1, "Janela 1 - Dia 15"], [2, "Janela 2 - Dia 20"], [3, "Janela 3 - Dia 25"], [4, "Janela 4 (excepcional) - Dia 29"]];
const spcJanNome = j => (SPC_JANELAS.find(x => x[0] === j) || [])[1] || "";
const spcCap = t => esc(t).replace(/^./, c => c.toUpperCase());
const spcPls = x => !x ? [] : x.planilhas && x.planilhas.length ? x.planilhas : [{arquivoId: x.arquivoId, arquivoNome: x.arquivoNome, n: x.n, novas: x.n, saiu: 0, criadoEm: x.criadoEm, criadoPor: x.criadoPor}];
const spcNaJanela = (x, j) => spcPls(x).filter(p => p.janela === j);
// do mês atual até o mais antigo com planilha (no mínimo o mês anterior), mais algum mês à frente que já tenha planilha
function spcMeses() {
  const com = SPC.lista.map(x => x.mes), ini = [...com, addM(MES_ATUAL, -1)].sort()[0], meses = new Set(com);
  for (let m = MES_ATUAL; m >= ini; m = addM(m, -1)) meses.add(m);
  return [...meses].sort().reverse();
}
function spcAlterna(mes) {
  const abre = !SPC.ab.has(mes); abre ? SPC.ab.add(mes) : SPC.ab.delete(mes);
  const b = document.querySelector(`[data-spj="${mes}"]`); if (!b) return;
  b.querySelector(".spj-abre").setAttribute("aria-expanded", abre); b.classList.toggle("aberta", abre); b.querySelector(".spj-corpo").hidden = !abre;
  if (abre) spcCarregaFranq(mes);
}
// Franqueados das planilhas do mês: a comissão de cada um por janela e no mês. Linha que veio em mais de um arquivo conta uma vez
// só, na janela do primeiro (a mesma regra da análise). Linha sem unidade fica numa linha à parte, para o total bater com os arquivos.
function spcPorFranq(x, reg) {
  const jan = new Map(spcPls(x).map(p => [p.id, p.janela || 0])), us = new Map();
  spcCruzar(reg).filter(r => r.l).forEach(r => {
    const k = r.f ? r.f.id : "", j = (r.l.pls || []).map(p => jan.get(p)).find(Boolean) || 0;
    if (!us.has(k)) us.set(k, {f: r.f || null, siglas: new Set(), n: 0, j: [0, 0, 0, 0, 0], tot: 0});
    const u = us.get(k), c = r.com || 0;
    u.n++; u.j[j] = r2(u.j[j] + c); u.tot = r2(u.tot + c);
    if (!r.f && r.l.sigla) u.siglas.add(r.l.sigla);
  });
  return [...us.values()].sort((a, b) => !a.f - !b.f || (a.f ? a.f.codigo.localeCompare(b.f.codigo, "pt-BR", {numeric: true}) : 0));
}
function spcTabFranq(x, reg) {
  const us = spcPorFranq(x, reg), cols = SPC_JANELAS.map(([j, nome]) => [j, `Janela ${j}`, nome.split(" - ")[1]]);
  if (us.some(u => u.j[0])) cols.unshift([0, "Sem janela", "a definir"]);
  const val = v => v ? brl(v) : '<span class="muted">—</span>', nf = us.filter(u => u.f).length;
  const cels = (js, tot) => cols.map(([j, t, d]) => `<td class="r num" data-label="${t} · ${d}">${val(js[j])}</td>`).join("") + `<td class="r num spj-fr-tot" data-label="Total no mês">${brl(tot)}</td>`;
  const quem = u => u.f ? `<div class="spc-an-uni">${avatarUni(u.f, "avatar-s")}<div><b>${esc(u.f.codigo)}</b><span class="muted">${esc(nomeUni(u.f))}</span></div></div>`
    : `<div class="spc-an-uni"><div><b>Sem unidade no sistema</b><span class="muted">${u.siglas.size ? "Sigla " + esc([...u.siglas].join(", ")) : "Linhas sem sigla"}</span></div></div>`;
  return `<div class="spj-fr-t"><b>${nf} franqueado${nf === 1 ? "" : "s"} nas planilhas</b><span>Comissão de cada um, pelo valor das planilhas (bruto × 0,79 × 0,65).</span></div>
    <div class="tbl-wrap"><table class="tbl-cards compact"><thead><tr><th>Franqueado</th>${cols.map(([, t, d]) => `<th class="r">${t}<span>${d}</span></th>`).join("")}<th class="r">Total no mês</th></tr></thead>
    <tbody>${us.map(u => `<tr><td>${quem(u)}</td>${cels(u.j, u.tot)}</tr>`).join("")}</tbody>
    <tfoot><tr><td>Total</td>${cels(cols.reduce((o, [j]) => (o[j] = r2(sum(us, u => u.j[j])), o), []), r2(sum(us, u => u.tot)))}</tr></tfoot></table></div>`;
}
// As linhas do mês são pesadas: só vêm quando a sanfona abre
async function spcCarregaFranq(mes) {
  const x = SPC.lista?.find(y => y.mes === mes), box = () => document.querySelector(`[data-spjf="${mes}"]`);
  if (!x || SPC.cache[x.id] && box()?.dataset.ok) return;
  let html; try { const reg = await spcRegDoMes(mes); if (!reg) return; html = spcTabFranq(x, reg); } catch (e) { html = `<p class="spj-vazia">Não deu para carregar os franqueados: ${esc(e.message)}</p>`; }
  const b = box(); if (b && SPC.lista?.includes(x)) { b.innerHTML = html; if (SPC.cache[x.id]) b.dataset.ok = "1"; }
}
function spcMesJanelas(mes) {
  const x = SPC.lista.find(y => y.mes === mes), pls = spcPls(x), ab = SPC.ab.has(mes), sem = pls.filter(p => !p.janela), usadas = SPC_JANELAS.filter(([j]) => spcNaJanela(x, j).length).length;
  const s = n => n === 1 ? "" : "s";
  return `<section class="spj-mes ${ab ? "aberta" : ""}" data-spj="${mes}">
    <div class="spj-top"><button type="button" class="spj-abre" aria-expanded="${ab}" aria-controls="spj-${mes}" onclick="spcAlterna('${mes}')"><span class="nf-seta">${icon("chevron-right")}</span>
        <span class="spj-tit"><b>${spcCap(mesLongo(mes))}</b><span>${x ? `${pls.length} arquivo${s(pls.length)}${usadas ? ` em ${usadas} janela${s(usadas)}` : ""} · ${x.n} linha${s(x.n)} · ${x.marcas} classificada${s(x.marcas)}` : "Nenhum arquivo ainda"}</span></span></button>
      ${x ? `<div class="spj-ac">${x.id === SPC.mesId ? `<span class="badge b-brand">Em análise</span>` : `<button class="btn btn-ghost btn-s" onclick="spcAbrir('${x.id}')">${icon("eye")}Abrir análise</button>`}
        ${isAdmin() ? `<button class="icon-btn" title="Excluir todas as planilhas deste mês" aria-label="Excluir as planilhas de ${esc(mesLongo(mes))}" onclick="spcExcluir('${x.id}')">${icon("trash-2")}</button>` : ""}</div>` : ""}</div>
    <div class="spj-corpo" id="spj-${mes}" ${ab ? "" : "hidden"}>
      ${sem.length ? `<div class="spj-sem"><div class="spj-sem-t">${icon("info")}<span><b>Sem janela definida.</b> ${sem.length === 1 ? "Este arquivo foi enviado" : "Estes arquivos foram enviados"} antes das janelas. Escolha a janela ${sem.length === 1 ? "dele" : "de cada um"}.</span></div>${sem.map(p => spcArquivo(x, p, true)).join("")}</div>` : ""}
      <div class="spj-grid">${SPC_JANELAS.map(([j, nome]) => { const ls = spcNaJanela(x, j), cheia = ls.length >= SPC_MAX;
        return `<div class="spj-jan"><div class="spj-jan-t"><b>${nome}</b><span class="num" aria-label="${ls.length} de ${SPC_MAX} arquivos">${ls.length}/${SPC_MAX}</span></div>
          ${ls.length ? `<div class="spj-arqs">${ls.map(p => spcArquivo(x, p)).join("")}</div>` : `<p class="spj-vazia">Nenhum arquivo</p>`}
          <button class="btn btn-ghost btn-s" onclick="spcEscolher('${mes}', ${j})" ${cheia ? `disabled title="A janela já tem ${SPC_MAX} arquivos"` : ""}>${icon("plus")}Adicionar arquivo</button></div>`; }).join("")}</div>
      ${x ? `<div class="spj-fr" data-spjf="${mes}" ${SPC.cache[x.id] ? 'data-ok="1"' : ""}>${SPC.cache[x.id] ? spcTabFranq(x, SPC.cache[x.id]) : '<p class="spj-vazia">Carregando os franqueados…</p>'}</div>` : ""}
    </div></section>`;
}
// um arquivo da janela: abre os dados lidos; o administrador exclui; sem janela, escolhe a janela
function spcArquivo(x, p, semJanela) {
  const nome = p.arquivoNome || "planilha", primeira = spcPls(x)[0] === p;
  return `<div class="spj-arq"><div class="spc-pl">${p.arquivoId ? `<button type="button" class="spc-arq" data-id="${esc(p.arquivoId)}" data-nome="${esc(nome)}" onclick="spcVerPlanilha(this.dataset.id, this.dataset.nome, '${x.mes}', '${esc(String(p.criadoEm).slice(0, 10))}', this.dataset.por)" data-por="${esc(p.criadoPor || "")}" title="Ver os dados de ${esc(nome)}">${icon("file-spreadsheet")}<span>${esc(nome)}</span></button>` : `<span class="muted">${esc(nome)}</span>`}
      <span class="spc-pl-info">${esc(dataBR(String(p.criadoEm).slice(0, 10)))}${p.criadoPor ? " · " + esc(p.criadoPor) : ""} · ${p.n} linha${p.n === 1 ? "" : "s"}${primeira ? "" : ` · <b class="spc-pl-n">${p.novas} nova${p.novas === 1 ? "" : "s"}</b>`}</span></div>
    ${semJanela && p.id ? `<select class="select spj-mover" aria-label="Janela de ${esc(nome)}" onchange="spcMover('${x.id}', '${p.id}', +this.value, this)"><option value="">Escolher janela</option>${SPC_JANELAS.map(([j, n]) => `<option value="${j}" ${spcNaJanela(x, j).length >= SPC_MAX ? "disabled" : ""}>${n}</option>`).join("")}</select>` : ""}
    ${isAdmin() && p.id ? `<button class="icon-btn" title="Excluir este arquivo" aria-label="Excluir ${esc(nome)}" onclick="spcExcluirArquivo('${x.id}', '${p.id}')">${icon("trash-2")}</button>` : ""}</div>`;
}
async function spcMover(id, pid, janela, sel) {
  if (!janela) return;
  sel.disabled = true;
  try { await api("PUT", `/splitc/${id}/planilhas/${pid}`, {janela}); } catch (e) { sel.disabled = false; sel.value = ""; return toast(e.message, true); }
  SPC.lista = null; await spcRedesenha(); toast(`Arquivo na ${spcJanNome(janela)}`);
}
function spcExcluirArquivo(id, pid) {
  const x = SPC.lista.find(y => y.id === id), p = x && spcPls(x).find(y => y.id === pid); if (!p) return;
  confirmar(`Excluir ${esc(p.arquivoNome || "a planilha")}?`, `As linhas de ${esc(mesLongo(x.mes))} que só vieram neste arquivo saem da análise, com a classificação delas. As outras continuam.`, "Excluir", async btn => {
    btn.disabled = true;
    try { await api("DELETE", `/splitc/${id}/planilhas/${pid}`); } catch (e) { btn.disabled = false; return toast(e.message, true); }
    closeDialog(); SPC.lista = null; delete SPC.cache[id]; await spcRedesenha(); toast("Arquivo excluído");
  });
}

/* tela */
async function telaComparativo() {
  if (!SPC.lista) {
    shell("comparativo", `<div class="page-head"><div><h1>Comparativo SplitC</h1></div></div><div class="card"><div class="empty">Carregando as planilhas…</div></div>`);
    try { SPC.lista = await api("GET", "/splitc"); } catch (e) { $(".card .empty").textContent = e.message; return; }
  }
  if (!SPC.analises) { try { SPC.analises = await api("GET", "/splitc-analises"); } catch (e) { SPC.analises = []; toast(e.message, true); } }
  if (SPC.mesId === undefined || (SPC.mesId && !SPC.lista.some(x => x.id === SPC.mesId))) { SPC.mesId = SPC.lista[0]?.id || null; SPC.unidade = ""; SPC.filtro = ""; }
  if (SPC.mesId && !SPC.cache[SPC.mesId]) { try { SPC.cache[SPC.mesId] = await api("GET", "/splitc/" + SPC.mesId); } catch (e) { toast(e.message, true); } }
  const reg = SPC.mesId ? SPC.cache[SPC.mesId] : null;
  if (!SPC.ab) SPC.ab = new Set([reg ? reg.mes : MES_ATUAL]); // começa com o mês em análise aberto
  shell("comparativo", `
    <div class="page-head"><div><h1>Comparativo SplitC</h1><p class="muted">Suba as planilhas do SplitC de cada janela de pagamento e confira, unidade por unidade, se cada apólice aparece no sistema e na planilha.</p></div>
      <div style="display:flex;gap:10px;flex-wrap:wrap"><button class="btn btn-ghost" onclick="dlgComoFunciona()">${icon("info")}Como funciona</button><button class="btn btn-primary" onclick="spcEscolher()">${icon("upload")}Subir planilha do mês</button><button class="btn btn-ghost" onclick="dlgCmpPlanilhas()">${icon("arrow-left-right")}Comparativo entre planilhas</button></div></div>
    <div class="card">
      <div class="card-head"><div><h2>Janelas de pagamento mensal</h2><div class="muted" style="font-size:13px">Abra o mês e coloque as planilhas em cada janela: até ${SPC_MAX} arquivos por janela. Todas as janelas do mês entram na mesma análise.</div></div></div>
      <div class="spj">${spcMeses().map(spcMesJanelas).join("")}</div>
    </div>
    ${spcCardAnalises()}
    ${reg ? spcAnalise(reg) : ""}`);
  SPC.ab.forEach(spcCarregaFranq);
}
const spcTrocaMes = id => { SPC.mesId = id; SPC.filtro = ""; return spcRedesenha(); };
const spcAbrir = id => { SPC.mesId = id; SPC.unidade = ""; SPC.filtro = ""; return telaComparativo(); };
// redesenha sem perder a rolagem da página
const spcRedesenha = async () => { const y = window.scrollY; await telaComparativo(); window.scrollTo(0, y); };
const SPC_FILTROS = {
  ok: ["Nos dois lugares", r => r.cruz === "ok"], sis: ["Apenas no sistema", r => r.cruz === "sis"], semp: ["Sem parcela no mês", r => r.cruz === "semp"], plan: ["Apenas na planilha", r => r.cruz === "plan"],
  vdiv: ["Valor divergente", r => r.valor === "div"], pend: ["A classificar", r => !r.marca],
};
// Coluna "Bruto e Comissão (Sistema)" de uma linha só da planilha: com a apólice numa venda, "Criar parcela" (o bruto da
// planilha no mês da linha); sem venda com essa apólice, só o aviso em vermelho
function spcSemSistema(r, i) {
  if (r.cruz !== "plan" && r.cruz !== "semp") return '<span class="muted">—</span>';
  if (!r.venda) return '<span class="spc-nao-cad">Apólice não cadastrada</span>';
  if (!r.l || !(r.l.bruto > 0)) return '<span class="muted">—</span>';
  return `<button class="btn btn-ghost btn-s" onclick="spcCriarParcela(${i})">${icon("plus")}Criar parcela</button>`;
}
function spcCriarParcela(i) {
  const r = SPC.vis[i]; if (!r || !r.venda || !r.l) return;
  const v = r.venda, f = franqById(v.franquiaId), d = divide(r2(r.l.bruto * (1 - (prodById(v.produtoId)?.imposto ?? 21) / 100)), v.pct, masterPctDe(DB, v.franquiaId));
  openDialog(`${dlgHead("Criar parcela", `${esc(v.cliente)} · apólice ${esc(v.numeroApolice || r.l.contrato)}`)}
    <p style="margin:0 0 14px">A venda ${f ? `da unidade <b>${esc(f.codigo)}</b> ` : ""}ganha uma parcela de fechamento em <b>${esc(mesLongo(r.mes))}</b>, com o bruto da planilha. As outras parcelas da venda não mudam.</p>
    <div class="spc-dlg-vals"><div><span class="muted">Faturamento bruto</span><b class="num">${brl(r.l.bruto)}</b></div><div><span class="muted">Comissão da unidade (${pctf(v.pct)})</span><b class="num">${brl(d.rep)}</b></div></div>
    <div class="dialog-foot" style="margin-top:18px"><button class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" onclick="spcConfirmaParcela(${i}, this)">${icon("plus")}Criar parcela</button></div>`);
}
async function spcConfirmaParcela(i, btn) {
  const r = SPC.vis[i]; if (!r) return;
  btn.disabled = true;
  try { await api("POST", `/vendas/${encodeURIComponent(r.venda.id)}/parcela`, {mes: r.mes, bruto: r.l.bruto}); await recarregar(); }
  catch (e) { btn.disabled = false; return toast(e.message, true); }
  closeDialog(); await spcRedesenha();
  toast(`Parcela de ${mesLongo(r.mes)} criada`);
}
// "Análises solicitadas": cada "Solicitar análise" grava o retrato das linhas da unidade classificadas como Divergente no mês
// (vendaId, ou os dados da planilha quando a apólice não está no sistema, e o motivo) e baixa o PDF no modelo do documento de
// análise de Vendas (mês = mês da planilha; o motivo vira o texto de cada venda). A lista fica no Comparativo SplitC.
const spcItensAnalise = rows => rows.map(r => r.venda ? {vendaId: r.venda.id, comentario: r.marca.motivo || ""}
  : {plan: {cliente: r.l?.cliente || "", contrato: r.l?.contrato || "", fornecedor: r.l?.fornecedor || "", produto: r.l?.produto || "", bruto: r.l?.bruto ?? null}, comentario: r.marca.motivo || ""});
const spcPdfAnalise = a => { const f = franqById(a.franquiaId);
  return salvaPdf(htmlPdfAnalise({franquiaId: a.franquiaId, mes: a.mes, itens: a.itens, origem: "splitc"}), `analise-splitc-unidade-${f?.codigo || "x"}-${a.mes}.pdf`); };
function spcCardAnalises() {
  const ls = (SPC.analises || []).filter(a => franqById(a.franquiaId));
  return `<div class="card">
    <div class="card-head"><div><h2>Análises solicitadas</h2><div class="muted" style="font-size:13px">Cada solicitação reúne as linhas da unidade classificadas como Divergente no mês, com o motivo de cada uma, e gera o PDF de análise.</div></div>
      <button class="btn btn-primary" onclick="dlgSolicitarAnalise()"${SPC.lista && SPC.lista.length ? "" : ' disabled title="Suba a planilha do mês primeiro"'}>${icon("file-text")}Solicitar análise</button></div>
    ${ls.length ? `<div class="tbl-wrap"><table class="tbl-cards compact spc-an"><thead><tr><th>Mês</th><th>Unidade</th><th class="r">Linhas divergentes</th><th>Solicitada em</th><th></th></tr></thead><tbody>
    ${ls.map(a => { const f = franqById(a.franquiaId), n = a.itens.length;
      return `<tr><td data-label="Mês"><b style="color:var(--text-strong)">${esc(mesLongo(a.mes))}</b></td>
      <td data-label="Unidade"><div class="spc-an-uni">${avatarUni(f, "avatar-s")}<div><b>${esc(uniLabel(f))}</b><span class="muted">${esc(f.responsavel || nomeUni(f))}</span></div></div></td>
      <td class="r num" data-label="Linhas divergentes">${n}</td>
      <td data-label="Solicitada em">${esc(dataBR(String(a.criadoEm).slice(0, 10)))}${a.criadoPor ? `<div class="muted" style="font-size:12px">${esc(a.criadoPor)}</div>` : ""}</td>
      <td class="r" style="white-space:nowrap"><button class="btn btn-ghost btn-s" onclick="spcBaixarAnalise('${a.id}', this)">${icon("download")}Baixar PDF</button>
        <button class="icon-btn" title="Excluir a análise" aria-label="Excluir a análise de ${esc(uniLabel(f))} em ${esc(mesLongo(a.mes))}" onclick="spcExcluirAnalise('${a.id}')">${icon("trash-2")}</button></td></tr>`; }).join("")}
    </tbody></table></div>` : `<div class="empty">Nenhuma análise solicitada ainda. Classifique as linhas como <b>Divergente</b> na análise do mês e use <b>Solicitar análise</b>.</div>`}
  </div>`;
}
// linhas Divergente de cada unidade no mês (Map unidade → linhas)
async function spcDivergentes(m) {
  const reg = await spcRegDoMes(m), mp = new Map();
  if (reg) spcCruzar(reg).forEach(r => { if (r.f?.id && r.marca?.situacao === "divergente") { if (!mp.has(r.f.id)) mp.set(r.f.id, []); mp.get(r.f.id).push(r); } });
  return mp;
}
let SPC_SOL = null;
async function dlgSolicitarAnalise() {
  const meses = (SPC.lista || []).map(x => x.mes);
  if (!meses.length) return toast("Suba a planilha do mês primeiro.", true);
  const mes = SPC.reg && meses.includes(SPC.reg.mes) ? SPC.reg.mes : meses[0];
  SPC_SOL = {mes, uni: SPC.unidade && SPC.unidade !== "_sem" ? SPC.unidade : "", div: null};
  openDialog(`${dlgHead("Solicitar análise", "Escolha o mês e a unidade. Entram as linhas da unidade classificadas como Divergente, com o motivo de cada uma.")}
    <div class="grid2"><div class="field"><label for="sa-mes">Mês da planilha</label><select id="sa-mes" onchange="spcSolMes(this.value)">${meses.map(m => `<option value="${m}"${m === mes ? " selected" : ""}>${esc(mesLongo(m))}</option>`).join("")}</select></div>
      <div class="field"><label for="sa-uni">Unidade</label><select id="sa-uni" onchange="SPC_SOL.uni=this.value;spcSolDesenha()" disabled><option>Carregando…</option></select></div></div>
    <div id="sa-corpo" style="margin-top:14px"><div class="empty">Conferindo as classificações do mês…</div></div>
    <div class="dialog-foot" style="margin-top:18px"><button class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" id="sa-ok" onclick="spcConfirmaAnalise(this)" disabled>${icon("file-text")}Solicitar análise</button></div>`, "wide");
  await spcSolMes(mes);
}
async function spcSolMes(m) {
  SPC_SOL.mes = m; SPC_SOL.div = null; spcSolDesenha();
  try { const div = await spcDivergentes(m); if (SPC_SOL.mes !== m) return; SPC_SOL.div = div; }
  catch (e) { if (SPC_SOL.mes === m) { SPC_SOL.div = new Map(); toast(e.message, true); } }
  spcSolDesenha();
}
function spcSolDesenha() {
  const sel = $("#sa-uni"), corpo = $("#sa-corpo"), ok = $("#sa-ok"); if (!sel || !corpo) return;
  const div = SPC_SOL.div;
  if (!div) { sel.disabled = true; corpo.innerHTML = `<div class="empty">Conferindo as classificações do mês…</div>`; ok.disabled = true; return; }
  const unis = [...div.keys()].map(franqById).filter(Boolean).sort((a, b) => a.codigo.localeCompare(b.codigo));
  if (!unis.length) { sel.innerHTML = `<option value="">Nenhuma unidade com Divergente</option>`; sel.disabled = true; ok.disabled = true;
    corpo.innerHTML = `<div class="empty">Nenhuma linha de ${esc(mesLongo(SPC_SOL.mes))} está classificada como Divergente.</div>`; return; }
  if (!div.has(SPC_SOL.uni)) SPC_SOL.uni = unis.length === 1 ? unis[0].id : (div.has(SPC_SOL.uni) ? SPC_SOL.uni : "");
  sel.disabled = false;
  sel.innerHTML = `<option value="">Escolha a unidade</option>` + unis.map(f => { const q = div.get(f.id).length; return `<option value="${f.id}"${f.id === SPC_SOL.uni ? " selected" : ""}>${esc(uniLabel(f))} · ${esc(f.responsavel || nomeUni(f))} (${q} divergente${q === 1 ? "" : "s"})</option>`; }).join("");
  const rows = SPC_SOL.uni ? div.get(SPC_SOL.uni) : null;
  ok.disabled = !rows;
  if (!rows) { corpo.innerHTML = `<div class="empty">Escolha a unidade para ver as linhas que entram na análise.</div>`; return; }
  const ja = (SPC.analises || []).filter(a => a.franquiaId === SPC_SOL.uni && a.mes === SPC_SOL.mes);
  corpo.innerHTML = `${ja.length ? `<div class="note" style="margin:0 0 12px">${icon("info")}<div>Esta unidade já tem ${ja.length === 1 ? "uma análise solicitada" : `${ja.length} análises solicitadas`} em ${esc(mesLongo(SPC_SOL.mes))} (${esc(dataBR(String(ja[0].criadoEm).slice(0, 10)))}). Uma nova solicitação fica registrada à parte.</div></div>` : ""}
    <div class="tbl-wrap"><table class="tbl compact"><thead><tr><th>Cliente</th><th>Contrato/apólice</th><th>Motivo da divergência</th></tr></thead><tbody>
    ${rows.map(r => `<tr><td><b>${esc(r.venda?.cliente || r.l?.cliente || "Cliente sem nome")}</b>${r.venda ? "" : `<div class="spc-nao-cad" style="font-size:12px">Apólice não cadastrada</div>`}</td>
      <td class="num">${esc(r.venda?.numeroApolice || r.l?.contrato || "—")}</td><td style="white-space:normal">${esc(r.marca.motivo || "—")}</td></tr>`).join("")}
    </tbody></table></div>`;
}
async function spcConfirmaAnalise(btn) {
  const rows = SPC_SOL?.div?.get(SPC_SOL.uni); if (!rows || !rows.length) return;
  btn.disabled = true;
  let a;
  try { a = await api("POST", "/splitc-analises", {mes: SPC_SOL.mes, franquiaId: SPC_SOL.uni, itens: spcItensAnalise(rows)}); }
  catch (e) { btn.disabled = false; return toast(e.message, true); }
  SPC.analises = [a, ...(SPC.analises || [])];
  closeDialog(); await spcRedesenha();
  toast("Análise solicitada. Gerando o PDF…");
  try { await spcPdfAnalise(a); toast("PDF baixado"); } catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
}
async function spcBaixarAnalise(id, btn) {
  const a = (SPC.analises || []).find(x => x.id === id); if (!a) return;
  btn.disabled = true; toast("Gerando PDF…");
  try { await spcPdfAnalise(a); toast("PDF baixado"); }
  catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
  finally { if (btn.isConnected) btn.disabled = false; }
}
function spcExcluirAnalise(id) {
  const a = (SPC.analises || []).find(x => x.id === id), f = a && franqById(a.franquiaId); if (!a) return;
  confirmar(`Excluir a análise de ${f ? uniLabel(f) : "unidade"} em ${mesLongo(a.mes)}?`, "A solicitação sai da lista. As classificações do mês e as vendas não mudam.", "Excluir",
    async btn => { btn.disabled = true;
      try { await api("DELETE", "/splitc-analises/" + id); } catch (e) { btn.disabled = false; return toast(e.message, true); }
      SPC.analises = SPC.analises.filter(x => x.id !== id); closeDialog(); await spcRedesenha(); toast("Análise excluída"); });
}
// "Baixar demonstrativo do mês": PDF para o franqueado com as parcelas da unidade classificadas como Confere
// (cliente, produto, fornecedor, parcela ou vitalício e comissão), com o total a receber em destaque. Nada é gravado.
function spcItemDemo(r) {
  const v = r.venda, l = r.l, s = r.s, cat = v ? prodById(v.produtoId)?.nome || "" : "";
  const fNome = (r.cruz !== "plan" ? v?.fornecedor : l?.fornecedor) || l?.fornecedor || "";
  const parcela = s ? (s.pc?.tipo === "recorrencia" ? "Vitalício" : `Parcela ${s.n || "—"}/${s.de}`) : l && /\d/.test(l.parcela || "") ? `Parcela ${l.parcela}` : "—";
  return {cliente: v?.cliente || l?.cliente || "Cliente sem nome", cat, produto: v?.produtoParceiro || l?.produto || "", fornecedor: fNome,
    parcela, rec: s?.pc?.tipo === "recorrencia", com: s ? s.rep : (r.com || 0)};
}
function htmlPdfDemonstrativo(fid, mes, itens) {
  const f = franqById(fid), mesNome = MESES_L[+mes.slice(5) - 1], ref = `${mesNome} de ${mes.slice(0, 4)}`, n = itens.length, tot = r2(sum(itens, i => i.com));
  const nome = f.responsavel || nomeUni(f);
  const logo = nome => { const fo = (DB.fornecedores || []).find(x => x.nome.toLowerCase() === nome.toLowerCase()) || {nome};
    return logoSrc(fo) ? `<img class="an-pdf-logo" src="${logoSrc(fo)}" alt="">` : `<span class="an-pdf-logo sem">${esc(iniciais(fo.nome))}</span>`; };
  return `<div class="pdf-rel pdf-pag an-pdf dm-pdf">
    <div class="pr-head"><img src="${LOGO_BRANCO}" alt="best Franquias"><div class="pr-head-t"><div class="pr-over">Comissões do mês</div><div class="pr-tit">Demonstrativo de comissões</div></div></div>
    <div class="pr-id">
      <div class="pr-quem">${fotoPdf(f)}<div><div class="pr-over pr-muted">Franqueado</div><div class="pr-nome">${esc(nome)}</div><span class="pr-pill">${esc(uniLabel(f))}${f.sigla ? " · " + esc(f.sigla) : ""}</span></div></div>
      <div class="pr-ref"><div><span>Mês</span><b>${mesNome}</b></div><div><span>Ano</span><b>${mes.slice(0, 4)}</b></div></div>
    </div>
    <div class="pg-hero dm-hero pdf-avoid">
      <div class="pg-val"><span>Total a receber em ${esc(ref)}</span><b class="num">${brl(tot)}</b><small>Comissão de ${n} parcela${n === 1 ? "" : "s"} conferida${n === 1 ? "" : "s"}</small></div>
      <div class="pg-cnpj"><span>${esc(nome)}</span><b>${esc(uniLabel(f))}</b><small>${f.nome ? esc(f.nome) + " · " : ""}parcelas conferidas entre o sistema e o SplitC</small></div>
    </div>
    <p class="pg-intro">${esc(nome.split(/\s+/)[0])}, este é o detalhamento das comissões de ${esc(ref)} da ${esc(uniLabel(f))}: cada parcela conferida, com o cliente, o produto, o fornecedor e o valor da sua comissão.</p>
    <div class="pr-sec">Parcelas do mês</div>
    <table class="pr-dt dm-tab"><thead><tr><th>Cliente</th><th>Produto</th><th>Fornecedor</th><th>Parcela</th><th class="r">Comissão</th></tr></thead><tbody>
      ${itens.map(i => `<tr><td><b>${esc(i.cliente)}</b>${i.cat ? `<small>${esc(i.cat)}</small>` : ""}</td><td>${i.produto ? esc(i.produto) : '<span class="pr-muted">—</span>'}</td>
        <td>${i.fornecedor ? `<span class="an-pdf-forn">${logo(i.fornecedor)}${esc(i.fornecedor)}</span>` : '<span class="pr-muted">—</span>'}</td>
        <td class="dm-parc">${i.rec ? `<span class="dm-vit">Vitalício</span>` : esc(i.parcela)}</td><td class="r num"><b>${brl(i.com)}</b></td></tr>`).join("")}
      <tr class="hl tot"><td colspan="4">Total a receber · ${n} parcela${n === 1 ? "" : "s"}</td><td class="r num">${brl(tot)}</td></tr>
    </tbody></table>
    <div class="pr-foot">Gerado em ${dataLonga(HOJE)} · Best Franquias</div>
  </div>`;
}
async function spcDemonstrativo(btn) {
  const reg = SPC.reg, f = SPC.unidade && SPC.unidade !== "_sem" ? franqById(SPC.unidade) : null;
  if (!reg) return;
  if (!f) return toast("Escolha a unidade no filtro para baixar o demonstrativo.", true);
  const itens = (SPC.daUni || []).filter(r => r.marca && r.marca.situacao === "confere").map(spcItemDemo)
    .sort((a, b) => cmpNorm(a.cliente).localeCompare(cmpNorm(b.cliente)));
  if (!itens.length) return toast("Nenhuma parcela desta unidade está classificada como Confere.", true);
  btn.disabled = true; toast("Gerando PDF…");
  try { await salvaPdf(htmlPdfDemonstrativo(f.id, reg.mes, itens), `demonstrativo-unidade-${f.codigo}-${reg.mes}.pdf`); toast("PDF baixado"); }
  catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
  finally { if (btn.isConnected) btn.disabled = false; }
}
// "Solicitar nota ao franqueado" no Comparativo SplitC: mês e unidade são os da tela (sem unidade, não baixa)
async function spcSolicitarNota(btn) {
  const reg = SPC.reg, f = SPC.unidade && SPC.unidade !== "_sem" ? franqById(SPC.unidade) : null;
  if (!reg) return;
  if (!f) return toast("Escolha a unidade no filtro para solicitar a nota.", true);
  const d = dadosNotaSplitc(f.id, reg);
  if (!d.ls.length) return toast("Nenhuma parcela desta unidade está classificada como Confere.", true);
  btn.disabled = true; toast("Gerando PDF…");
  try { await salvaPdf(htmlPdfRelatorio(d), nomeSolicitacao("da nota de faturamento", f, reg.mes)); toast(d.semCnpj ? `PDF baixado. ${d.semCnpj} parcela${d.semCnpj > 1 ? "s" : ""} sem CNPJ para a nota fiscal na venda.` : "PDF baixado"); }
  catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
  finally { if (btn.isConnected) btn.disabled = false; }
}
function spcAnalise(reg) {
  const todas = spcCruzar(reg), codigo = f => f ? "0" + f.codigo : "1"; // linhas sem unidade por último
  const unis = [...new Map(todas.filter(r => r.f).map(r => [r.f.id, r.f])).values()].sort((a, b) => a.codigo.localeCompare(b.codigo));
  const temSem = todas.some(r => !r.f);
  if (SPC.unidade && SPC.unidade !== "_sem" && !unis.some(f => f.id === SPC.unidade)) SPC.unidade = "";
  const daUni = todas.filter(r => !SPC.unidade || (SPC.unidade === "_sem" ? !r.f : r.f?.id === SPC.unidade));
  const vis = daUni.filter(SPC.filtro ? SPC_FILTROS[SPC.filtro][1] : () => true)
    .sort((a, b) => codigo(a.f).localeCompare(codigo(b.f)) || cmpNorm(a.venda?.cliente || a.l?.cliente).localeCompare(cmpNorm(b.venda?.cliente || b.l?.cliente)));
  SPC.vis = vis; SPC.reg = reg; SPC.daUni = daUni;
  const totSis = sum(daUni.filter(r => r.s && r.s.status !== "nao_pago"), r => r.s.rep), totPlan = sum(daUni.filter(r => r.l), r => r.com || 0);
  // B - bruto e C - comissão; no sistema também L - líquido (antes da comissão) e R - royalties (depois), nessa ordem
  // B e C nas duas colunas: verde e negrito quando batem com a outra coluna (até CMP_TOL), vermelho e negrito quando não
  const cor = (a, x) => a == null || x == null ? "" : Math.abs(a - x) <= CMP_TOL ? "v-ok" : "v-div";
  const bc = (b, c, liq, ob, oc) => liq == null ? `<div class="spc-bc"><span class="${cor(b, ob)}">B - ${brl(b)}</span><span class="${cor(c, oc)}">C - ${brl(c)}</span></div>`
    : `<div class="spc-bc spc-vals">${[["B", b, ob], ["L", liq], ["C", c, oc], ["R", r2(liq - c)]].map(([k, v, o]) => `<span class="${cor(v, o)}" data-tip="${esc(SPC_LETRAS[k])}">${k} - ${brl(v)}</span>`).join("")}</div>`;
  const linha = (r, i) => {
    // embaixo do cliente vai a categoria da venda; o produto do parceiro tem coluna própria (abre a regra, como em Vendas)
    const l = r.l, s = r.s, v = r.venda, cat = v ? prodById(v.produtoId)?.nome || "" : "";
    // contrato/apólice e fornecedor: do sistema quando a linha ligou a uma venda (ou só está no sistema); da planilha em "Apenas na planilha"
    const doSis = r.cruz !== "plan", ct = (doSis ? v?.numeroApolice : l?.contrato) || l?.contrato || "", m = r.marca, sit = m ? m.situacao : "";
    const fNome = (doSis ? v?.fornecedor : l?.fornecedor) || "", fCad = fNome ? (DB.fornecedores || []).find(x => cmpNorm(x.nome) === cmpNorm(fNome)) : null;
    const parc = s ? `Parcela ${s.n || "—"}/${s.de}` : l && /\d/.test(l.parcela || "") ? `Parcela ${esc(l.parcela)}` : "";
    return `<tr>
      ${r.f ? celUnidade(r.f, true, true) : `<td><span class="muted">Sem unidade</span><div class="uni-sigla" title="Sigla da planilha">${esc(l?.sigla || "Sem sigla")}</div></td>`}
      <td class="spc-cli">${v ? `<button type="button" class="link-btn" onclick="dlgParcelas('${v.id}')" title="Ver as parcelas desta venda">${esc(v.cliente || "—")}</button>` : esc(l?.cliente || "—")}
        ${cat ? `<div class="spc-sub prod spc-cat"><span class="dot" style="background:${prodById(v.produtoId).cor}"></span><span>${esc(cat)}</span></div>` : ""}
        ${v && l && l.cliente && cmpNorm(l.cliente) !== cmpNorm(v.cliente) ? `<div class="spc-sub">planilha: ${esc(l.cliente)}</div>` : ""}
        ${r.outraUni ? `<div class="spc-sub spc-alerta">sigla na planilha: ${esc(l.sigla)}</div>` : ""}</td>
      <td class="spc-forn">${fNome ? `<span class="forn-cel">${fCad ? logoForn(fCad, "logo-forn logo-forn-s") : ""}<span>${esc(fNome)}</span></span>` : '<span class="muted">—</span>'}</td>
      ${v ? celProdParc(v).replace('<td class="prod-parc">', '<td class="prod-parc spc-prod">') : `<td class="spc-prod">${l?.produto ? `<span class="muted">${esc(l.produto)}</span>` : '<span class="muted">—</span>'}</td>`}
      <td class="spc-ct"><span class="num">${ct ? esc(ct) : '<span class="muted">—</span>'}</span>${parc ? `<div class="spc-sub">${parc}</div>` : ""}${l && l.competencia && l.competencia !== reg.mes ? `<div class="spc-sub spc-alerta">competência ${mesMedio(l.competencia)}</div>` : ""}${l?.entrou ? `<div class="spc-sub spc-nova" title="Linha que entrou com a planilha ${esc(l.entrou)}">entrou em ${esc(l.entrou)}</div>` : ""}</td>
      <td class="num spc-dt">${v && v.data ? dataBR(v.data) : '<span class="muted">—</span>'}</td>
      <td>${r.cruz === "ok" ? `<span class="spc-ok" title="A apólice tem parcela de ${mesLongo(r.mes)} no sistema e está na planilha">${icon("circle-check")}<span class="sr-only">Nos dois lugares</span></span>`
        : r.cruz === "sis" ? `<span class="badge b-brand">Apenas no sistema</span>`
        : r.cruz === "semp" ? `<button type="button" class="badge b-late cmp-badge-btn spc-semp" onclick="spcDlgPlan(${i})" title="A apólice está no sistema: ver o motivo">${r.repetida ? "Repetida na planilha" : "Sem parcela no mês"}</button>`
        : `<button type="button" class="badge b-late cmp-badge-btn" onclick="spcDlgPlan(${i})" title="Ver o motivo">Apenas na planilha</button>`}</td>
      <td class="r">${s ? bc(s.bruto, s.rep, s.liquido, l?.bruto, l && l.bruto != null ? r.com : null) + (s.status === "nao_pago" ? `<div class="spc-sub spc-alerta">parcela não paga</div>` : "") : spcSemSistema(r, i)}</td>
      <td class="r">${l && l.bruto != null ? bc(l.bruto, r.com, null, s?.bruto, s?.rep) : '<span class="muted">—</span>'}</td>
      <td>${r.valor === "igual" ? `<span class="badge b-ok">Igualado</span>` : r.valor === "div" ? `<span class="badge b-off">Divergente</span>` : '<span class="muted">—</span>'}</td>
      <td class="spc-class"><div class="spc-class-in"><select class="select spc-cl spc-cl-${sit || "pend"}" aria-label="Classificação" onchange="spcClassificar(${i},this.value)">
          <option value="" ${sit ? "" : "selected"}>A classificar</option><option value="confere" ${sit === "confere" ? "selected" : ""}>Confere</option><option value="divergente" ${sit === "divergente" ? "selected" : ""}>Divergente</option></select>
        ${sit === "divergente" ? `<button type="button" class="spc-mot" onclick="spcDlgMotivo(${i})" title="${esc(m.motivo)}" aria-label="Ver e editar o motivo da divergência">${icon("message-square-text")}</button>` : ""}</div></td></tr>`;
  };
  return `<div class="card cmp-det">
    <div class="card-head spc-head"><div><div class="overline">Análise</div><h2>${esc(mesLongo(reg.mes))}</h2></div>
      <div class="cmp-acoes"><button class="btn btn-ghost" onclick="spcSolicitarNota(this)" title="Baixar o PDF de solicitação de nota com as parcelas desta unidade classificadas como Confere">${icon("file-text")}Solicitar nota ao franqueado</button><button class="btn btn-ghost" onclick="spcDemonstrativo(this)" title="Baixar o PDF com as parcelas desta unidade classificadas como Confere">${icon("download")}Baixar demonstrativo do mês</button></div></div>
    <div class="spc-filtro"><select class="select spc-mes-sel" id="spc-mes-a" aria-label="Mês da análise" onchange="spcTrocaMes(this.value)">${(SPC.lista || []).map(x => `<option value="${x.id}" ${x.id === reg.id ? "selected" : ""}>${esc(mesLongo(x.mes).replace(/^./, c => c.toUpperCase()))}</option>`).join("")}</select><select class="select" id="spc-uni" aria-label="Unidade" onchange="SPC.unidade=this.value;SPC.filtro='';spcRedesenha()"><option value="">Todas as unidades (${unis.length})</option>${unis.map(f => `<option value="${f.id}" ${f.id === SPC.unidade ? "selected" : ""}>${esc(f.codigo)} · ${esc(nomeUni(f))}${f.sigla ? " · " + esc(f.sigla) : ""}</option>`).join("")}${temSem ? `<option value="_sem" ${SPC.unidade === "_sem" ? "selected" : ""}>Linhas sem unidade (sigla não cadastrada)</option>` : ""}</select></div>
    <div class="cmp-tiles spc-tiles">
      ${Object.entries(SPC_FILTROS).map(([k, [rot, fn]]) => `<button type="button" class="cmp-tile t-${k} ${SPC.filtro === k ? "on" : ""}" onclick="SPC.filtro=SPC.filtro==='${k}'?'':'${k}';spcRedesenha()"><small>${rot}</small><b class="num">${daUni.filter(fn).length}</b></button>`).join("")}
      <div class="cmp-tile t-tot"><small>Comissão do mês</small><span>Sistema <b class="num">${brl(totSis)}</b></span><span>SplitC <b class="num">${brl(totPlan)}</b></span>${Math.abs(totPlan - totSis) > CMP_TOL ? `<span class="cmp-difv">diferença ${brl(r2(totPlan - totSis))}</span>` : ""}</div>
    </div>
    ${vis.length ? `<div class="tbl-wrap"><table class="tbl-cards compact cmp-tab spc-tab"><thead><tr><th>Unidade</th><th>Cliente</th><th>Fornecedor</th><th>Produto</th><th>Contrato/apólice</th><th>Data da venda</th><th>Cruzamento de dados</th><th class="r">Valores (sistema) ${dica(Object.values(SPC_LETRAS).join("\n"))}</th><th class="r">Bruto e Comissão (SplitC)</th><th>Conferência do valor</th><th>Classificação</th></tr></thead><tbody>${vis.map(linha).join("")}</tbody></table></div>`
      : `<div class="empty">Nenhuma linha${SPC.filtro ? " neste filtro" : ""}.</div>`}
  </div>`;
}
// Classificação manual (Confere / Divergente). Divergente pede o motivo num modal antes de gravar.
async function spcClassificar(i, valor) {
  const r = SPC.vis[i]; if (!r) return;
  if (valor === "divergente") { await spcRedesenha(); return spcDlgMotivo(i); }
  try { await spcGravaMarca(r, valor, ""); toast(valor ? "Linha classificada como Confere" : "Classificação removida"); }
  catch (e) { toast(e.message, true); }
  await spcRedesenha();
}
async function spcGravaMarca(r, situacao, motivo) {
  const reg = SPC.reg;
  await api("PUT", `/splitc/${reg.id}/marcas`, {chave: r.k, situacao, motivo});
  reg.marcas = reg.marcas || {};
  const antes = !!reg.marcas[r.k];
  if (situacao) reg.marcas[r.k] = {situacao, motivo, em: new Date().toISOString(), por: me().nome}; else delete reg.marcas[r.k];
  const x = SPC.lista.find(y => y.id === reg.id); if (x) x.marcas += (situacao ? 1 : 0) - (antes ? 1 : 0);
}
function spcDlgMotivo(i) {
  const r = SPC.vis[i]; if (!r) return;
  const l = r.l, s = r.s, v = r.venda, m = r.marca;
  openDialog(`${dlgHead("Divergente", `${esc(v ? v.cliente : l?.cliente || "")}${(v && v.numeroApolice) || l?.contrato ? " · contrato " + esc((v && v.numeroApolice) || l.contrato) : ""}${v && v.data ? " · data da venda " + dataBR(v.data) : ""}`)}
    <form id="f-spc-mot">
      <div class="spc-dlg-vals"><div><small>Sistema</small>${s ? `<span>B - ${brl(s.bruto)}</span><span>C - ${brl(s.rep)}</span>` : "<span>—</span>"}</div><div><small>SplitC</small>${l && l.bruto != null ? `<span>B - ${brl(l.bruto)}</span><span>C - ${brl(r.com)}</span>` : "<span>—</span>"}</div></div>
      <div class="field"><label for="spc-mot">Motivo da divergência</label><textarea class="input textarea" id="spc-mot" rows="4" maxlength="1000" required placeholder="Conte o que não bate e o que precisa ser feito">${esc(m && m.situacao === "divergente" ? m.motivo : "")}</textarea></div>
      ${m && m.situacao === "divergente" ? `<div class="muted" style="font-size:12px;margin:-6px 0 10px">Anotado por ${esc(m.por || "—")} em ${esc(dataBR(String(m.em).slice(0, 10)))}</div>` : ""}
      <div class="err" id="spc-mot-err" hidden></div>
      <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" id="spc-mot-ok">Salvar como divergente</button></div>
    </form>`);
  $("#spc-mot").focus();
  $("#f-spc-mot").onsubmit = async e => {
    e.preventDefault();
    const t = $("#spc-mot").value.trim(), err = $("#spc-mot-err");
    if (!t) { err.textContent = "Escreva o motivo da divergência."; err.hidden = false; return; }
    const b = $("#spc-mot-ok"); b.disabled = true;
    try { await spcGravaMarca(r, "divergente", t); closeDialog(); toast("Linha classificada como Divergente"); await spcRedesenha(); }
    catch (x) { err.textContent = x.message; err.hidden = false; b.disabled = false; }
  };
}
// Apenas na planilha: modal com o motivo de a linha não ter ligado a nenhuma parcela do mês
const CMP_MOTIVO = {
  "linha sem contrato": "A coluna APOLICE (e o FP: CONTRATO) está vazia nesta linha. Sem apólice, o sistema não liga a linha a nenhuma venda.",
  "contrato não cadastrado no sistema": "Nenhuma venda tem este número de apólice/contrato. Confira o número na venda ou cadastre a venda.",
  "venda encontrada, sem parcela neste mês": "A apólice está cadastrada no sistema, mas a venda não tem parcela neste mês. Se o pagamento é deste mês, use Criar parcela; senão, confira as parcelas da venda.",
  "parcela do mês já ligada a outra linha": "A apólice está cadastrada no sistema e a parcela deste mês já foi ligada a outra linha desta planilha (com o mesmo contrato). Se for uma linha repetida na planilha, classifique como Divergente; se for um segundo pagamento no mês, use Criar parcela.",
};
function spcDlgPlan(i) {
  const r = SPC.vis[i]; if (!r || !r.l) return;
  const l = r.l, v = r.venda;
  const itens = [["Unidade", r.f ? esc(uniLabel(r.f)) + " · " + esc(nomeUni(r.f)) : `Sem unidade (sigla ${esc(l.sigla || "vazia")})`], ["Competência", l.competencia ? mesMedio(l.competencia) : "—"], ["Cliente", esc(l.cliente || "—")], ["Contrato", esc(l.contrato || "—")], ["Parcela", esc(l.parcela || "—")], ["Bruto", l.bruto == null ? "—" : brl(l.bruto)], ["Comissão (bruto × 0,79 × 0,65)", r.com == null ? "—" : brl(r.com)]];
  openDialog(`${dlgHead(r.cruz === "semp" ? (r.repetida ? "Repetida na planilha" : "Sem parcela no mês") : "Apenas na planilha", esc(r.nota.charAt(0).toUpperCase() + r.nota.slice(1)))}
    <div class="note" style="margin:0 0 16px">${icon("info")}<div>${CMP_MOTIVO[r.nota] || ""}</div></div>
    <div class="tbl-wrap"><table class="tbl-cards compact cmp-div-tab"><tbody>
      ${itens.map(([o, x]) => `<tr><td><b>${o}</b></td><td class="r num">${x}</td></tr>`).join("")}
    </tbody></table></div>
    <div class="dialog-foot" style="margin-top:20px">${v ? `<button class="btn btn-ghost" onclick="closeDialog()">Fechar</button><button class="btn btn-primary" onclick="closeDialog();dlgParcelas('${v.id}')">${icon("eye")}Ver parcelas da venda</button>` : `<button class="btn btn-primary" onclick="closeDialog()">Fechar</button>`}</div>`, "cmp-div-dlg");
}
// "Como funciona": colunas da planilha e o que cada coluna da análise mostra
function dlgComoFunciona() {
  openDialog(`${dlgHead("Como funciona", "Cada mês tem 4 janelas de pagamento, com até 4 arquivos cada. A análise cruza cada linha com as parcelas cadastradas pelo contrato, e a classificação é feita por você.")}
      <div class="tbl-wrap"><table class="tbl-cards compact"><thead><tr><th>Coluna da planilha do SplitC</th><th>No sistema</th></tr></thead><tbody>
        <tr><td><b>B · Sigla que recebeu</b></td><td>Sigla da unidade (Franquias → Editar)</td></tr>
        <tr><td><b>C · SplitC - competência</b></td><td>Mês da parcela (sugere o mês da planilha)</td></tr>
        <tr><td><b>B · APOLICE</b></td><td>Número da apólice/contrato da venda: única chave que liga a linha à venda</td></tr>
        <tr><td><b>FP: CONTRATO</b></td><td>Só quando a linha não tem a apólice (sem o nome da seguradora do fim); o nome do fim vira o fornecedor da linha</td></tr>
        <tr><td><b>M · FP: PARCELA</b></td><td>Número da parcela (escolhe a parcela da venda)</td></tr>
        <tr><td><b>E · SplitC - comissão escritório</b></td><td>Bruto da parcela</td></tr>
        <tr><td><b>I · FP: CLIENTE</b> e <b>D · produto</b></td><td>Só exibidos</td></tr>
      </tbody></table></div>
      <div class="tbl-wrap" style="margin-top:14px"><table class="tbl-cards compact"><thead><tr><th>Coluna da análise</th><th>O que mostra</th></tr></thead><tbody>
        <tr><td><b>Cruzamento de dados</b></td><td>${icon("circle-check")} a apólice tem parcela do mês no sistema e está na planilha · <b>Apenas no sistema</b>: parcela projetada para o mês que não veio na planilha · <b>Sem parcela no mês</b>: a apólice está no sistema, mas a venda não tem parcela livre no mês (ou <b>Repetida na planilha</b>, quando a parcela do mês já ligou a outra linha com o mesmo contrato) · <b>Apenas na planilha</b>: a apólice não está em nenhuma venda (clique para ver o motivo)</td></tr>
        <tr><td><b>Bruto e Comissão</b></td><td>B = bruto e C = comissão. No sistema, a comissão da parcela; no SplitC, bruto × 0,79 × 0,65</td></tr>
        <tr><td><b>Conferência do valor</b></td><td><b>Igualado</b> quando bruto e comissão batem (diferença de até ${brl(CMP_TOL)}); senão, <b>Divergente</b></td></tr>
        <tr><td><b>Classificação</b></td><td>Feita por você: Confere ou Divergente (com o motivo)</td></tr>
      </tbody></table></div>
      <div class="note" style="margin:16px 0 0">${icon("info")}<div>As planilhas das 4 janelas somam na mesma análise do mês. Linha que o mês já tem não entra de novo, mesmo em outra janela; as novas entram (com "entrou em") e as classificações continuam. Os arquivos se completam: cada um pode trazer uma parte das linhas. "Substituir a janela" troca só as planilhas daquela janela. Contrato sem zeros à esquerda ou pontuação conta como o mesmo. Planilha em XLSX ou CSV.</div></div>
      <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-primary" onclick="closeDialog()">Entendi</button></div>`, "wide2");
}
function spcExcluir(id) {
  const x = SPC.lista.find(y => y.id === id); if (!x) return;
  confirmar(`Excluir as planilhas de ${mesLongo(x.mes)}?`, "Todas as planilhas do mês, as linhas e as classificações feitas serão apagadas. As vendas não mudam.", "Excluir",
    btn => acao(async () => { await api("DELETE", "/splitc/" + id); closeDialog(); SPC.lista = null; delete SPC.cache[id]; if (SPC.mesId === id) SPC.mesId = undefined; }, "Planilha excluída", btn));
}
// "Subir planilha do mês" (ou "Adicionar arquivo" de uma janela): escolhe o arquivo, lê no navegador e confirma o mês e a janela
function spcEscolher(mesFixo, janFixa) {
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".xlsx,.csv";
  inp.onchange = () => { const f = inp.files[0]; if (!f) return; if (f.size > 20 * 1024 * 1024) return toast("A planilha passa de 20 MB.", true); spcPreparar(f, mesFixo, janFixa); };
  inp.click();
}
async function spcPreparar(file, mesFixo, janFixa) {
  toast("Lendo a planilha…");
  let linhas;
  try { linhas = await cmpLerPlanilha(file); if (!linhas.length) throw new Error("A planilha não tem linhas com dados."); }
  catch (e) { return toast(e.message, true); }
  const porComp = {}; linhas.forEach(l => { const k = l.competencia || ""; porComp[k] = (porComp[k] || 0) + 1; });
  const sugerido = mesFixo || Object.entries(porComp).filter(([k]) => k).sort((a, b) => b[1] - a[1])[0]?.[0] || addM(MES_ATUAL, -1);
  const siglas = new Set(DB.franquias.filter(f => f.sigla).map(f => f.sigla.toUpperCase())), semUni = {};
  linhas.forEach(l => { if (!siglas.has(l.sigla)) semUni[l.sigla || "vazia"] = (semUni[l.sigla || "vazia"] || 0) + 1; });
  const meses = []; for (let m = addM(MES_ATUAL, 1); m >= addM(MES_ATUAL, -24); m = addM(m, -1)) meses.push(m);
  if (!meses.includes(sugerido)) meses.push(sugerido);
  SPC.envio = {file, linhas: linhas.map(l => ({sigla: l.sigla, competencia: l.competencia, cliente: l.cliente, contrato: l.contrato, fornecedor: l.fornecedor, parcela: l.parcela, produto: l.produto, bruto: l.bruto}))};
  openDialog(`${dlgHead(mesFixo ? `Adicionar em ${mesLongo(mesFixo)}` : "Subir planilha do mês", `${esc(file.name)} · ${linhas.length} linha${linhas.length === 1 ? "" : "s"}`)}
    <div class="field"><label for="spc-mes">Mês da planilha</label><select class="select" id="spc-mes" ${mesFixo ? "disabled" : ""} onchange="spcAvisoSubst()">${meses.map(m => `<option value="${m}" ${m === sugerido ? "selected" : ""}>${mesLongo(m)}</option>`).join("")}</select>
      <span class="help">Competências na planilha: ${Object.entries(porComp).sort().map(([k, n]) => `${k ? mesMedio(k) : "sem competência"} (${n})`).join(", ")}</span></div>
    <div class="field"><label for="spc-jan">Janela de pagamento</label><select class="select" id="spc-jan" ${janFixa ? "disabled" : ""} onchange="spcAvisoSubst()"><option value="">Escolha a janela</option>${SPC_JANELAS.map(([j, n]) => `<option value="${j}" ${j === janFixa ? "selected" : ""}>${n}</option>`).join("")}</select></div>
    ${Object.keys(semUni).length ? `<div class="note" style="margin:0 0 12px;background:var(--warning-soft);color:var(--warning-ink)">${icon("info")}<div><b>Siglas sem unidade cadastrada:</b> ${Object.entries(semUni).map(([sg, n]) => `${esc(sg)} (${n})`).join(", ")}. As linhas entram na análise como "Sem unidade". Cadastre a sigla em Franquias → Editar para ligá-las à unidade.</div></div>` : ""}
    <div class="field"><label>Confira as primeiras linhas lidas</label><div class="tbl-wrap"><table class="compact spc-prev"><thead><tr><th>Cliente</th><th>Apólice (coluna B)</th><th class="r">B - bruto (coluna F)</th><th class="r">C - comissão</th></tr></thead><tbody>
      ${linhas.slice(0, 5).map(l => `<tr><td>${esc(l.cliente || "—")}</td><td class="num">${esc(l.contrato || "—")}</td><td class="r num">${l.bruto == null ? "—" : brl(l.bruto)}</td><td class="r num">${l.bruto == null ? "—" : brl(spcComissao(l.bruto))}</td></tr>`).join("")}
      </tbody></table></div><span class="help">C = bruto × 0,79 × 0,65.</span></div>
    <div id="spc-subst"></div>
    <div class="dialog-foot" style="margin-top:16px"><button class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-ghost spc-subst-btn" id="spc-subst-btn" style="display:none" onclick="spcSubstituir(this)">${icon("refresh-cw")}Substituir a janela</button><button class="btn btn-primary" id="spc-ok" onclick="spcConfirmar(this)">${icon("upload")}Registrar planilha</button></div>`);
  spcAvisoSubst();
}
// Identidade da linha (a API usa a mesma conta): contrato, parcela, competência, bruto em centavos, sigla e cliente
const spcChaveLinha = l => [cmpContrato(l.contrato), String(l.parcela ?? "").trim(), l.competencia || "", l.bruto == null ? "" : String(Math.round(l.bruto * 100)), String(l.sigla ?? "").toUpperCase(), cmpNorm(l.cliente)].join("|");
// Compara a planilha nova com as linhas que o mês já tem e devolve só as que entram
function spcDiff(atuais, novas) {
  const livres = new Map(), entram = [];
  atuais.forEach(l => { const k = spcChaveLinha(l); livres.set(k, (livres.get(k) || 0) + 1); });
  novas.forEach(l => { const k = spcChaveLinha(l), n = livres.get(k) || 0; if (n) livres.set(k, n - 1); else entram.push(l); });
  return entram;
}
// Mês que já tem planilha: mostra as linhas novas ao somar esta planilha
async function spcAvisoSubst() {
  const mes = $("#spc-mes")?.value, x = (SPC.lista || []).find(y => y.mes === mes), box = $("#spc-subst"), ok = $("#spc-ok"), sb = $("#spc-subst-btn");
  if (!box || !ok) return;
  const jan = +$("#spc-jan").value || 0, pls = jan ? spcNaJanela(x, jan) : [], cheia = pls.length >= SPC_MAX;
  sb.style.display = pls.length ? "" : "none"; sb.dataset.conf = ""; sb.innerHTML = `${icon("refresh-cw")}Substituir a janela`; sb.classList.remove("btn-danger");
  ok.disabled = !jan || cheia;
  ok.innerHTML = `${icon(x ? "plus" : "upload")}${x ? "Adicionar à janela" : "Registrar planilha"}`;
  if (!x || !jan) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="note" style="margin:0">${icon("info")}<div>Comparando com as planilhas de ${esc(mesLongo(mes))}…</div></div>`;
  let reg; try { reg = SPC.cache[x.id] || (SPC.cache[x.id] = await api("GET", "/splitc/" + x.id)); } catch (e) { box.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  if ($("#spc-mes")?.value !== mes || (+$("#spc-jan")?.value || 0) !== jan) return;
  const ids = new Set(pls.map(p => p.id)), entram = spcDiff(reg.linhas, SPC.envio.linhas), np = pls.length, nl = reg.linhas.filter(l => (l.pls || []).some(p => ids.has(p))).length;
  const lista = ls => `<ul class="spc-diff-l">${ls.slice(0, 6).map(l => `<li><b>${esc(l.cliente || "Sem cliente")}</b> · <span class="num">${esc(l.contrato || "sem contrato")}</span>${l.parcela ? ` · parcela ${esc(l.parcela)}` : ""}${l.bruto != null ? ` · ${brl(l.bruto)}` : ""}</li>`).join("")}${ls.length > 6 ? `<li class="muted">e mais ${ls.length - 6}</li>` : ""}</ul>`;
  box.innerHTML = `<div class="spc-diff">
    <div class="spc-diff-t">${esc(spcJanNome(jan))} ${np ? `já tem ${np} arquivo${np > 1 ? "s" : ""} e ${nl} linha${nl === 1 ? "" : "s"}` : "ainda está vazia"}. ${cheia ? `O limite é de ${SPC_MAX} arquivos: exclua um deles ou substitua a janela.` : "Ao adicionar esta planilha:"}</div>
    ${!entram.length ? `<div class="spc-diff-b">${icon("circle-check")}<div>As linhas já estão no mês: nada muda na análise. A planilha fica registrada.</div></div>` : ""}
    ${entram.length ? `<div class="spc-diff-b spc-diff-n">${icon("plus")}<div><b>${entram.length} linha${entram.length > 1 ? "s novas entram" : " nova entra"}</b> na análise.${lista(entram)}</div></div>` : ""}
    <div class="muted" style="font-size:12px;margin-top:8px">As classificações feitas continuam.${np ? ` "Substituir a janela" tira ${np > 1 ? `os ${np} arquivos` : "o arquivo"} desta janela, com as linhas e as classificações que só ${np > 1 ? "eles trouxeram" : "ele trouxe"}, e coloca esta planilha. As outras janelas não mudam.` : ""}</div></div>`;
}
// "Substituir a janela": pede um segundo clique antes de tirar as planilhas da janela
function spcSubstituir(btn) {
  if (!btn.dataset.conf) { btn.dataset.conf = "1"; btn.classList.add("btn-danger"); btn.innerHTML = `${icon("refresh-cw")}Confirmar: tirar e substituir`; return; }
  spcConfirmar(btn, "substituir");
}
async function spcConfirmar(btn, modo) {
  const mes = $("#spc-mes").value, existente = (SPC.lista || []).find(y => y.mes === mes), env = SPC.envio;
  const janela = +$("#spc-jan").value || null;
  if (!env || !janela) return;
  modo = existente ? (modo || "adicionar") : "";
  document.querySelectorAll("#layer .dialog-foot .btn").forEach(b => b.disabled = true);
  let r;
  try {
    const arquivoId = await enviaArquivo({file: env.file});
    r = await api("POST", "/splitc", {mes, arquivoId, arquivoNome: env.file.name, linhas: env.linhas, modo, janela});
  } catch (e) { document.querySelectorAll("#layer .dialog-foot .btn").forEach(b => b.disabled = false); return toast(e.message, true); }
  closeDialog(); SPC.envio = null; SPC.lista = null; if (existente) delete SPC.cache[existente.id];
  SPC.mesId = r.id; SPC.ab?.add(mes); SPC.filtro = ""; if (!existente) SPC.unidade = "";
  await telaComparativo();
  toast(modo === "adicionar" ? `Planilha adicionada em ${mesLongo(mes)}: ${r.novas} linha${r.novas === 1 ? " nova" : "s novas"}` : modo === "substituir" ? `${spcJanNome(janela)} substituída em ${mesLongo(mes)}` : `Planilha registrada em ${mesLongo(mes)}, ${spcJanNome(janela)}`);
}

/* ---- Franquias ---- */
function telaFranquias() {
  shell("franquias", `
    <div class="page-head"><div><div class="overline">Cadastro</div><h1>Franquias</h1><p class="muted">Unidades franqueadas, com a comissão de cada uma.</p></div>
      ${isAdmin() ? `<button class="btn btn-primary" onclick="dlgFranquia()">${icon("plus")}Nova franquia</button>` : ""}</div>
    <div class="card">${DB.franquias.length ? `<div class="tbl-wrap"><table class="tbl-cards compact tbl-franq"><thead><tr><th>Unidade</th><th>Sigla</th><th>Sócio majoritário</th><th>CNPJ</th><th>E-mail</th><th class="r">Comissão</th><th class="r">Royalties</th><th>Master</th><th>Situação</th><th></th></tr></thead><tbody>
    ${DB.franquias.map(f => { const m = masterDe(f); return `<tr>
      <td class="num"><b style="color:var(--text-strong)">${esc(f.codigo)}</b></td><td class="num">${f.sigla ? esc(f.sigla) : '<span class="muted">—</span>'}</td><td><span class="pessoa">${avatarUni(f)}<span class="nome-1l" title="${esc(nomeUni(f) || "")}">${esc(nomeUni(f) || "—")}</span></span></td><td class="num" style="white-space:nowrap">${esc(f.cnpj || "—")}</td><td><span class="email-1l" title="${esc(f.email || "")}">${esc(f.email || "—")}</span></td>
      <td class="r num">${pctf(f.comissao)}</td><td class="r num">${pctf(r2(100 - f.comissao))}</td>
      <td>${m ? `<span class="badge b-brand" title="Royalties MF ${pctf(m.royalties)}">${esc(m.nome)}</span>` : '<span class="muted">—</span>'}</td>
      <td>${f.ativa ? '<span class="badge b-ok">Ativa</span>' : '<span class="badge b-off">Inativa</span>'}</td>
      <td class="r" style="white-space:nowrap">${isAdmin() ? `<button class="icon-btn" title="Link de vendas do franqueado" aria-label="Link de vendas" onclick="dlgLinkVendas('${f.id}')">${icon("link")}</button> <button class="icon-btn" title="Ver o painel como o franqueado desta unidade" aria-label="Ver como franqueado" onclick="verComoFranqueado('${f.id}')">${icon("eye")}</button> <button class="icon-btn" title="Editar a unidade" aria-label="Editar a unidade" onclick="dlgFranquia('${f.id}')">${icon("pencil")}</button>` : ""}</td></tr>`; }).join("")}
    </tbody></table></div>` : `<div class="empty">Nenhuma franquia cadastrada ainda.</div>`}</div>`);
}
function fotoDaUnidade(id, remover) {
  const salva = arquivoId => acao(() => api("PUT", `/franquias/${id}/foto`, {arquivoId}), arquivoId ? "Foto da unidade atualizada" : "Foto da unidade removida").then(ok => { if (ok) dlgFranquia(id); });
  if (remover) return salva(null);
  escolheFoto(salva);
}
// Início da operação = 30 dias depois do fechamento do contrato (a API calcula igual; não se edita)
const inicioOperacao = d => { if (!/^\d{4}-\d{2}-\d{2}$/.test(d || "")) return ""; const t = new Date(d + "T00:00:00Z"); t.setUTCDate(t.getUTCDate() + 30); return t.toISOString().slice(0, 10); };
function dlgFranquia(id) {
  const f = id ? franqById(id) : {codigo:"", responsavel:"", cnpj:"", email:"", telefone:"", ativa:true, comissao:65, masterId:null};
  const masters = (DB.masters || []).filter(m => m.ativo || m.id === f.masterId);
  const ob = '<span class="obrig" aria-hidden="true">*</span>';
  openDialog(`${dlgHead(id ? "Editar franquia" : "Nova franquia")}
  <form id="f-fr" novalidate>
    ${id ? `<div class="foto-ed">${avatarUni(f, "avatar-l")}<div><b style="color:var(--text-strong)">Foto da unidade</b><div class="muted" style="font-size:12px">Aparece no ranking, nas listas e no acesso do franqueado.</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px"><button type="button" class="btn btn-ghost btn-s" onclick="fotoDaUnidade('${id}')">${icon("camera")}${f.fotoId ? "Trocar foto" : "Colocar foto"}</button>${f.fotoId ? `<button type="button" class="btn btn-ghost btn-s" onclick="fotoDaUnidade('${id}', true)">${icon("image-off")}Remover</button>` : ""}</div></div></div>` : ""}
    <div class="grid2"><div class="field"><label for="fr-c">Número da unidade ${ob}</label><input class="input num" id="fr-c" value="${esc(f.codigo)}" placeholder="2905" required></div>
    <div class="field"><label for="fr-r">Sócio majoritário ${ob}</label><input class="input" id="fr-r" value="${esc(nomeUni(f))}" required></div></div>
    <div class="grid2"><div class="field"><label for="fr-cnpj">CNPJ</label><input class="input num" id="fr-cnpj" value="${esc(MASCARAS.cnpj(f.cnpj))}" placeholder="00.000.000/0000-00" data-mask="cnpj" inputmode="numeric" maxlength="18"></div>
    <div class="field"><label for="fr-e">E-mail</label><input class="input" id="fr-e" type="email" value="${esc(f.email || "")}"></div></div>
    <div class="grid2"><div class="field"><label for="fr-t">WhatsApp</label><input class="input num" id="fr-t" type="tel" value="${esc(MASCARAS.tel(f.telefone))}" placeholder="(21) 90000-0000" data-mask="tel" inputmode="numeric" maxlength="15" autocomplete="off"></div>
    <div class="field"><label>Situação</label><div style="display:flex;align-items:center;gap:10px;height:44px"><button type="button" class="switch ${f.ativa?"on":""}" id="fr-a" role="switch" aria-checked="${f.ativa}" onclick="this.classList.toggle('on');this.setAttribute('aria-checked',this.classList.contains('on'))"></button><span>Ativa</span></div></div></div>
    <div class="grid2"><div class="field"><label for="fr-pct">Comissão do franqueado ${ob}</label><div class="input-affix"><input class="input num" id="fr-pct" inputmode="decimal" data-mask="pct" value="${String(f.comissao).replace(".",",")}" required><span class="suf">%</span></div><span class="help" id="fr-roy"></span></div><div class="field"><label for="fr-sg">Sigla</label><input class="input num" id="fr-sg" maxlength="12" value="${esc(f.sigla || "")}" placeholder="Ex.: RJ01" style="text-transform:uppercase" oninput="this.value=this.value.toUpperCase().replace(/[^A-Z0-9]/g,'')"><span class="help">Letras e números, para vincular a unidade.</span></div></div>
    <div class="grid2"><div class="field"><label for="fr-dc">Data de fechamento do contrato</label><input class="input num" id="fr-dc" type="date" value="${esc(f.dataContrato || "")}"></div>
      <div class="field"><label for="fr-di">Data de início da operação</label><input class="input num" id="fr-di" type="text" readonly tabindex="-1" aria-readonly="true" style="background:var(--neutral-50,#f6f5f9);color:var(--text-muted)" value=""><span class="help">Sempre 30 dias após o fechamento do contrato.</span></div></div>
    <div class="grid2"><div class="field"><label for="fr-tx">Valor da taxa de franquia</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="fr-tx" inputmode="decimal" data-mask="dinheiro" placeholder="0,00" value="${f.taxaFranquia != null ? fmtIn(f.taxaFranquia) : ""}"></div></div>
      <div class="field"><label for="fr-inv">Investimentos iniciais</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="fr-inv" inputmode="decimal" data-mask="dinheiro" placeholder="0,00" value="${f.investimentoInicial != null ? fmtIn(f.investimentoInicial) : ""}"></div></div></div>
    <div class="field"><label for="fr-tot">Investimento total</label><div class="input-affix" style="max-width:calc(50% - 8px)"><span class="pre">R$</span><input class="input num" id="fr-tot" type="text" readonly tabindex="-1" aria-readonly="true" style="background:var(--neutral-50,#f6f5f9);color:var(--text-strong);font-weight:700" value=""></div><span class="help">Taxa de franquia + investimentos iniciais.</span></div>
    <div style="display:flex;align-items:center;gap:10px;margin:4px 0 12px"><button type="button" class="switch ${f.masterId?"on":""}" id="fr-m" role="switch" aria-checked="${!!f.masterId}"></button><b style="color:var(--text-strong)">Tem master franqueado</b></div>
    <div id="fr-mbox" ${f.masterId ? "" : "hidden"}>
      ${masters.length ? `<div class="field"><label for="fr-ms">Master franqueado</label><select class="select" id="fr-ms"><option value="">Selecione</option>${masters.map(m => `<option value="${m.id}" ${f.masterId===m.id?"selected":""}>${esc(m.nome)} · Royalties MF ${pctf(m.royalties)}</option>`).join("")}</select></div>`
      : `<div class="note">${icon("info")}<div>Nenhum master franqueado cadastrado. Cadastre em <b>Configurações → Master franqueados</b>.</div></div>`}
    </div>
    <div class="err" id="fr-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div>
  </form>`);
  const roy = () => { const v = parseBR($("#fr-pct").value); $("#fr-roy").textContent = v >= 0 && v <= 100 ? "Royalties: " + pctf(r2(100 - v)) : ""; };
  $("#fr-pct").addEventListener("input", roy); roy();
  const ini = () => { const v = $("#fr-dc").value; $("#fr-di").value = v ? dataBR(inicioOperacao(v)) : "Preencha o fechamento do contrato"; };
  $("#fr-dc").addEventListener("input", ini); $("#fr-dc").addEventListener("change", ini); ini();
  const valOpc = el => el.value.trim() ? parseBR(el.value) : null;
  const tot = () => { $("#fr-tot").value = fmtIn(r2((valOpc($("#fr-tx")) || 0) + (valOpc($("#fr-inv")) || 0))); };
  ["#fr-tx", "#fr-inv"].forEach(s => $(s).addEventListener("input", tot)); tot();
  $("#fr-m").onclick = e => { const b = e.currentTarget; b.classList.toggle("on"); b.setAttribute("aria-checked", b.classList.contains("on")); $("#fr-mbox").hidden = !b.classList.contains("on"); };
  $("#f-fr").onsubmit = async e => {
    e.preventDefault();
    const codigo = $("#fr-c").value.trim(), er = $("#fr-err"), fail = m => { er.hidden = false; er.textContent = m; };
    if (!codigo || !$("#fr-r").value.trim()) return fail("Preencha o número da unidade e o sócio majoritário.");
    if (DB.franquias.some(x => x.codigo === codigo && x.id !== id)) return fail("Já existe uma franquia com esse número de unidade.");
    if (!cnpjOk($("#fr-cnpj").value)) return fail("O CNPJ precisa ter 14 números.");
    if (!telOk($("#fr-t").value)) return fail("O WhatsApp precisa ter DDD e número: 10 ou 11 números.");
    const comissao = parseBR($("#fr-pct").value);
    if (!(comissao >= 0 && comissao <= 100)) return fail("A comissão precisa estar entre 0% e 100%.");
    const temMaster = $("#fr-m").classList.contains("on"), masterId = temMaster ? ($("#fr-ms")?.value || "") : null;
    if (temMaster && !masterId) return fail("Escolha o master franqueado ou desligue a opção.");
    const mSel = temMaster && (DB.masters || []).find(m => m.id === masterId);
    if (mSel && mSel.royalties > 100 - comissao) return fail(`Os royalties do master (${pctf(mSel.royalties)}) passam dos royalties da unidade (${pctf(100 - comissao)}).`);
    const dados = {codigo, sigla:$("#fr-sg").value.trim(), responsavel:$("#fr-r").value.trim(), cnpj:$("#fr-cnpj").value.trim(), email:$("#fr-e").value.trim(), telefone:$("#fr-t").value.trim(), ativa:$("#fr-a").classList.contains("on"), comissao, dataContrato: $("#fr-dc").value || null, taxaFranquia: valOpc($("#fr-tx")), investimentoInicial: valOpc($("#fr-inv")), masterId};
    const btn = e.submitter; btn.disabled = true;
    try { id ? await api("PUT", "/franquias/" + id, dados) : await api("POST", "/franquias", dados); closeDialog(); await recarregar(); render(); toast("Franquia salva"); }
    catch (x) { fail(x.message); btn.disabled = false; }
  };
}

/* ---- Relatório para emissão da nota ---- */
// m vazio = todos os meses até o atual (notas só existem para meses que já começaram)
function dadosRelatorio(fid, m) {
  const f = franqById(fid), ls = linhas(fid).filter(l => m ? l.mes === m : l.mes <= MES_ATUAL);
  return {f, ls, liq:sum(ls,l=>l.liquido), roy:sum(ls,l=>l.roy), rep:sum(ls,l=>l.rep), royF:sum(ls,l=>l.royF), mst:sum(ls,l=>l.mst)};
}
const nomeBz = c => [c.empresa, c.fantasia || c.nome].filter(Boolean).join(" · ");
function textoRelatorio(fid, m) {
  const d = dadosRelatorio(fid, m);
  return `Olá${d.f.responsavel ? ", " + d.f.responsavel.split(" ")[0] : ""}! Segue o relatório de ${mesLongo(m)} da ${uniLabel(d.f)} para emissão da nota fiscal.

Valor da nota: ${brl(d.liq)}
Emita a nota de faturamento para um destes CNPJs da Be.Smart:
${DB.config.cnpjs.map(c => `• ${nomeBz(c)} · CNPJ ${c.cnpj}`).join("\n") || "• (CNPJs ainda não cadastrados)"}

Faturamento total: ${brl(d.liq)}
Royalties retidos: ${brl(d.roy)}
Valor do repasse: ${brl(d.rep)}

Detalhamento:
${d.ls.map(l => `• ${l.venda.cliente || "Cliente"} (${prodById(l.venda.produtoId).nome}${l.venda.fornecedor ? " · " + l.venda.fornecedor : ""}): líquido ${brl(l.liquido)}, repasse ${brl(l.rep)}`).join("\n")}`;
}
function dlgRelatorio(fid, m) {
  const d = dadosRelatorio(fid, m);
  openDialog(`${dlgHead("Relatório para nota fiscal", "Envie ao franqueado para ele emitir a nota com o valor e o CNPJ certos.")}
  <div class="rel">
    <div class="rel-top"><img src="${LOGO_ROXO}" alt="best Franquias"><h2>Relatório mensal para emissão de nota fiscal</h2>
      <div class="who">${esc(nomeUni(d.f))}</div><div class="uni">${esc(uniLabel(d.f))} · ${mesLongo(m)}</div></div>
    <div class="rel-cnpj"><div class="hd"><span>Emita a nota para um destes CNPJs</span><span>Valor da nota: ${brl(d.liq)}</span></div>
      ${DB.config.cnpjs.map(c => `<div class="ln"><span>${esc(c.fantasia || c.nome)}<small>${esc(c.nome)}</small></span><b class="num">${esc(c.cnpj)}</b></div>`).join("") || `<div class="ln"><span class="muted">Cadastre os CNPJs da Be.Smart em Configurações.</span></div>`}</div>
    <div class="rel-tot"><div>Faturamento total<b class="num">${brl(d.liq)}</b></div><div>Royalties retidos<b class="num">${brl(d.roy)}</b></div><div class="hl">Valor do repasse<b class="num">${brl(d.rep)}</b></div></div>
    <div class="overline" style="margin-bottom:8px">Detalhamento das comissões</div>
    <div class="tbl-wrap" style="margin:0;padding:0"><table><thead><tr><th>Cliente</th><th>Fornecedor e produto</th><th class="r">Pago pelo fornecedor</th><th class="r">Líquido (pós impostos)</th><th class="r">Royalties</th><th class="r">Repasse</th></tr></thead><tbody>
      ${d.ls.map(l => `<tr><td>${esc(l.venda.cliente || "—")}</td><td>${esc((l.venda.fornecedor ? l.venda.fornecedor + " · " : "") + prodById(l.venda.produtoId).nome)}</td><td class="r num">${brl(l.bruto)}</td><td class="r num">${brl(l.liquido)}</td><td class="r num">${brl(l.roy)}</td><td class="r num"><b>${brl(l.rep)}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="2">Total</td><td class="r num">${brl(sum(d.ls,l=>l.bruto))}</td><td class="r num">${brl(d.liq)}</td><td class="r num">${brl(d.roy)}</td><td class="r num">${brl(d.rep)}</td></tr></tfoot></table></div>
  </div>
  <div class="dialog-foot no-print" style="margin-top:20px"><button class="btn btn-ghost" onclick="copiar(textoRelatorio('${fid}','${m}'))">${icon("copy")}Copiar mensagem</button><button class="btn btn-primary" onclick="window.print()">${icon("printer")}Imprimir ou salvar PDF</button></div>`, "wide2");
}

/* ---- Solicitar nota ao franqueado: relatório do mês em PDF (A4) ---- */
// O gerador de PDF (html2pdf.js, MIT) fica em assets/vendor e só é carregado quando alguém pede o PDF.
let H2P = null;
const carregaHtml2pdf = () => H2P || (H2P = new Promise((ok, erro) => {
  const s = document.createElement("script"); s.src = "/static/comissoes/assets/vendor/html2pdf.bundle.min.js";
  s.onload = () => ok(window.html2pdf);
  s.onerror = () => { H2P = null; s.remove(); erro(new Error("Não deu para carregar o gerador de PDF. Tente de novo.")); };
  document.head.appendChild(s);
}));
const dataLonga = iso => `${+iso.slice(8)} de ${MESES_L[+iso.slice(5,7) - 1]} de ${iso.slice(0,4)}`;
// CNPJ da nota de uma venda: o escolhido na venda ou, sem ele, o padrão da categoria. semNota = categoria que não emite nota (Internacional).
const cnpjLabel = c => `${c.fantasia || c.empresa || c.nome} · ${MASCARAS.cnpj(c.cnpj)}`;
function cnpjDaVenda(v) {
  const p = v && prodById(v.produtoId);
  if (p?.semNota) return {semNota: true, c: null};
  return {semNota: false, c: cnpjById(v?.cnpjId) || cnpjById(p?.cnpjId)};
}
// Foto do franqueado (foto da unidade). Vai como fundo: o gerador de PDF distorce <img> com object-fit.
const fotoPdf = f => f.fotoId ? `<div class="pr-foto" style="background-image:url('/v2/comissoes/api/arquivos/${encodeURIComponent(f.fotoId)}')"></div>` : `<div class="pr-foto pr-foto-ini">${esc(iniciais(nomeUni(f)))}</div>`;
// Planilha do SplitC de um mês, com as classificações (carrega o que ainda não está na tela). Sem planilha no mês: null.
async function spcRegDoMes(m) {
  if (!SPC.lista) SPC.lista = await api("GET", "/splitc");
  const x = SPC.lista.find(r => r.mes === m); if (!x) return null;
  if (!SPC.cache[x.id]) SPC.cache[x.id] = await api("GET", "/splitc/" + x.id);
  return SPC.cache[x.id];
}
// Solicitar nota ao franqueado: os valores saem das linhas da unidade classificadas como Confere no Comparativo SplitC do mês
// (no lugar do antigo "Aparecer na nota"). Linha ligada a uma parcela: valores do sistema; sem parcela: bruto da planilha,
// líquido = bruto × 0,79 e a comissão do SplitC. Uma nota por CNPJ marcado na venda ("CNPJ para a nota fiscal").
function dadosNotaSplitc(fid, reg) {
  const f = franqById(fid), m = reg.mes;
  const todas = spcCruzar(reg).filter(r => r.f?.id === fid && r.marca?.situacao === "confere");
  // categoria que não emite nota fiscal (Internacional) fica de fora
  const ls = todas.filter(r => !cnpjDaVenda(r.venda).semNota).map(r => {
    const v = r.venda, s = r.s, l = r.l;
    if (s) return {cliente: v.cliente, venda: v, mes: s.mes, parc: s.pc?.tipo === "recorrencia" ? "vitalício" : `parcela ${s.n || "—"}/${s.de}`, bruto: s.bruto, liquido: s.liquido, rep: s.rep, roy: r2(s.liquido - s.rep), s};
    const bruto = l?.bruto || 0, liquido = r2(bruto * SPC_LIQ), rep = r.com || 0;
    return {cliente: v?.cliente || l?.cliente, venda: v, forn: l?.fornecedor, mes: r.mes, parc: l && /\d/.test(l.parcela || "") ? `parcela ${l.parcela}` : "", bruto, liquido, rep, roy: r2(liquido - rep)};
  }).sort((a, b) => cmpNorm(a.cliente).localeCompare(cmpNorm(b.cliente)));
  const tot = xs => { const bruto = r2(sum(xs, l => l.bruto)), liq = r2(sum(xs, l => l.liquido)), rep = r2(sum(xs, l => l.rep)); return {bruto, liq, imp: r2(bruto - liq), rep, roy: r2(liq - rep), valor: liq}; };
  // uma nota por CNPJ marcado na venda ("CNPJ para a nota fiscal"); sem CNPJ na venda, a linha fica num grupo à parte
  const grupos = new Map();
  ls.forEach(l => { const c = cnpjDaVenda(l.venda).c, k = c ? c.id : "";
    if (!grupos.has(k)) grupos.set(k, {semCnpj: !c, cnpj: c ? MASCARAS.cnpj(c.cnpj) : "", nome: c ? c.fantasia || c.empresa || c.nome || "" : "CNPJ não definido na venda", razao: c && (c.fantasia || c.empresa) ? c.nome : "", ls: []});
    grupos.get(k).ls.push(l); });
  const notas = [...grupos.values()].sort((a, b) => a.semCnpj - b.semCnpj || a.nome.localeCompare(b.nome)).map(n => ({...n, ...tot(n.ls)}));
  const t = tot(ls);
  return {f, m, ls, notas, semCnpj: ls.filter(l => !cnpjDaVenda(l.venda).c).length, semNota: todas.length - ls.length, ...t, impPct: t.bruto > 0 ? Math.round((1 - t.liq / t.bruto) * 10000) / 100 : 21};
}
function htmlPdfRelatorio(d) {
  const m = d.m, n = d.notas.length, varias = n > 1, cols = varias && n <= 4;
  const tomador = x => `<span class="pr-tom-n">${esc(x.nome || "CNPJ do tomador")}</span>${x.razao ? `<small>${esc(x.razao)}</small>` : ""}${x.cnpj ? `<b class="num">${esc(x.cnpj)}</b>` : ""}`;
  // Uma nota: valor ao lado do CNPJ. Várias (um CNPJ por venda): total em cima e um cartão por nota.
  const blocoNotas = !varias ? `<div class="pr-nota pdf-avoid">
      <div class="pr-valor"><span>Valor da nota</span><b class="num">${brl(d.liq)}</b><small>Faturamento líquido de ${mesLongo(m)}.</small></div>
      <div class="pr-cnpjs"><div class="pr-cnpjs-t">Emita a nota para este CNPJ</div><div class="pr-tom">${tomador(d.notas[0])}</div></div>
    </div>` : `<div class="pr-multi pdf-avoid">
      <div class="pr-multi-top"><div><span>Valor total das notas</span><b class="num">${brl(d.liq)}</b></div><p>Emita <b>${n} notas fiscais</b> de faturamento referentes a ${mesLongo(m)}: uma para cada CNPJ abaixo, com o valor indicado.</p></div>
      <div class="pr-multi-grid">${d.notas.map((x, i) => `<div class="pr-nc"><div class="pr-nc-h"><span>Nota ${i + 1} de ${n}</span><b class="num">${brl(x.valor)}</b></div><div class="pr-tom">${tomador(x)}</div></div>`).join("")}</div>
    </div>`;
  const linhas = [
    ["Faturamento bruto", "Pago pelos fornecedores, antes dos impostos", "bruto", ""],
    ["(−) Impostos (" + pctf(d.impPct) + ")", "", "imp", ""],
    ["(=) Faturamento líquido", varias ? "Valor de cada nota fiscal" : "Valor da nota fiscal", "liq", "hl"],
    ["(−) Royalties", "Retidos sobre o faturamento líquido", "roy", ""],
    ["(=) Repasse ao franqueado", "", "rep", "tot"]
  ];
  const descritivo = cols ? `<table class="pr-dt pdf-avoid"><thead><tr><th></th>${d.notas.map((x, i) => `<th class="r">Nota ${i + 1}<small class="num">${esc(x.cnpj || x.nome)}</small></th>`).join("")}<th class="r pr-dt-tot">Total</th></tr></thead><tbody>
      ${linhas.map(([t, sub, k, cl]) => `<tr class="${cl}"><td>${t}${sub ? `<small>${sub}</small>` : ""}</td>${d.notas.map(x => `<td class="r num">${brl(x[k])}</td>`).join("")}<td class="r num pr-dt-tot">${brl(d[k])}</td></tr>`).join("")}
    </tbody></table>` : `<div class="pr-desc pdf-avoid">${linhas.map(([t, sub, k, cl]) => `<div class="${cl}"><span>${t}${sub ? `<small>${sub}</small>` : ""}</span><b class="num">${brl(d[k])}</b></div>`).join("")}</div>`;
  const fornProd = l => [l.venda?.fornecedor || l.forn, l.venda ? prodById(l.venda.produtoId)?.nome : ""].filter(Boolean).join(" · ") || "—";
  // Detalhamento: com várias notas, uma tabela por nota (CNPJ no título)
  const tabela = x => `<table class="pr-tbl"><colgroup><col style="width:18%"><col style="width:19%"><col style="width:9%"><col style="width:13%"><col style="width:14%"><col style="width:12%"><col style="width:15%"></colgroup><thead><tr><th>Cliente</th><th>Fornecedor e produto</th><th>Mês</th><th class="r">Pagamento bruto do fornecedor</th><th class="r">Faturamento líquido (pós impostos)</th><th class="r">Royalties</th><th class="r">Repasse ao franqueado</th></tr></thead><tbody>
      ${x.ls.map(l => `<tr><td>${esc(l.cliente || "—")}</td><td>${esc(fornProd(l))}</td><td style="white-space:nowrap">${mesMedio(l.mes)}${l.parc ? `<small class="pr-parc">${esc(l.parc)}</small>` : ""}</td><td class="r num">${brl(l.bruto)}</td><td class="r num">${brl(l.liquido)}</td><td class="r num">${brl(l.roy)}</td><td class="r num"><b>${brl(l.rep)}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="3">Total</td><td class="r num">${brl(x.bruto)}</td><td class="r num">${brl(x.liq)}</td><td class="r num">${brl(x.roy)}</td><td class="r num">${brl(x.rep)}</td></tr></tfoot></table>`;
  return `<div class="pdf-rel">
    <div class="pr-head"><img src="${LOGO_BRANCO}" alt="best Franquias"><div class="pr-head-t"><div class="pr-over">Relatório mensal</div><div class="pr-tit">${varias ? "Notas fiscais de faturamento" : "Nota fiscal de faturamento"}</div></div></div>
    <div class="pr-id">
      <div class="pr-quem">${fotoPdf(d.f)}<div><div class="pr-over pr-muted">Franqueado</div><div class="pr-nome">${esc(nomeUni(d.f))}</div><span class="pr-pill">${esc(uniLabel(d.f))}</span></div></div>
      <div class="pr-ref"><div><span>Mês de referência</span><b>${MESES_L[+m.slice(5) - 1]}</b></div><div><span>Ano de referência</span><b>${m.slice(0,4)}</b></div></div>
    </div>
    ${blocoNotas}
    <div class="pr-sec">Descritivo do faturamento</div>
    ${descritivo}
    <div class="pr-sec">Detalhamento das comissões</div>
    ${varias ? d.notas.map((x, i) => `<div class="${x.ls.length <= 12 ? "pdf-avoid" : ""}"><div class="pr-det-nota">Nota ${i + 1} · ${esc(x.nome)}${x.cnpj ? ` · <span class="num">${esc(x.cnpj)}</span>` : ""}</div>${tabela(x)}</div>`).join("") : tabela(d)}
    <div class="pr-foot">Gerado em ${dataLonga(HOJE)} · Best Franquias</div>
  </div>`;
}
// Gera o PDF da solicitação (unidade e mês). Erro com a mensagem certa quando não há planilha ou linha Confere.
async function baixarPdfRelatorio(fid, m) {
  const reg = await spcRegDoMes(m);
  if (!reg) throw new Error(`Nenhuma planilha do SplitC registrada em ${mesLongo(m)}. Suba a planilha em Comparativo SplitC.`);
  const d = dadosNotaSplitc(fid, reg);
  if (!d.ls.length) throw new Error(`Nenhuma linha desta unidade está classificada como Confere no Comparativo SplitC de ${mesLongo(m)}.`);
  await salvaPdf(htmlPdfRelatorio(d), nomeSolicitacao("da nota de faturamento", d.f, m));
}
// A4 com links clicáveis (o html2pdf transforma cada <a> em link do PDF)
// Nome dos arquivos de solicitação: "Solicitação da nota de royalties do franqueado 0411 - Gabriel de Sousa Santana - novembro de 2026.pdf"
const nomeSolicitacao = (oque, f, mes) => `Solicitação ${oque} do franqueado ${[f?.codigo, nomeUni(f || {}), mes ? mesLongo(mes) : ""].filter(Boolean).join(" - ")}.pdf`.replace(/[\\/:*?"<>|]+/g, "-");
async function salvaPdf(html, nome) {
  const html2pdf = await carregaHtml2pdf();
  if (document.fonts && document.fonts.ready) await document.fonts.ready;
  const el = document.createElement("div"); el.innerHTML = html;
  await html2pdf().set({
    margin: [12, 12, 14, 12], filename: nome, enableLinks: true,
    image: {type: "jpeg", quality: 0.96}, html2canvas: {scale: 2, backgroundColor: "#ffffff", useCORS: true, scrollX: 0, scrollY: 0},
    jsPDF: {unit: "mm", format: "a4", orientation: "portrait"}, pagebreak: {mode: ["css", "legacy"], avoid: ["tr", ".pdf-avoid"]}
  }).from(el.firstElementChild).toContainer().then(function () {
    const c = this.prop.container; c.style.margin = "0"; c.style.left = "0"; c.style.right = "auto";
  }).save();
}
/* ---- Solicitar nota de royalties (financeiro da Best emite a nota de royalties para o franqueado) ---- */
// Sai das linhas da unidade classificadas como Confere no Comparativo SplitC do mês (dadosNotaSplitc), como a nota de
// faturamento: valor da nota = soma dos royalties (R) = faturamento líquido − comissão do franqueado; o descritivo traz cada linha.
function htmlPdfRoyalties(d) {
  const f = d.f, m = d.m, n = d.ls.length;
  const cnpj = f.cnpj ? MASCARAS.cnpj(f.cnpj) : "CNPJ não cadastrado", ref = `${MESES_L[+m.slice(5) - 1]} de ${m.slice(0,4)}`;
  const dados = [["CNPJ do franqueado (tomador)", cnpj], ["Nome", f.responsavel || nomeUni(f)], ["Unidade franqueada", uniLabel(f)], ["Mês e ano de referência", ref], ["Valor da nota fiscal de royalties", brl(d.roy)]];
  const fornProd = l => [l.venda?.fornecedor || l.forn, l.venda ? prodById(l.venda.produtoId)?.nome : ""].filter(Boolean).join(" · ") || "—";
  return `<div class="pdf-rel pdf-pag">
    <div class="pr-head"><img src="${LOGO_BRANCO}" alt="best Franquias"><div class="pr-head-t"><div class="pr-over">Royalties</div><div class="pr-tit">Solicitação de nota fiscal</div></div></div>
    <div class="pr-id">
      <div class="pr-quem">${fotoPdf(f)}<div><div class="pr-over pr-muted">Franqueado</div><div class="pr-nome">${esc(nomeUni(f))}</div><span class="pr-pill">${esc(uniLabel(f))}</span></div></div>
      <div class="pr-ref"><div><span>Mês de referência</span><b>${MESES_L[+m.slice(5) - 1]}</b></div><div><span>Ano de referência</span><b>${m.slice(0,4)}</b></div></div>
    </div>
    <p class="pg-intro">Olá, pessoal. Seguem abaixo os dados para a emissão da nota fiscal referente aos royalties do franqueado de ${esc(ref)}.</p>
    <div class="pg-hero pdf-avoid">
      <div class="pg-val"><span>Valor da nota de royalties</span><b class="num">${brl(d.roy)}</b><small>Royalties pagos pelo franqueado à Best Franquias</small></div>
      <div class="pg-cnpj"><span>Emita a nota para este CNPJ</span><b class="num">${esc(cnpj)}</b><small>${esc(f.responsavel || nomeUni(f))} · ${esc(uniLabel(f))}</small></div>
    </div>
    <div class="pr-sec">Dados para a emissão</div>
    <div class="pr-desc pdf-avoid">${dados.map(([t, v]) => `<div><span>${t}</span><b class="${/^(R\$|\d)/.test(v) ? "num" : ""}">${esc(v)}</b></div>`).join("")}</div>
    <div class="pr-sec">Memória de cálculo do valor da nota</div>
    <div class="pr-desc pdf-avoid">
      <div><span>Faturamento líquido do franqueado<small>${n} parcela${n === 1 ? "" : "s"} classificada${n === 1 ? "" : "s"} como Confere no Comparativo SplitC de ${esc(ref)}</small></span><b class="num">${brl(d.liq)}</b></div>
      <div><span>(−) Comissão do franqueado</span><b class="num">${brl(d.rep)}</b></div>
      <div class="hl"><span>(=) Royalties pagos pelo franqueado à Best Franquias</span><b class="num">${brl(d.roy)}</b></div>
    </div>
    <div class="${d.ls.length <= 12 ? "pdf-avoid" : ""}"><div class="pr-sec">Descritivo do franqueado em ${esc(ref)}</div><table class="pr-tbl pr-roy"><colgroup><col style="width:22%"><col style="width:23%"><col style="width:12%"><col style="width:15%"><col style="width:14%"><col style="width:14%"></colgroup><thead><tr><th>Cliente</th><th>Fornecedor e produto</th><th>Mês</th><th class="r">Faturamento líquido (pós impostos)</th><th class="r">Comissão do franqueado</th><th class="r">Royalties</th></tr></thead><tbody>
      ${d.ls.map(l => `<tr><td>${esc(l.cliente || "—")}</td><td>${esc(fornProd(l))}</td><td style="white-space:nowrap">${mesMedio(l.mes)}${l.parc ? `<small class="pr-parc">${esc(l.parc)}</small>` : ""}</td><td class="r num">${brl(l.liquido)}</td><td class="r num">${brl(l.rep)}</td><td class="r num"><b>${brl(l.roy)}</b></td></tr>`).join("")}
    </tbody><tfoot><tr><td colspan="3">Total</td><td class="r num">${brl(d.liq)}</td><td class="r num">${brl(d.rep)}</td><td class="r num">${brl(d.roy)}</td></tr></tfoot></table></div>
    <div class="pr-foot">Gerado em ${dataLonga(HOJE)} · Best Franquias</div>
  </div>`;
}
async function baixarPdfRoyalties(fid, m) {
  toast("Gerando PDF…");
  try {
    const reg = await spcRegDoMes(m);
    if (!reg) throw new Error(`Nenhuma planilha do SplitC registrada em ${mesLongo(m)}. Suba a planilha em Comparativo SplitC.`);
    const d = dadosNotaSplitc(fid, reg);
    if (!d.ls.length) throw new Error(`Nenhuma linha desta unidade está classificada como Confere no Comparativo SplitC de ${mesLongo(m)}.`);
    await salvaPdf(htmlPdfRoyalties(d), nomeSolicitacao("da nota de royalties", d.f, m)); toast("PDF baixado");
  } catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
}
/* ---- Solicitar pagamento ao financeiro (nota de faturamento → financeiro paga a comissão ao franqueado) ---- */
// Valores das linhas da unidade classificadas como Confere no Comparativo SplitC do mês (dadosNotaSplitc): valor a pagar =
// comissão do franqueado = faturamento líquido − royalties. As notas de faturamento registradas no mês vão com o anexo
// (link público para abrir sem login).
function htmlPdfPagamento(d, links) {
  const f = d.f, m = d.m, ns = DB.notas.filter(n => n.franquiaId === f.id && n.mes === m && n.tipo === "faturamento"), np = d.ls.length;
  const cnpj = f.cnpj ? MASCARAS.cnpj(f.cnpj) : "CNPJ não cadastrado", ref = `${MESES_L[+m.slice(5) - 1]} de ${m.slice(0,4)}`;
  const dados = [["Mês e ano de referência", ref], ["Unidade franqueada", uniLabel(f)], ["Responsável pela unidade", f.responsavel || "—"], ["Nome da unidade", f.nome], ["CNPJ da unidade franqueada", cnpj]].filter(([, v]) => v);
  return `<div class="pdf-rel pdf-pag">
    <div class="pr-head"><img src="${LOGO_BRANCO}" alt="best Franquias"><div class="pr-head-t"><div class="pr-over">Pagamento de comissões</div><div class="pr-tit">Solicitação de pagamento</div></div></div>
    <div class="pr-id">
      <div class="pr-quem">${fotoPdf(f)}<div><div class="pr-over pr-muted">Franqueado</div><div class="pr-nome">${esc(nomeUni(f))}</div><span class="pr-pill">${esc(uniLabel(f))}</span></div></div>
      <div class="pr-ref"><div><span>Mês de referência</span><b>${MESES_L[+m.slice(5) - 1]}</b></div><div><span>Ano de referência</span><b>${m.slice(0,4)}</b></div></div>
    </div>
    <p class="pg-intro">Olá, pessoal. Segue a nota fiscal de faturamento da unidade abaixo, para o pagamento das comissões de ${esc(ref)}.</p>
    <div class="pg-hero pdf-avoid">
      <div class="pg-val"><span>Valor a pagar ao franqueado</span><b class="num">${brl(d.rep)}</b><small>Comissão pelas notas fiscais emitidas</small></div>
      <div class="pg-cnpj"><span>Pague para este CNPJ</span><b class="num">${esc(cnpj)}</b><small>${esc(f.responsavel || nomeUni(f))} · ${esc(uniLabel(f))}</small></div>
    </div>
    <div class="pr-sec">Dados da unidade</div>
    <div class="pr-desc pdf-avoid">${dados.map(([t, v]) => `<div><span>${t}</span><b class="${t.startsWith("CNPJ") ? "num" : ""}">${esc(v)}</b></div>`).join("")}</div>
    <div class="pr-sec">Memória de cálculo do valor a pagar</div>
    <div class="pr-desc pdf-avoid">
      <div><span>Faturamento líquido do franqueado<small>${np} parcela${np === 1 ? "" : "s"} classificada${np === 1 ? "" : "s"} como Confere no Comparativo SplitC de ${esc(ref)}</small></span><b class="num">${brl(d.liq)}</b></div>
      <div><span>(−) Royalties pagos pelo franqueado à Best Franquias</span><b class="num">${brl(d.roy)}</b></div>
      <div class="hl"><span>(=) Valor total a ser pago de comissão ao franqueado</span><b class="num">${brl(d.rep)}</b></div>
    </div>
    <div class="pr-sec">Notas fiscais anexadas</div>
    <div class="pg-notas pdf-avoid">${ns.map((n, i) => `<div class="pg-nota"><div><b>Nota ${i + 1}${ns.length > 1 ? ` de ${ns.length}` : ""}</b><span class="num">${brl(n.valor)}${n.cnpjTom ? ` · tomador ${esc(MASCARAS.cnpj(n.cnpjTom))}` : ""}</span></div>
      ${links[n.id] ? `<a class="pg-btn" href="${esc(links[n.id])}" target="_blank" rel="noopener">Abrir nota fiscal</a>` : `<span class="pg-sem">Nota ainda sem anexo</span>`}</div>`).join("")}</div>
    <div class="pr-foot">Gerado em ${dataLonga(HOJE)} · Best Franquias</div>
  </div>`;
}
async function baixarPdfPagamento(fid, m) {
  toast("Gerando PDF…");
  try {
    const reg = await spcRegDoMes(m);
    if (!reg) throw new Error(`Nenhuma planilha do SplitC registrada em ${mesLongo(m)}. Suba a planilha em Comparativo SplitC.`);
    const d = dadosNotaSplitc(fid, reg);
    if (!d.ls.length) throw new Error(`Nenhuma linha desta unidade está classificada como Confere no Comparativo SplitC de ${mesLongo(m)}.`);
    const ns = DB.notas.filter(n => n.franquiaId === fid && n.mes === m && n.tipo === "faturamento" && n.anexo), links = {};
    await Promise.all(ns.map(async n => { const r = await api("POST", `/notas/${n.id}/link-anexo`, {}); links[n.id] = `${location.origin}/comissoes/anexo/${r.token}`; }));
    await salvaPdf(htmlPdfPagamento(d, links), nomeSolicitacao("de pagamento", d.f, m));
    toast("PDF baixado");
  } catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
}
// Solicitar nota ao franqueado: nos 3 pontinhos da nota de faturamento, com a unidade e o mês da nota
async function solicitarNotaDaNota(fid, m) {
  toast("Gerando PDF…");
  try { await baixarPdfRelatorio(fid, m); toast("PDF baixado"); }
  catch (x) { toast(x.message || "Não deu para gerar o PDF.", true); }
}
/* ---- Notas fiscais ---- */
// Notas fiscais: uma linha por unidade (sanfona com as notas dela). Abre no mês anterior ao atual.
// Pendências do mês: unidade ativa com parcela no mês e sem nota de faturamento do franqueado, sem nota de royalties, e notas sem anexo.
let NF = {m: addM(MES_ATUAL, -1), f:"", t:"", a:"", p:"", ab: new Set()};
const NF_FALTA = {faturamento: "Nota de faturamento do franqueado", royalty: "Nota de royalties"};
function nfUnidades() {
  const M = NF.m, franq = isFranq();
  const okNota = n => (!M || n.mes === M) && (!NF.t || n.tipo === NF.t || (franq && NF.t === "royalty" && n.tipo === "master")) && (!NF.a || (NF.a === "inserido" ? !!n.anexo : !n.anexo));
  const fs = DB.franquias.filter(f => !NF.f || f.id === NF.f);
  // só cobra nota da unidade que tem parcela (que conta) no mês: sem venda a receber no mês, não há nota a emitir
  const comVenda = new Set(M ? linhas().filter(l => l.mes === M).map(l => l.venda.franquiaId) : []);
  return fs.map(f => {
    const todas = DB.notas.filter(n => n.franquiaId === f.id && (!M || n.mes === M));
    const ns = todas.filter(okNota).sort((a, b) => b.mes.localeCompare(a.mes) || Object.keys(TIPOS_NOTA).indexOf(a.tipo) - Object.keys(TIPOS_NOTA).indexOf(b.tipo));
    // o que falta registrar só faz sentido com um mês escolhido, e só para unidade ativa
    const falta = M && f.ativa && comVenda.has(f.id) ? Object.keys(NF_FALTA).filter(t => (!NF.t || NF.t === t) && !todas.some(n => n.tipo === t)) : [];
    const semAnexo = ns.filter(n => !n.anexo).length;
    return {f, ns, falta, semAnexo};
  }).filter(u => u.ns.length || u.falta.length)
    .filter(u => !NF.a || u.ns.length)
    .filter(u => !NF.p || (NF.p === "faturamento" || NF.p === "royalty" ? u.falta.includes(NF.p) : NF.p === "anexo" ? u.semAnexo : u.falta.length || u.semAnexo))
    .sort((a, b) => String(a.f.codigo).localeCompare(String(b.f.codigo)));
}
function nfCards() {
  const M = NF.m, f0 = NF.p; NF.p = ""; const us = nfUnidades(); NF.p = f0;
  const fat = us.filter(u => u.falta.includes("faturamento")).length, roy = us.filter(u => u.falta.includes("royalty")).length, anx = sum(us, u => u.semAnexo);
  const card = (k, tit, v, sub, cls = "") => `<button type="button" class="kpi nf-kpi ${cls} ${v === 0 ? "zero" : ""} ${NF.p === k ? "on" : ""}" onclick="NF.p=NF.p==='${k}'?'':'${k}';telaNotas()" aria-pressed="${NF.p === k}"><div class="overline">${tit}</div><div class="v num">${v}</div><div class="d">${sub}</div></button>`;
  const semMes = "Escolha um mês para ver";
  return `<div class="kpis nf-kpis">
    ${card("todas", "Total de pendências", fat + roy + anx, M ? `em ${mesLongo(M)}` : "Notas sem anexo", "brand")}
    ${card("faturamento", "Notas de faturamento a registrar", M ? fat : "—", M ? `unidade${fat === 1 ? "" : "s"} sem nota de faturamento do franqueado` : semMes)}
    ${card("royalty", "Notas de royalties a registrar", M ? roy : "—", M ? `unidade${roy === 1 ? "" : "s"} sem nota de royalties` : semMes)}
    ${card("anexo", "Notas sem anexo", anx, `nota${anx === 1 ? "" : "s"} registrada${anx === 1 ? "" : "s"} sem o arquivo`)}
  </div>`;
}
function nfAlterna(fid) {
  const abre = !NF.ab.has(fid); abre ? NF.ab.add(fid) : NF.ab.delete(fid);
  document.querySelectorAll(`[data-nfu="${fid}"]`).forEach(tr => tr.hidden = !abre);
  const b = document.querySelector(`[data-nfb="${fid}"]`); if (b) { b.setAttribute("aria-expanded", abre); b.closest("tr").classList.toggle("aberta", abre); }
}
// Anexo da nota de faturamento ou de royalties: só quando o Comparativo SplitC do mês da nota não tem linha da unidade
// classificada como Divergente. NF_DIV[mês] = promessa com .v (unidade → quantidade de linhas Divergente) ou .erro.
const NF_DIV = {};
function nfDivMes(m) {
  if (!NF_DIV[m]) { const p = spcRegDoMes(m).then(reg => { const mp = new Map(); if (reg) spcCruzar(reg).forEach(r => { if (r.f?.id && r.marca?.situacao === "divergente") mp.set(r.f.id, (mp.get(r.f.id) || 0) + 1); }); p.v = mp; }, e => { p.erro = e.message || "erro"; }); NF_DIV[m] = p; }
  return NF_DIV[m];
}
// Trava por divergência da unidade no mês (acao = "anexar" ou "registrar"). Sem planilha no mês, não trava.
function nfDivUni(fid, m, acao) {
  if (!NF_DIV[m]) nfDivMes(m).then(() => { if ((location.hash || "").split("/")[1] === "notas") telaNotas(); });
  const p = NF_DIV[m];
  if (p.erro) return {txt: "Não deu para conferir o Comparativo SplitC do mês. Recarregue a página para tentar de novo."};
  if (!p.v) return {txt: "Conferindo o Comparativo SplitC do mês…"};
  const q = p.v.get(fid) || 0;
  return q ? {txt: `Para ${acao} a nota, a unidade não pode ter linha classificada como Divergente no Comparativo SplitC de ${mesLongo(m)}. Hoje ${q === 1 ? "há 1 linha" : `há ${q} linhas`} como Divergente.`} : null;
}
const nfAnexoBloq = n => n.tipo === "faturamento" || n.tipo === "royalty" ? nfDivUni(n.franquiaId, n.mes, "anexar") : null;
const nfBtnAnexo = n => { const bq = nfAnexoBloq(n); return bq ? `<button type="button" class="btn-add bloq" aria-disabled="true" data-tip="${esc(bq.txt)}" aria-label="Adicionar anexo indisponível. ${esc(bq.txt)}">${icon("plus")}Adicionar</button>`
  : `<button type="button" class="btn-add" onclick="anexarNota('${n.id}')" title="Anexo pendente: clique para escolher o arquivo">${icon("plus")}Adicionar</button>`; };
// Documento para solicitação (coluna da nota): faturamento = PDF para o franqueado emitir a nota; royalties = PDF para o financeiro
function docSolicitacao(n) {
  if (n.tipo === "faturamento") return `<button type="button" class="btn btn-ghost btn-s nf-doc" data-menu="sol-${n.id}" aria-haspopup="menu" onclick="menuSolicitar(this,'${n.franquiaId}','${n.mes}')">${icon("download")}Solicitar${icon("chevron-down")}</button>`;
  if (n.tipo === "royalty") return `<button type="button" class="btn btn-ghost btn-s nf-doc" onclick="baixarPdfRoyalties('${n.franquiaId}','${n.mes}')" title="Baixar o PDF para o financeiro emitir a nota de royalties">${icon("download")}Solicitar nota de royalties</button>`;
  return "";
}
// "Solicitar" da nota de faturamento: lista com os dois PDFs
function menuSolicitar(btn, fid, m) {
  openMenu(btn, `<button type="button" onclick="closeMenu();solicitarNotaDaNota('${fid}','${m}')">${icon("download")}Nota ao franqueado</button>
    <button type="button" onclick="closeMenu();baixarPdfPagamento('${fid}','${m}')">${icon("download")}Pagamento ao financeiro</button>`);
}
function tabelaNotas(us) {
  if (!us.length) return `<div class="empty">Nenhuma unidade com esses filtros.</div>`;
  const franq = isFranq(), abertaSempre = franq || !!NF.f || us.length === 1;
  const linhaNota = (n, aberta) => `<tr class="nf-nota" data-nfu="${n.franquiaId}" ${aberta ? "" : "hidden"}>
      <td><span class="badge ${n.tipo === "faturamento" ? "b-brand" : "b-pend"}">${franq && n.tipo === "master" ? TIPOS_NOTA.royalty : TIPOS_NOTA[n.tipo]}</span></td>
      <td style="white-space:nowrap">${mesMedio(n.mes)}</td>
      <td>${n.anexo ? `<a class="badge b-ok" href="/v2/comissoes/api/arquivos/${encodeURIComponent(n.anexo.id)}" target="_blank" rel="noopener" title="${esc(n.anexo.nome)}" style="text-decoration:none">${icon("paperclip")}Ver</a>` : franq ? `<span class="pendente">Pendente</span>` : nfBtnAnexo(n)}</td>
      ${franq ? "" : `<td>${selSolicitacao(n)}</td><td>${docSolicitacao(n)}</td>`}
      <td class="r num"><b style="color:var(--text-strong)">${brl(n.valor)}</b></td>
      <td class="r"><button class="icon-btn" data-menu="n-${n.id}" aria-label="Mais opções" onclick="menuNota(this,'${n.id}')">${icon("ellipsis-vertical")}</button></td></tr>`;
  const falta = (u, t) => { const bq = !franq && nfDivUni(u.f.id, NF.m, "registrar"); return franq ? `<span class="nf-falta">${NF_FALTA[t]}</span>`
    : bq ? `<button type="button" class="nf-falta bloq" aria-disabled="true" data-tip="${esc(bq.txt)}" aria-label="${NF_FALTA[t]}: registro indisponível. ${esc(bq.txt)}" onclick="event.stopPropagation()">${icon("plus")}${NF_FALTA[t]}</button>`
    : `<button type="button" class="nf-falta" title="Registrar a ${NF_FALTA[t].toLowerCase()} de ${esc(mesLongo(NF.m))}" onclick="event.stopPropagation();dlgNota(null,{franquiaId:'${u.f.id}',tipo:'${t}',mes:'${NF.m}'})">${icon("plus")}${NF_FALTA[t]}</button>`; };
  const cols = franq ? 5 : 7;
  return `<div class="tbl-wrap"><table class="nf-tbl" style="min-width:${franq ? 760 : 1060}px"><thead><tr><th>Unidade e tipo de nota</th><th>Mês da nota</th><th>Anexo</th>${franq ? "" : `<th>Solicitação por e-mail</th><th>Documento para solicitação</th>`}<th class="r">Valor da nota</th><th></th></tr></thead><tbody>
    ${us.map(u => { const ab = abertaSempre || NF.ab.has(u.f.id), n = u.ns.length; return `<tr class="nf-uni-l ${ab ? "aberta" : ""}" ${n ? `onclick="nfAlterna('${u.f.id}')"` : ""}>
      <td colspan="${cols - 2}"><div class="nf-uni-c">
        ${n ? `<button type="button" class="nf-seta" data-nfb="${u.f.id}" aria-expanded="${ab}" aria-label="Mostrar as notas da unidade" onclick="event.stopPropagation();nfAlterna('${u.f.id}')">${icon("chevron-right")}</button>` : `<button type="button" class="nf-seta vazia" disabled aria-label="Unidade sem notas no mês">${icon("chevron-right")}</button>`}
        ${avatarUni(u.f, "avatar-s nf-av")}<div class="nf-uni-n"><div class="nf-cod"><b class="num">${esc(u.f.codigo)}</b>${u.semAnexo ? `<span class="nf-sem-anexo">${u.semAnexo} sem anexo</span>` : ""}</div><span>${esc(nomeUni(u.f))}</span></div>
        <div class="nf-uni-s">${u.falta.map(t => falta(u, t)).join("")}</div>
      </div></td>
      <td></td><td></td></tr>
      ${u.ns.map(x => linhaNota(x, ab)).join("")}`; }).join("")}
    </tbody></table></div>`;
}
// Solicitação por e-mail: opções por tipo de nota, cada uma com a sua cor ("" = a primeira, padrão)
const SOLIC = {
  faturamento: {"": ["Solicitar ao cliente", "verm"], solicitado_cliente: ["Solicitado ao cliente", "amar"], enviado_cliente: ["Enviado pelo cliente", "amar"], pag_solicitado: ["Pagamento solicitado", "amar"], pag_realizado: ["Pagamento realizado", "verde"]},
  royalty: {"": ["Solicitar ao financeiro", "verm"], solicitada_fin: ["Solicitada ao financeiro", "amar"], enviada_fin: ["Enviada pelo financeiro", "amar"], enviada_franq: ["Enviada ao franqueado", "verde"]},
  outra: {"": ["Selecione", "nada"], solicitado: ["Solicitado", "amar"], enviado: ["Enviado ao cliente", "verde"]}
};
const solOpc = n => SOLIC[n.tipo] || SOLIC.outra;
const solCls = (n, v) => `select st-sel sol-sel sol-${(solOpc(n)[v] || solOpc(n)[""])[1]}`;
const selSolicitacao = n => `<select class="${solCls(n, n.solicitacao || "")}" aria-label="Solicitação por e-mail" onchange="mudaSolicitacao('${n.id}',this)">${Object.entries(solOpc(n)).map(([k, [t]]) => `<option value="${k}" ${(n.solicitacao || "") === k ? "selected" : ""}>${t}</option>`).join("")}</select>`;
function mudaSolicitacao(id, sel) {
  const n = DB.notas.find(x => x.id === id), v = sel.value, antes = n.solicitacao || "";
  if (v === "pag_realizado") { sel.value = antes; return dlgPagamentoNota(n, sel); } // só muda depois do aviso das parcelas
  sel.className = solCls(n, v);
  acao(() => api("PATCH", `/notas/${id}/solicitacao`, {solicitacao: v}), "Solicitação: " + solOpc(n)[v][0] + (antes === "pag_realizado" ? ". O status das parcelas não mudou" : ""), sel).then(ok => { if (ok) n.solicitacao = v; else render(); });
}
// "Pagamento realizado" na nota de faturamento: avisa quais parcelas passam para Pago. São as linhas Confere do Comparativo SplitC
// do mês, do CNPJ da nota (as mesmas que formam o valor dela). As planilhas são lidas de novo: a classificação pode ter mudado.
async function dlgPagamentoNota(n, sel) {
  let d = null; sel.disabled = true;
  try {
    SPC.lista = await api("GET", "/splitc");
    const x = SPC.lista.find(y => y.mes === n.mes);
    if (x) d = dadosNotaSplitc(n.franquiaId, SPC.cache[x.id] = await api("GET", "/splitc/" + x.id));
  } catch (e) { if (e.message !== "Sessão expirada") toast(e.message, true); return; } finally { sel.disabled = false; }
  const f = franqById(n.franquiaId), g = d && (d.notas.find(y => digitos(y.cnpj) === digitos(n.cnpjTom)) || (d.notas.length === 1 ? d.notas[0] : null));
  const ls = g ? g.ls : [], com = ls.filter(l => l.s), sem = ls.filter(l => !l.s), mudam = com.filter(l => stOf(l.s.pc) !== "pago"), k = mudam.length;
  const vazias = com.filter(l => l.s.pc.recebida == null), q = vazias.length, digitadas = com.length - q;
  const pl = (x, um, varios) => x === 1 ? um : `${x} ${varios}`, st = pc => `<span class="badge ${{pago: "b-ok", nao_pago: "b-off"}[stOf(pc)] || "b-pend"}">${ST_NOME[stOf(pc)]}</span>`;
  const nota = (t, cls = "") => `<div class="note ${cls}" style="margin:12px 0 0">${icon("info")}<div>${t}</div></div>`;
  const dif = g ? r2(g.liq - n.valor) : 0;
  openDialog(`${dlgHead("Pagamento realizado", `Nota de faturamento de ${esc(mesLongo(n.mes))} · ${esc(uniLabel(f))} · ${esc(nomeUni(f))}`)}
    <p style="margin:0 0 12px">${k ? `Ao confirmar, ${k === 1 ? "a parcela desta nota passa" : `as <b>${k} parcelas</b> desta nota passam`} para <b>Pago</b> em Vendas${q ? ", com a <b>comissão recebida</b> igual à provisionada" : ""}.`
      : q ? "As parcelas desta nota já estão como <b>Pago</b> em Vendas. Ao confirmar, a <b>comissão recebida</b> que está vazia fica igual à provisionada."
      : com.length ? "As parcelas desta nota já estão como <b>Pago</b> em Vendas. Só a etapa da nota vai mudar."
      : "Não encontrei parcelas desta nota: nenhuma linha <b>Confere</b> dela no Comparativo SplitC está ligada a uma parcela. Só a etapa da nota vai mudar."}</p>
    ${com.length ? `<div class="tbl-wrap spc-pl-tab"><table class="compact pag-nf"><thead><tr><th>Cliente</th><th>Parcela</th><th class="r">Valor líquido</th><th class="r">Comissão recebida</th><th>Status</th></tr></thead><tbody>
      ${com.map(l => `<tr><td><b>${esc(l.cliente || "—")}</b><span class="muted">${esc(l.venda.numeroApolice || "sem apólice")}</span></td><td>${esc(mesMedio(l.mes))}<span class="muted">${esc(l.parc)}</span></td><td class="r num">${brl(l.liquido)}</td><td class="r num">${l.s.pc.recebida == null ? `<b>${brl(l.rep)}</b>` : `${brl(l.s.pc.recebida)}<span class="muted">já digitada</span>`}</td>
        <td class="pag-nf-st">${st(l.s.pc)}${stOf(l.s.pc) === "pago" ? "" : `${icon("chevron-right")}<span class="badge b-ok">Pago</span>`}</td></tr>`).join("")}</tbody></table></div>` : ""}
    ${digitadas && (k || q) ? nota(`${pl(digitadas, "Uma parcela já tem", "parcelas já têm")} a comissão recebida digitada. Esse valor não muda.`) : ""}
    ${sem.length ? nota(`${pl(sem.length, "Uma linha", "linhas")} da nota (${brl(sum(sem, l => l.liquido))}) não ${sem.length === 1 ? "tem" : "têm"} parcela cadastrada em Vendas, então não há o que marcar.`) : ""}
    ${g && Math.abs(dif) > CMP_TOL ? nota(`O valor da nota é ${brl(n.valor)}, mas as linhas Confere somam hoje ${brl(g.liq)}. Confira a lista antes de confirmar.`) : ""}
    <div class="dialog-foot" style="margin-top:20px"><button class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" id="pg-ok">${icon("check")}${k || q ? "Confirmar pagamento" : "Mudar a etapa"}</button></div>`, "pag-nf-dlg");
  $("#pg-ok").onclick = e => acao(async () => {
    const r = await api("PATCH", `/notas/${n.id}/solicitacao`, {solicitacao: "pag_realizado", parcelas: com.filter(l => mudam.includes(l) || vazias.includes(l)).map(l => ({vendaId: l.venda.id, idx: l.s.idx, mes: l.s.mes}))});
    closeDialog(); return r;
  }, r => "Pagamento realizado" + (r.pagas ? ` · ${r.pagas} parcela${r.pagas === 1 ? " marcada" : "s marcadas"} como Pago` : r.preenchidas ? " · comissão recebida preenchida" : ""), e.currentTarget);
}
function menuNota(btn, id) {
  const n = DB.notas.find(x => x.id === id);
  if (isFranq()) return openMenu(btn, `${n.anexo ? `<a href="/v2/comissoes/api/arquivos/${encodeURIComponent(n.anexo.id)}" target="_blank" rel="noopener" onclick="closeMenu()">${icon("paperclip")}Abrir anexo</a>` : ""}
    <button onclick="closeMenu();dlgRelatorio('${n.franquiaId}','${n.mes}')">${icon("file-text")}Relatório do mês</button>`);
  openMenu(btn, `<button onclick="closeMenu();dlgNota('${id}')">${icon("pencil")}${n.anexo ? "Editar" : "Editar e anexar a nota"}</button>
    <button class="danger" onclick="closeMenu();confirmar('Excluir nota?','O registro da nota sai do sistema.','Excluir',b=>acao(async()=>{await api('DELETE','/notas/${id}');closeDialog();},'Nota excluída',b))">${icon("trash-2")}Excluir</button>`);
}
function telaNotas() {
  const M = NF.m, us = nfUnidades();
  const opMes = [...new Set(linhas().map(l => l.mes).concat(DB.notas.map(n => n.mes), [addM(MES_ATUAL, -1)]))].filter(m => m < MES_ATUAL).sort().reverse();
  shell("notas", `
    <div class="page-head"><div><div class="overline">Fechamento do mês</div><h1>Notas fiscais</h1><p class="muted">Notas de cada unidade${M ? ` em ${mesLongo(M)}` : ""}. Abra a unidade para ver as notas dela.</p></div>
      ${isFranq() ? "" : `<div class="head-acoes"><button class="btn btn-primary" data-menu="nova-nota" aria-haspopup="menu" onclick="menuNovaNota(this)">${icon("plus")}Registrar nota${icon("chevron-down")}</button></div>`}</div>
    <div class="filters">
      <select class="select" aria-label="Mês" onchange="NF.m=this.value;telaNotas()"><option value="">Todos os meses</option>${opMes.map(m => `<option value="${m}" ${M===m?"selected":""}>${mesLongo(m)}</option>`).join("")}</select>
      <select class="select" aria-label="Unidade" onchange="NF.f=this.value;telaNotas()" ${isFranq() ? "hidden" : ""}><option value="">Todas as unidades</option>${DB.franquias.map(f => `<option value="${f.id}" ${NF.f===f.id?"selected":""}>${esc(f.codigo)} · ${esc(nomeUni(f))}</option>`).join("")}</select>
      <select class="select" aria-label="Tipo de nota" onchange="NF.t=this.value;telaNotas()"><option value="">Todos os tipos de nota</option>${Object.entries(TIPOS_NOTA).filter(([k]) => !(isFranq() && k === "master")).map(([k,v]) => `<option value="${k}" ${NF.t===k?"selected":""}>${v}</option>`).join("")}</select>
      <select class="select" aria-label="Anexos" onchange="NF.a=this.value;telaNotas()"><option value="">Todos os anexos</option><option value="pendente" ${NF.a==="pendente"?"selected":""}>Pendente</option><option value="inserido" ${NF.a==="inserido"?"selected":""}>Inserido</option></select>
    </div>
    ${nfCards()}
    <div class="card"><div class="card-head"><h2>Unidades franqueadas</h2>${NF.p ? `<button type="button" class="btn btn-ghost btn-s" onclick="NF.p='';telaNotas()">${icon("x")}Mostrar todas</button>` : ""}</div>${tabelaNotas(us)}</div>`);
}
// Campo com busca: digite parte do texto (número da unidade ou nome) e escolha da lista. O id escolhido fica num campo oculto.
// Campo com busca: clique para ver todas as opções ou digite parte do número/nome. O id escolhido fica num campo oculto.
function busca(id, label, opcoes, valor, placeholder, desabilitado) {
  const sel = opcoes.find(o => o.valor === valor);
  return `<div class="field cb"><label for="${id}-b">${label}</label><div class="cb-box"><input class="input cb-in" id="${id}-b" value="${esc(sel ? sel.rotulo : "")}" placeholder="${esc(placeholder)}" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="${id}-l" ${desabilitado ? "disabled" : ""}><button type="button" class="cb-seta" tabindex="-1" aria-label="Mostrar opções" ${desabilitado ? "disabled" : ""}>${icon("chevron-down")}</button><div class="cb-lista" id="${id}-l" role="listbox" hidden></div></div>
    <input type="hidden" id="${id}" value="${esc(sel ? sel.valor : "")}"><script type="application/json" id="${id}-o">${JSON.stringify(opcoes).replace(/</g, "\\u003c")}</script><span class="help" id="${id}-h"></span></div>`;
}
// Busca no rótulo e, se a opção tiver, num texto extra (ex.: número da apólice sem pontuação). "html" (opcional) é o que aparece na lista.
const achaOpcao = (o, txt) => normal(o.rotulo).includes(txt) || (o.busca && normal(o.busca).includes(txt.replace(/[^\p{L}\d]/gu, "")));
function ligaBusca(id, msgNada = "Nenhuma unidade encontrada. Escolha uma opção da lista.") {
  const b = $("#" + id + "-b"), h = $("#" + id), dados = $("#" + id + "-o"); if (!b || !h || !dados) return;
  const opcoes = JSON.parse(dados.textContent), ajuda = $("#" + id + "-h"), lista = $("#" + id + "-l"), seta = b.parentNode.querySelector(".cb-seta");
  const escolhe = o => { b.value = o ? o.rotulo : ""; ajuda.textContent = ""; fecha(); const novo = o ? o.valor : ""; if (novo !== h.value) { h.value = novo; h.dispatchEvent(new Event("change")); } };
  const fecha = () => { lista.hidden = true; b.setAttribute("aria-expanded", "false"); };
  const abre = (todas) => {
    const sel = opcoes.find(o => o.valor === h.value), txt = normal(b.value.trim());
    const vis = todas || (sel && b.value === sel.rotulo) || !txt ? opcoes : opcoes.filter(o => achaOpcao(o, txt));
    lista.innerHTML = vis.length ? vis.map(o => `<div class="cb-op ${o.valor === h.value ? "on" : ""}" role="option" data-v="${esc(o.valor)}">${o.html || esc(o.rotulo)}</div>`).join("") : `<div class="cb-vazio">Nenhuma opção encontrada</div>`;
    lista.hidden = false; b.setAttribute("aria-expanded", "true");
    lista.querySelector(".on")?.scrollIntoView({block:"nearest"});
  };
  lista.addEventListener("mousedown", e => { const op = e.target.closest(".cb-op"); if (op) { e.preventDefault(); escolhe(opcoes.find(o => o.valor === op.dataset.v)); } });
  seta.addEventListener("mousedown", e => { e.preventDefault(); if (lista.hidden) { b.focus(); abre(true); } else fecha(); });
  b.addEventListener("focus", () => { b.select(); abre(true); });
  b.addEventListener("click", () => { if (lista.hidden) abre(true); });
  b.addEventListener("input", () => abre(false));
  b.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); const p = lista.querySelector(".cb-op"); if (!lista.hidden && p) escolhe(opcoes.find(o => o.valor === p.dataset.v)); }
    if (e.key === "Escape" && !lista.hidden) { e.stopPropagation(); fecha(); }
  });
  b.addEventListener("blur", () => {
    fecha();
    const txt = normal(b.value.trim()), sel = opcoes.find(o => o.valor === h.value);
    if (sel && b.value === sel.rotulo) return;
    if (!txt) return escolhe(null);
    const exato = opcoes.find(o => normal(o.rotulo) === txt || (o.codigo && normal(o.codigo) === txt)), c = opcoes.filter(o => achaOpcao(o, txt));
    if (exato || c.length === 1) escolhe(exato || c[0]);
    else { if (h.value) { h.value = ""; h.dispatchEvent(new Event("change")); } ajuda.textContent = msgNada; }
  });
}
// Anexa o arquivo direto da lista de notas ("+ Adicionar")
function anexarNota(id) {
  const n = DB.notas.find(x => x.id === id), bq = nfAnexoBloq(n);
  if (bq) return toast(bq.txt, true);
  const inp = document.createElement("input");
  inp.type = "file"; inp.accept = ".pdf,.xml,image/*";
  inp.onchange = () => {
    const f = inp.files[0]; if (!f) return;
    if (f.size > 10 * 1024 * 1024) return toast("O arquivo passa de 10 MB.", true);
    acao(async () => {
      const anexoId = await enviaArquivo({file: f});
      await api("PUT", "/notas/" + id, {franquiaId:n.franquiaId, mes:n.mes, tipo:n.tipo, valor:n.valor, cnpjEmit:n.cnpjEmit, cnpjTom:n.cnpjTom, anexoId, comissao:n.comissao});
    }, "Anexo adicionado");
  };
  inp.click();
}
// Campos da nota mudam conforme o tipo. Emitente e tomador saem dos cadastros, sem digitação:
// taxa e royalty: Best Franquias → unidade; faturamento: unidade → CNPJ escolhido; master: master → Best Franquias.
// "Registrar nota": primeiro a lista dos tipos logo abaixo do botão; o modal abre já com o tipo escolhido
function menuNovaNota(btn) {
  openMenu(btn, `<div class="menu-head"><b>Registrar nota fiscal</b><span>Escolha o tipo de nota</span></div>${Object.entries(TIPOS_NOTA).map(([k, v]) => `<button type="button" onclick="closeMenu();dlgNota(null,{franquiaId:NF.f,tipo:'${k}',mes:NF.m})">${icon("file-text")}${v}</button>`).join("")}`);
}
function dlgNota(id, pre = {}) {
  const ed = id ? DB.notas.find(n => n.id === id) : null;
  const n = ed || {franquiaId:pre.franquiaId || "", mes:pre.mes || "", tipo:pre.tipo || "", valor:0, cnpjEmit:"", cnpjTom:"", anexo:null};
  let anexo = n.anexo;
  const fr = DB.config.franqueadora;
  const masterById = mid => (DB.masters || []).find(m => m.id === mid);
  const mEd = ed && ed.tipo === "master" && (DB.masters || []).find(m => digitos(m.cnpj) && digitos(m.cnpj) === digitos(ed.cnpjEmit));
  const st = {tipo:n.tipo, franquiaId:n.franquiaId, masterId:(mEd || masterDe(franqById(n.franquiaId)) || {}).id || "",
    // mês de referência num campo só ("Novembro - 2026"); nota nova vem no mês anterior ao atual
    mes:n.mes || addM(MES_ATUAL, -1), valor:n.valor ? fmtIn(n.valor) : "", bz:n.tipo === "faturamento" ? n.cnpjTom : "",
    comissao:ed && ed.tipo === "faturamento" ? fmtIn(ed.comissao != null ? ed.comissao : r2(ed.valor * (franqById(ed.franquiaId)?.comissao ?? 65) / 100)) : ""};
  let mexeuComissao = false; // nota antiga intocada mantém o valor gravado
  const masterIni = st.masterId; // ao editar, a unidade original continua na lista do master original
  const unidades = () => st.tipo !== "master" ? DB.franquias : DB.franquias.filter(f => st.masterId && (f.masterId === st.masterId || (ed && f.id === ed.franquiaId && st.masterId === masterIni)));
  const fixo = (iid, label, help = "") => `<div class="field"><label for="${iid}">${label}</label><input class="input num" id="${iid}" readonly tabindex="-1"><span class="help" id="${iid}-h">${help}</span></div>`;
  const C = {
    uni: () => { const us = unidades(), vazio = st.tipo === "master" ? (st.masterId ? (us.length ? "Selecione a unidade" : "Nenhuma unidade ligada a este master") : "Escolha o master franqueado primeiro") : "Selecione a unidade";
      return busca("n-f", "Unidade franqueada", us.map(f => ({valor:f.id, rotulo:f.codigo + " · " + nomeUni(f), codigo:f.codigo})), st.franquiaId, vazio === "Selecione a unidade" ? "Digite o número da unidade ou o nome" : vazio, st.tipo === "master" && !us.length); },
    cnpjUni: () => fixo("n-cu", "CNPJ da unidade franqueada"),
    cnpjBest: () => fixo("n-cb", "CNPJ emissor Best Franquias", esc(fr.nome || "")),
    master: () => `<div class="field"><label for="n-ms">Master franqueado</label><select class="select" id="n-ms"><option value="">Selecione o master franqueado</option>${(DB.masters || []).filter(m => m.ativo || m.id === st.masterId).map(m => `<option value="${m.id}" ${st.masterId===m.id?"selected":""}>${esc(m.nome)}</option>`).join("")}</select></div>`,
    cnpjMaster: () => fixo("n-cm", "CNPJ do master franqueado"),
    periodo: () => `<div class="field"><label for="n-m">Mês de referência</label><select class="select" id="n-m">${[...new Set([...OPC_MESES.filter(m => m <= MES_ATUAL), st.mes])].filter(Boolean).sort().reverse().map(m => `<option value="${m}" ${st.mes === m ? "selected" : ""}>${MESES_L[+m.slice(5) - 1].replace(/^./, c => c.toUpperCase())} - ${m.slice(0, 4)}</option>`).join("")}</select></div>`,
    valor: () => `<div class="field"><label for="n-v">Valor da nota</label><div class="input-affix" style="max-width:260px"><span class="pre">R$</span><input class="input num" id="n-v" inputmode="decimal" data-mask="dinheiro" value="${esc(st.valor)}" placeholder="0,00" required></div></div>`,
    // Faturamento: digita-se a comissão; o valor da nota (faturamento líquido) é calculado e não se edita
    valorFat: () => `<div class="grid2" id="n-vals"><div class="field"><label for="n-vc">Valor de comissão</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="n-vc" inputmode="decimal" data-mask="dinheiro" value="${esc(st.comissao)}" placeholder="0,00" required></div></div>
      <div class="field"><label for="n-v">Valor da nota</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="n-v" value="${esc(st.valor)}" placeholder="0,00" readonly tabindex="-1" style="background:var(--neutral-50);color:var(--text-strong);font-weight:600"></div><span class="help" id="n-v-h"></span></div></div>`,
    auto: () => `<div class="nf-auto" id="n-auto"></div>`,
    bz: () => `<div class="field" id="n-bz-f"><label for="n-bz">CNPJ da seguradora do produto</label><input class="input num" id="n-bz" list="n-bz-l" value="${esc(MASCARAS.cnpj(st.bz))}" placeholder="Digite o CNPJ ou escolha da lista" data-mask="cnpj" inputmode="numeric" maxlength="18" autocomplete="off"><datalist id="n-bz-l">${DB.config.cnpjs.map(c => `<option value="${esc(MASCARAS.cnpj(c.cnpj))}">${esc(nomeBz(c))}</option>`).join("")}</datalist><span class="help" id="n-bz-h"></span></div>`
  };
  const ORDEM = {
    faturamento: ["uni", "periodo", "auto", "valorFat", "bz"],
    taxa: ["uni", "cnpjUni", "periodo", "valor"],
    // royalties nova: unidade, mês e o valor vindo do Comparativo SplitC (valor e CNPJs ficam escondidos)
    royalty: ed ? ["periodo", "valor", "uni", "cnpjUni", "cnpjBest"] : ["uni", "periodo", "auto", "valor", "cnpjUni", "cnpjBest"],
    master: ["master", "cnpjMaster", "uni", "periodo", "valor"]
  };
  // o tipo já vem escolhido (lista do botão "Registrar nota" ou a nota editada) e fica no título, sem campo
  openDialog(`${dlgHead(`${ed ? "Editar" : "Registrar"} nota fiscal de ${(TIPOS_NOTA[st.tipo] || "").toLowerCase()}`)}
  <form id="f-nota" novalidate>
    <input type="hidden" id="n-t" value="${esc(st.tipo)}">
    <div id="n-campos"></div>
    <div class="field" id="n-anexo" ${st.tipo ? "" : "hidden"}><label>Anexo da nota</label><label class="drop" id="n-drop" for="n-ap"></label><input id="n-ap" type="file" accept=".pdf,.xml,image/*" hidden></div>
    <div class="err" id="n-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar nota</button></div>
  </form>`);
  dropArquivo($("#n-drop"), $("#n-ap"), () => anexo, a => anexo = a);
  // edição: o anexo fica travado se a unidade tem linha Divergente no Comparativo SplitC do mês da nota
  if (ed) { const trava = () => { const bq = nfAnexoBloq(ed); if (!bq || !$("#n-ap")) return; $("#n-ap").disabled = true; $("#n-drop").classList.add("bloq"); $("#n-drop").removeAttribute("for"); $("#n-bloq")?.remove(); $("#n-anexo").insertAdjacentHTML("beforeend", `<p class="nf-bloq" id="n-bloq">${esc(bq.txt)}</p>`); };
    trava(); if (NF_DIV[ed.mes] && !NF_DIV[ed.mes].v) NF_DIV[ed.mes].then(trava); }
  const ler = () => {
    const v = s => { const el = $(s); return el ? el.value : null; };
    st.tipo = v("#n-t");
    [["franquiaId","#n-f"],["masterId","#n-ms"],["mes","#n-m"],["valor","#n-v"],["bz","#n-bz"],["comissao","#n-vc"]].forEach(([k,s]) => { const x = v(s); if (x !== null) st[k] = x; });
  };
  // preenche os CNPJs automáticos sem redesenhar os campos
  const atualiza = () => {
    ler();
    const f = franqById(st.franquiaId), m = masterById(st.masterId), put = (s, val, vazio) => { const el = $(s); if (el) { el.value = MASCARAS.cnpj(val); el.placeholder = vazio; } };
    put("#n-cu", f && f.cnpj, f ? "Unidade sem CNPJ cadastrado" : "Escolha a unidade");
    put("#n-cb", fr.cnpj, "Cadastre o CNPJ da franqueadora em Configurações");
    put("#n-cm", m && m.cnpj, m ? "Master sem CNPJ cadastrado" : "Escolha o master franqueado");
    calcNota();
    if (st.tipo === "faturamento" || st.tipo === "royalty") carregaAuto();
  };
  // valor da nota = comissão ÷ % de comissão da unidade (faturamento líquido)
  const calcNota = () => {
    const vc = $("#n-vc"), nv = $("#n-v"), h = $("#n-v-h"); if (!vc || !nv || autoSel != null) return;
    const f = franqById(st.franquiaId), pct = f ? (f.comissao ?? 65) : null, com = parseBR(vc.value);
    if (mexeuComissao || !st.valor) { st.valor = pct && com > 0 ? fmtIn(r2(com / (pct / 100))) : ""; nv.value = st.valor; }
    h.textContent = pct ? `Calculado: comissão ÷ ${pctf(pct)} (comissão da unidade). É o faturamento líquido.` : "Escolha a unidade para calcular.";
  };
  // Faturamento: com unidade e mês, busca no Comparativo SplitC as linhas Confere e separa uma nota por CNPJ.
  // Escolhido o CNPJ, valor da nota (soma dos líquidos), comissão e CNPJ vêm preenchidos (sem digitar).
  // nota de faturamento nova: só unidade, mês e o cartão do CNPJ (sem valores, CNPJ nem anexo; o anexo entra depois, pela lista)
  const novoFat = !ed && st.tipo === "faturamento";
  // nota de royalties nova: só unidade e mês; o valor = soma dos royalties (R) das linhas Confere do Comparativo SplitC
  const novoRoy = !ed && st.tipo === "royalty", novoAuto = novoFat || novoRoy;
  let autoChave = null, autoNotas = [], autoSel = null, autoTok = 0;
  const podeSalvar = () => { const b = $("#f-nota button[type=submit]"); if (b) b.disabled = novoAuto && autoSel == null; };
  const esconde = (sel, on) => { const el = $(sel); if (el) (el.closest(".field") || el).style.display = on ? "none" : ""; };
  const opcs = () => [...document.querySelectorAll("#n-auto .nf-opc")];
  const jaRegistrada = n => !n.semCnpj && DB.notas.some(x => x.tipo === "faturamento" && x.franquiaId === st.franquiaId && x.mes === st.mes && (!ed || x.id !== ed.id) && digitos(x.cnpjTom) === digitos(n.cnpj));
  const travaValores = on => { const vc = $("#n-vc"); if (!vc) return; vc.readOnly = on; vc.tabIndex = on ? -1 : 0; vc.classList.toggle("nf-fixo", on); };
  const marca = i => opcs().forEach((b, j) => { b.classList.toggle("on", j === i); b.setAttribute("aria-checked", j === i); });
  const aplicaAuto = i => {
    const n = autoNotas[i]; if (!n) return;
    autoSel = i; marca(i);
    st.comissao = fmtIn(n.rep); st.valor = fmtIn(n.liq); st.bz = n.semCnpj ? "" : n.cnpj;
    $("#n-vc").value = st.comissao; $("#n-v").value = st.valor; $("#n-bz").value = st.bz; $("#n-bz").dispatchEvent(new Event("input"));
    travaValores(true);
    $("#n-v-h").textContent = "";
    // o CNPJ já está no cartão escolhido: o campo só aparece quando as parcelas não têm CNPJ definido
    $("#n-bz-f").style.display = n.semCnpj ? "" : "none";
    $("#n-vals").style.display = "none"; // o valor está no cartão; comissão e valor da nota vão gravados sem aparecer
    podeSalvar();
    if (n.semCnpj) $("#n-bz-h").textContent = "Estas parcelas não têm CNPJ na venda nem na categoria: informe o CNPJ.";
  };
  const carregaAuto = async () => {
    const box = $("#n-auto"); if (!box) return;
    const chave = st.franquiaId + "|" + st.mes; if (chave === autoChave) return; autoChave = chave;
    const tok = ++autoTok, tinha = autoSel != null; autoNotas = []; autoSel = null; travaValores(false); podeSalvar();
    if (st.tipo === "faturamento") {
      $("#n-bz-f").style.display = novoFat ? "none" : ""; $("#n-vals").style.display = novoFat ? "none" : "";
      if (tinha) { st.comissao = st.valor = st.bz = ""; ["#n-vc", "#n-v", "#n-bz"].forEach(x => { $(x).value = ""; }); $("#n-bz-h").textContent = ""; calcNota(); }
    } else if (tinha) { st.valor = ""; $("#n-v").value = ""; }
    const msg = (t, aviso) => { box.innerHTML = `<div class="nf-auto-msg ${aviso ? "aviso" : ""}">${icon("info")}<span>${t}</span></div>`; };
    if (!st.franquiaId || !st.mes) return msg(`Escolha a unidade e o mês para buscar ${novoRoy ? "o valor" : "as notas"} no Comparativo SplitC.`);
    const m = mesLongo(st.mes);
    msg(`Buscando as parcelas Confere de ${m}…`);
    let reg; try { reg = await spcRegDoMes(st.mes); } catch (x) { if (tok === autoTok) msg("Não deu para ler o Comparativo SplitC: " + esc(x.message), true); return; }
    if (tok !== autoTok) return;
    const falta = novoAuto ? "Para registrar a nota, suba a planilha do mês e classifique as linhas da unidade como Confere." : "Preencha a comissão à mão.";
    if (!reg) return msg(`${m} ainda não tem planilha no Comparativo SplitC. ${falta}`, true);
    // nota nova de faturamento ou royalties: a unidade não pode ter linha Divergente no Comparativo SplitC do mês
    const dv = novoAuto ? spcCruzar(reg).filter(r => r.f?.id === st.franquiaId && r.marca?.situacao === "divergente").length : 0;
    if (dv) return msg(`Para registrar a nota, a unidade não pode ter linha classificada como Divergente no Comparativo SplitC de ${m}. Hoje ${dv === 1 ? "há 1 linha" : `há ${dv} linhas`} como Divergente: resolva no Comparativo SplitC antes.`, true);
    const d = dadosNotaSplitc(st.franquiaId, reg);
    if (!d.ls.length) return msg(`Esta unidade não tem linha classificada como Confere em ${m} no Comparativo SplitC. ${novoAuto ? "Classifique as linhas da unidade no Comparativo SplitC para registrar a nota." : "Preencha a comissão à mão."}`, true);
    if (novoRoy) {
      const f = franqById(st.franquiaId), ja = DB.notas.some(x => x.tipo === "royalty" && x.franquiaId === st.franquiaId && x.mes === st.mes);
      box.innerHTML = `<div class="nf-auto-head"><div><b>Nota de royalties</b><span>Soma dos royalties (R) das parcelas Confere de ${m} no Comparativo SplitC${d.semNota ? ` · ${d.semNota} de categoria sem nota ficou de fora` : ""}</span></div></div>
        <div class="nf-opcs"><div class="nf-opc on nf-opc-fixo"><span class="nf-opc-id">${digitos(f?.cnpj) ? `<b class="num">${esc(MASCARAS.cnpj(f.cnpj))}</b>` : `<b class="nf-sem-cnpj">Unidade sem CNPJ cadastrado</b>`}<span>${esc(f ? nomeUni(f) : "")} · tomador da nota</span></span>
        <span class="nf-opc-v"><b class="num">${brl(d.roy)}</b>${ja ? "<span><em>já registrada</em></span>" : ""}</span></div></div>
        <dl class="nf-conf" aria-label="Valores para conferência">${[["Comissão total recebida", d.bruto], ["Comissão total líquida", d.liq], ["Comissão do franqueado", d.rep], ["Royalties", d.roy]].map(([t, v]) => `<div><dt>${t}</dt><dd class="num">${brl(v)}</dd></div>`).join("")}</dl>`;
      if (!(d.roy > 0)) return;
      st.valor = fmtIn(d.roy); $("#n-v").value = st.valor; autoSel = 0; podeSalvar();
      return;
    }
    autoNotas = d.notas;
    const varias = d.notas.length > 1;
    box.innerHTML = `<div class="nf-auto-head"><div><b>${varias ? `${d.notas.length} notas a emitir` : "Nota a emitir"}</b><span>Parcelas Confere de ${m} no Comparativo SplitC${d.semNota ? ` · ${d.semNota} de categoria sem nota ficou de fora` : ""}</span></div>${varias ? `<div class="nf-auto-tot"><span>Total do mês</span><b class="num">${brl(d.liq)}</b></div>` : ""}</div>
      ${varias ? `<div class="nf-auto-dica">Registre uma nota para cada CNPJ. Escolha para qual é esta:</div>` : ""}
      <div class="nf-opcs" role="radiogroup" aria-label="CNPJ da nota">${d.notas.map((n, i) => `<button type="button" class="nf-opc ${n.semCnpj ? "sem" : ""}" role="radio" aria-checked="false" data-i="${i}">
        <span class="nf-radio"></span>
        <span class="nf-opc-id">${n.semCnpj ? `<b>CNPJ não definido</b><span>Venda e categoria sem CNPJ da nota</span>` : `<b class="num">${esc(n.cnpj)}</b><span>${esc(n.nome)}</span>`}</span>
        <span class="nf-opc-v"><b class="num">${brl(n.liq)}</b>${jaRegistrada(n) ? "<span><em>já registrada</em></span>" : ""}</span></button>`).join("")}</div>`;
    opcs().forEach(b => b.addEventListener("click", () => aplicaAuto(+b.dataset.i)));
    // nota nova: já escolhe o primeiro CNPJ que ainda não tem nota no mês; ao editar, só marca o da nota (os valores gravados ficam até clicar)
    if (ed) marca(d.notas.findIndex(n => !n.semCnpj && digitos(n.cnpj) === digitos(ed.cnpjTom)));
    else { const i = d.notas.findIndex(n => !n.semCnpj && !jaRegistrada(n)); aplicaAuto(i >= 0 ? i : 0); }
  };
  const desenha = () => {
    ler();
    autoChave = null;
    if (st.tipo === "master" && st.franquiaId && !unidades().some(f => f.id === st.franquiaId)) st.franquiaId = "";
    if (st.tipo === "master" && !st.franquiaId && unidades().length === 1) st.franquiaId = unidades()[0].id;
    $("#n-campos").innerHTML = (ORDEM[st.tipo] || []).map(k => C[k]()).join("");
    $("#n-anexo").hidden = !st.tipo || novoAuto;
    if (novoRoy) ["#n-v", "#n-cu", "#n-cb"].forEach(x => esconde(x, true));
    ligaBusca("n-f");
    const bz = $("#n-bz"); if (bz) { const nomeia = () => { const c = DB.config.cnpjs.find(x => digitos(x.cnpj) === digitos(bz.value)); $("#n-bz-h").textContent = c ? nomeBz(c) : ""; }; bz.addEventListener("input", nomeia); nomeia(); }
    ["#n-f","#n-m"].forEach(s => { const el = $(s); if (el) el.addEventListener("change", () => { if (s === "#n-f") mexeuComissao = true; atualiza(); }); });
    const vc = $("#n-vc"); if (vc) vc.addEventListener("input", () => { mexeuComissao = true; ler(); calcNota(); });
    const ms = $("#n-ms"); if (ms) ms.addEventListener("change", desenha);
    atualiza();
  };
  $("#n-t").addEventListener("change", desenha);
  desenha();
  $("#f-nota").onsubmit = async e => {
    e.preventDefault();
    ler();
    const er = $("#n-err"), fail = m => { er.hidden = false; er.textContent = m; };
    const tipo = st.tipo, f = franqById(st.franquiaId), m = masterById(st.masterId);
    if (!tipo) return fail("Escolha o tipo de nota.");
    if (tipo === "master" && !m) return fail("Escolha o master franqueado.");
    if (!f) return fail("Escolha a unidade.");
    if (!st.mes) return fail("Escolha o mês de referência.");
    if (tipo === "faturamento" && !(parseBR(st.comissao) > 0)) return fail("Informe o valor de comissão.");
    if (!(parseBR(st.valor) > 0)) return fail("Informe o valor da nota.");
    if (tipo === "faturamento" && digitos(st.bz).length !== 14) return fail("Informe o CNPJ da seguradora do produto (14 números).");
    if ((tipo === "taxa" || tipo === "royalty") && !digitos(f.cnpj)) return fail("Esta unidade não tem CNPJ cadastrado. Cadastre em Franquias.");
    if (tipo === "royalty" && !digitos(fr.cnpj)) return fail("Cadastre o CNPJ da franqueadora em Configurações.");
    if (tipo === "master" && !digitos(m.cnpj)) return fail("Este master não tem CNPJ cadastrado. Cadastre em Configurações.");
    const [cnpjEmit, cnpjTom] = tipo === "faturamento" ? [f.cnpj || "", MASCARAS.cnpj(st.bz)] : tipo === "master" ? [m.cnpj, fr.cnpj || ""] : [fr.cnpj || "", f.cnpj];
    await acao(async () => {
      const anexoId = await enviaArquivo(anexo);
      const dados = {franquiaId:f.id, mes:st.mes, tipo, valor:r2(parseBR(st.valor)), cnpjEmit, cnpjTom, anexoId,
        comissao: tipo === "faturamento" ? r2(parseBR(st.comissao)) : null, splitc: tipo === "faturamento" && autoSel != null};
      ed ? await api("PUT", "/notas/" + ed.id, dados) : await api("POST", "/notas", dados);
      closeDialog();
    }, "Nota salva", e.submitter);
  };
}

/* ---- Simulador de comissões (só administrador) ---- */
// 1) Lê o documento da apólice ou da negociação no navegador (PDF com texto; imagem não tem leitura automática).
// 2) Identifica produto, fornecedor, valor-base e cliente por palavras-chave e pelos nomes da tabela de repasse.
// 3) Busca a regra na tabela (GET /api/regras-comissao) e propõe as parcelas: o % da regra é o faturamento bruto,
//    depois sai o imposto do produto (21%) e o líquido se divide em comissão da unidade e royalties.
// Tudo o que foi identificado pode ser corrigido antes de criar a venda.
let REGRAS = null, SIM = null;
const SIM_ABA = {consorcio:"consorcio", vida:"vida", saude:"saude", previdencia:"previdencia", credito:"credito", cambio:"cambio", seguros:"re"};
const semAcento = s => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase();
const normTxt = s => semAcento(s).replace(/[^A-Z0-9]+/g, " ").trim();
const ocorre = (doc, termo) => { const t = normTxt(termo); return t ? (" " + doc + " ").split(" " + t + " ").length - 1 : 0; };
// Palavras que não identificam o fornecedor ("Porto Seguro" → PORTO, "Banco Inter" → INTER)
const SIM_GENERICAS = new Set(["BANCO", "SEGURO", "SEGUROS", "SEGURADORA", "SAUDE", "DE", "DA", "DO", "E", "CATEGORIA", "SELECT", "PF", "PME", "SA", "S", "A", "LTDA", "CAPITAL", "DENTAL", "ODONTO", "PREVIDENCIA", "VIDA", "CONSORCIO", "CAMBIO"]);
const chaveForn = n => normTxt(n).split(" ").filter(w => !SIM_GENERICAS.has(w)).join(" ") || normTxt(n);
const mesmoForn = (a, b) => { const x = chaveForn(a), y = chaveForn(b); return !!x && !!y && (x === y || x.split(" ")[0] === y.split(" ")[0]); };
const SIM_PALAVRAS = {
  consorcio: [["CONSORCIO", 3], ["CARTA DE CREDITO", 3], ["CONSORCIADO", 3], ["ASSEMBLEIA", 2], ["CONTEMPLACAO", 2], ["ADMINISTRADORA", 1], ["COTA", 1], ["GRUPO", 0.5]],
  vida: [["SEGURO DE VIDA", 4], ["VIDA INTEIRA", 3], ["CAPITAL SEGURADO", 2], ["MORTE", 1], ["INVALIDEZ", 1], ["DOENCAS GRAVES", 2], ["SEGURADO", 1], ["BENEFICIARIO", 0.5]],
  saude: [["PLANO DE SAUDE", 4], ["ASSISTENCIA MEDICA", 3], ["ODONTOLOGICO", 2], ["COPARTICIPACAO", 2], ["OPERADORA", 1], ["ANS", 1], ["MENSALIDADE", 1], ["TITULAR", 0.5]],
  previdencia: [["PREVIDENCIA", 4], ["PGBL", 4], ["VGBL", 4], ["CONTRIBUICAO", 1], ["PORTABILIDADE", 1], ["APORTE", 1]],
  credito: [["HOME EQUITY", 4], ["CREDITO COM GARANTIA", 4], ["FINANCIAMENTO", 3], ["ALIENACAO FIDUCIARIA", 3], ["VALOR FINANCIADO", 3], ["MUTUARIO", 2], ["AMORTIZACAO", 1], ["CET", 1]],
  cambio: [["CONTRATO DE CAMBIO", 4], ["CAMBIO", 4], ["MOEDA ESTRANGEIRA", 3], ["TAXA DE CAMBIO", 3], ["REMESSA", 2], ["USD", 1], ["DOLAR", 1], ["EUR", 1]],
  seguros: [["RESPONSABILIDADE CIVIL", 2], ["AUTOMOVEL", 2], ["VEICULO", 2], ["RESIDENCIAL", 2], ["EMPRESARIAL", 1], ["SINISTRO", 1], ["FRANQUIA", 1], ["PREMIO LIQUIDO", 1]],
  internacional: [["OFFSHORE", 3], ["INVESTIMENTO NO EXTERIOR", 3], ["INTERNATIONAL", 2]]
};
// Valor-base de cada produto: rótulo e onde procurar no documento
const SIM_BASE = {
  consorcio: {rot: "Valor da carta de crédito", ajuda: "O % de cada parcela incide sobre a carta.", chaves: ["CARTA DE CREDITO", "VALOR DO CREDITO", "VALOR DO BEM", "CREDITO CONTRATADO", "VALOR DA CARTA", "CREDITO"]},
  vida: {rot: "Prêmio mensal", rotAnual: "Prêmio anual", ajuda: "O % da regra incide sobre o prêmio pago.", chaves: ["PREMIO MENSAL", "PREMIO TOTAL", "VALOR DO PREMIO", "PREMIO LIQUIDO", "PREMIO ANUAL", "PREMIO", "VALOR DA PARCELA"]},
  saude: {rot: "Mensalidade", ajuda: "O % de cada parcela incide sobre a mensalidade (sem IOF).", chaves: ["MENSALIDADE", "VALOR MENSAL", "VALOR DA PARCELA", "VALOR TOTAL", "PRECO"]},
  previdencia: {rot: "Contribuição mensal", ajuda: "O % de cada parcela incide sobre a contribuição.", chaves: ["CONTRIBUICAO MENSAL", "CONTRIBUICAO", "APORTE", "VALOR"]},
  credito: {rot: "Valor financiado", ajuda: "O % da regra incide sobre o valor financiado ou da operação.", chaves: ["VALOR FINANCIADO", "VALOR DO FINANCIAMENTO", "VALOR DO CREDITO", "VALOR LIBERADO", "VALOR DA OPERACAO", "VALOR SOLICITADO"]},
  cambio: {rot: "Valor da operação em reais", ajuda: "Comissão = valor × spread × repasse do banco.", chaves: ["VALOR EM REAIS", "TOTAL EM REAIS", "CONTRAVALOR", "VALOR DA OPERACAO", "VALOR TOTAL"]},
  seguros: {rot: "Prêmio líquido", ajuda: "Comissão = (prêmio × % escolhido − tributação) × repasse da parceira.", chaves: ["PREMIO LIQUIDO", "PREMIO TOTAL", "PREMIO"]},
  internacional: {rot: "Faturamento recebido", ajuda: "Internacional não tem regra na tabela: informe o valor recebido.", chaves: []}
};
const fracPct = v => pctf(Math.round((v || 0) * 100000) / 1000);
// Texto da tabela (em caixa alta) em sentence case, mantendo siglas e códigos (PME, WL10, 1,2MM)
const SIM_SIGLAS = new Set(["PME", "PF", "PJ", "AP", "DG", "DIT", "DIH", "CS", "RE", "WL", "XP", "SJC", "ANS", "IOF", "MAG", "CNP", "AV", "PL", "PCHV", "RJ", "SP", "GNDI", "NDI", "CNU"]);
const titulo = s => { const t = String(s || "").toLowerCase().replace(/[\p{L}\d][\p{L}\d,.]*/gu, w => /\d/.test(w) || SIM_SIGLAS.has(w.toUpperCase()) ? w.toUpperCase() : w); return t.charAt(0).toUpperCase() + t.slice(1); };

function regrasDe(pid) { const aba = SIM_ABA[pid]; return aba && REGRAS ? regrasCat(aba) : []; }
function fornecedoresSim(pid) {
  const rs = regrasDe(pid);
  if (rs.length) return [...new Set(rs.map(r => r.fornecedor))].sort((a, b) => a.localeCompare(b, "pt-BR"));
  return fornecedoresDe(pid).map(f => f.nome);
}
function regraAtual() { const rs = regrasDe(SIM.produtoId).filter(r => r.fornecedor === SIM.fornecedor); return rs[SIM.regra] || rs[0] || null; }

/* leitura do documento */
let PDFJS = null;
const carregaPdfjs = () => PDFJS || (PDFJS = new Promise((ok, erro) => {
  const s = document.createElement("script"); s.src = "/static/comissoes/assets/vendor/pdfjs/pdf.min.js";
  s.onload = () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = "/static/comissoes/assets/vendor/pdfjs/pdf.worker.min.js"; ok(window.pdfjsLib); };
  s.onerror = () => { PDFJS = null; s.remove(); erro(new Error("Não deu para carregar o leitor de PDF. Tente de novo.")); };
  document.head.appendChild(s);
}));
async function textoDoPdf(file) {
  const lib = await carregaPdfjs();
  const pdf = await lib.getDocument({data: new Uint8Array(await file.arrayBuffer())}).promise;
  let t = "";
  for (let i = 1; i <= Math.min(pdf.numPages, 15); i++) {
    const c = await (await pdf.getPage(i)).getTextContent();
    t += c.items.map(it => it.str + (it.hasEOL ? "\n" : " ")).join("") + "\n";
  }
  return {texto: t, paginas: pdf.numPages};
}
const valorBR = s => +String(s).replace(/\./g, "").replace(",", ".");
function valorPerto(doc, chaves) {
  const t = semAcento(doc).replace(/[ \t]+/g, " ");
  for (const k of chaves) {
    let i = t.indexOf(k);
    while (i >= 0) {
      const m = t.slice(i + k.length, i + k.length + 140).match(/R\$\s*([\d]{1,3}(?:\.\d{3})*,\d{2})|([\d]{1,3}(?:\.\d{3})+,\d{2})/);
      if (m) { const v = valorBR(m[1] || m[2]); if (v > 0) return v; }
      i = t.indexOf(k, i + 1);
    }
  }
  return 0;
}
function clientePerto(doc) {
  const m = doc.match(/(?:nome do cliente|nome do segurado|segurado\(a\)|segurado|consorciado\(a\)|consorciado|proponente|titular|contratante|mutu[aá]rio|participante|cliente)\s*[:\-]\s*([A-Za-zÀ-ÿ'. ]{5,80})/i);
  if (!m) return "";
  return m[1].split(/\s{2,}|\b(?:CPF|CNPJ|RG|DATA|NASCIMENTO|ENDERE[CÇ]O|E-MAIL)\b/i)[0].trim();
}
function identifica(texto) {
  const doc = normTxt(texto);
  // fornecedor: nomes da tabela de repasse e do cadastro que aparecem no documento
  const candidatos = new Map();
  Object.keys(SIM_ABA).forEach(pid => regrasDe(pid).forEach(r => candidatos.set(r.fornecedor + "|" + pid, {nome: r.fornecedor, pid})));
  (DB.fornecedores || []).forEach(f => f.produtos.forEach(pid => candidatos.set(f.nome + "|" + pid, {nome: f.nome, pid})));
  const achados = [...candidatos.values()].map(c => { const k = chaveForn(c.nome); return {...c, n: k.length >= 3 ? ocorre(doc, k) : 0}; }).filter(c => c.n > 0);
  const pontos = {};
  Object.entries(SIM_PALAVRAS).forEach(([pid, ps]) => { pontos[pid] = ps.reduce((s, [k, w]) => s + Math.min(ocorre(doc, k), 5) * w, 0); });
  achados.forEach(c => { pontos[c.pid] = (pontos[c.pid] || 0) + Math.min(c.n, 3) * 2; });
  const prod = Object.entries(pontos).filter(([pid]) => prodById(pid)).sort((a, b) => b[1] - a[1])[0];
  const produtoId = prod && prod[1] >= 3 ? prod[0] : "";
  const combina = c => Math.max(0, ...regrasDe(produtoId).filter(r => mesmoForn(r.fornecedor, c.nome)).map(r => normTxt(r.produto).split(" ").filter(w => w.length > 3 && !SIM_GENERICAS.has(w)).reduce((a, w) => a + (ocorre(doc, w) ? 1 : 0), 0)));
  const fs = achados.filter(c => c.pid === produtoId).map(c => ({...c, nota: Math.min(c.n, 3) * 2 + combina(c)})).sort((a, b) => b.nota - a.nota);
  const fornecedor = fs[0] ? (fornecedoresSim(produtoId).find(n => mesmoForn(n, fs[0].nome)) || fs[0].nome) : "";
  return {produtoId, fornecedor, base: produtoId ? valorPerto(texto, SIM_BASE[produtoId]?.chaves || []) : 0, cliente: clientePerto(texto), doc};
}
// Regra mais provável do fornecedor: palavras do nome da regra que aparecem no documento (e faixa de valor no crédito)
function melhorRegra(doc) {
  const rs = regrasDe(SIM.produtoId).filter(r => r.fornecedor === SIM.fornecedor);
  if (!rs.length || !doc) return 0;
  const nota = r => {
    let s = normTxt(r.produto).split(" ").filter(w => w.length > 3 && !SIM_GENERICAS.has(w)).reduce((a, w) => a + (ocorre(doc, w) ? 1 : 0), 0);
    if (SIM.produtoId === "credito" && SIM.base) s += (r.min == null || SIM.base >= r.min) && (r.max == null || SIM.base <= r.max) ? 3 : -3;
    if (/CAMPANHA/.test(r.produto) && !ocorre(doc, "CAMPANHA")) s -= 1;
    return s;
  };
  let mi = 0; rs.forEach((r, i) => { if (nota(r) > nota(rs[mi])) mi = i; });
  return mi;
}
async function simLer(arquivo) {
  SIM.arquivo = arquivo; SIM.leitura = {status: "lendo"}; simDesenha();
  const f = arquivo.file;
  if (!/pdf$/i.test(f.type) && !/\.pdf$/i.test(f.name)) { SIM.leitura = {status: "imagem"}; return simDesenha(); }
  try {
    const {texto, paginas} = await textoDoPdf(f);
    if (normTxt(texto).length < 40) { SIM.leitura = {status: "sem-texto", paginas}; return simDesenha(); }
    const id = identifica(texto);
    SIM.doc = id.doc;
    if (id.produtoId) { SIM.produtoId = id.produtoId; SIM.fornecedor = id.fornecedor; }
    if (id.base) SIM.base = id.base;
    if (id.cliente) SIM.cliente = id.cliente;
    SIM.regra = melhorRegra(SIM.doc);
    SIM.leitura = {status: "ok", paginas, achou: {produto: !!id.produtoId, fornecedor: !!id.fornecedor, base: !!id.base, cliente: !!id.cliente}};
  } catch (e) { SIM.leitura = {status: "erro", msg: e.message}; }
  simDesenha();
}

/* cálculo */
// Uma linha por parcela: % da regra sobre a base = faturamento bruto. Vitalício: projeção enquanto a apólice segue ativa.
function simular() {
  const pid = SIM.produtoId, r = regraAtual(), b = SIM.base || 0, ini = SIM.inicio, L = [];
  const add = (i, pct, bruto, rot, tipo = "fechamento", mes = addM(ini, i)) => { if (bruto > 0) L.push({mes, pct, bruto: r2(bruto), rot, tipo}); };
  let aviso = "";
  if (!pid || !b) return {L, aviso};
  if (pid === "internacional" || (!r && pid !== "internacional")) {
    if (pid !== "internacional") aviso = "Sem regra na tabela para este fornecedor: o valor informado entra como faturamento bruto de uma parcela.";
    add(0, null, b, "Faturamento recebido");
  } else if (r.manual) {
    aviso = "Esta regra não tem percentuais na tabela" + (r.texto ? ` ("${r.texto}")` : "") + ": o valor informado entra como faturamento bruto de uma parcela.";
    add(0, null, b, "Valor informado");
  } else if (pid === "consorcio" || pid === "saude" || pid === "previdencia") {
    r.parcelas.forEach((p, i) => add(i, p, b * p, `${i + 1}ª parcela`));
    if (r.vitalicio > 0) for (let i = 0; i < SIM.vitMeses; i++) add(r.parcelas.length + i, r.vitalicio, b * r.vitalicio, "Vitalício", "vitalicio");
  } else if (pid === "vida") {
    const pctAno = y => y === 1 ? null : y <= 10 ? r.anos[y - 2] : y <= 20 ? r.anos[9] : r.anos[10];
    if (SIM.anual) {
      add(0, r.mes1, b * r.mes1, "1º ano");
      for (let y = 2; y <= 1 + Math.floor(SIM.vitMeses / 12); y++) add(12 * (y - 1), pctAno(y), b * (pctAno(y) || 0), `${y}º ano`, "vitalicio");
    } else {
      for (let i = 0; i < 12; i++) { const p = i === 0 ? r.mes1 : i === 1 ? r.mes2 : r.demais; add(i, p, b * p, `${i + 1}ª parcela`); }
      for (let i = 0; i < SIM.vitMeses; i++) { const y = 2 + Math.floor(i / 12), p = pctAno(y) || 0; add(12 + i, p, b * p, `${y}º ano`, "vitalicio"); }
    }
  } else if (pid === "credito") {
    add(0, r.pct, b * r.pct, "Parcela única");
    if (r.pctTexto) aviso = `Na tabela: "${r.pctTexto}". Usei ${fracPct(r.pct)}; ajuste se a operação tiver outro percentual.`;
  } else if (pid === "cambio") {
    const p = SIM.spread * r.repasse; add(0, p, b * p, "Parcela única");
  } else if (pid === "seguros") {
    const com = b * SIM.comRe, total = (com - com * r.tributacao) * r.repasse, n = Math.max(1, SIM.parcRe);
    for (let i = 0; i < n; i++) add(i, null, total / n, n > 1 ? `${i + 1}ª parcela` : "Pagamento único");
  }
  return {L, aviso};
}
function valoresLinha(l) {
  const imp = prodById(SIM.produtoId)?.imposto ?? 21, f = franqById(SIM.franquiaId);
  const liq = r2(l.bruto * (1 - imp / 100)), d = divide(liq, f ? f.comissao : 65, f ? masterPctDe(DB, f.id) : 0);
  return {...l, imp: r2(l.bruto - liq), liq, rep: d.rep, roy: d.roy};
}

/* tela */
function simNovo() { SIM = {arquivo: null, leitura: null, doc: "", franquiaId: "", cliente: "", produtoId: "", fornecedor: "", regra: 0, base: 0, data: HOJE, inicio: addM(MES_ATUAL, 1), vitMeses: 12, anual: false, spread: 0.013, comRe: 0.1, parcRe: 1}; }
async function telaSimulador() {
  if (!SIM) simNovo();
  if (!REGRAS) {
    shell("simulador", `<div class="page-head"><div><div class="overline">Comissões</div><h1>Simulador</h1></div></div><div class="card"><div class="empty">Carregando as regras de comissão…</div></div>`);
    try { REGRAS = await api("GET", "/regras-comissao"); } catch (e) { $(".card .empty").textContent = e.message; return; }
  }
  shell("simulador", `
    <div class="page-head"><div><div class="overline">Comissões</div><h1>Simulador</h1><p class="muted">Envie o documento da apólice ou da negociação. O sistema identifica o produto e o fornecedor, busca a regra de comissão e propõe as parcelas da venda.</p></div>
      <button class="btn btn-ghost" onclick="simNovo();telaSimulador()">${icon("refresh-cw")}Nova simulação</button></div>
    <div class="sim-grid">
      <div class="sim-col">
        <div class="card"><div class="card-head"><div><div class="overline sim-passo">Passo 1</div><h2>Documento da negociação</h2><div class="muted" style="font-size:13px">Apólice, proposta ou contrato em PDF. Ele também vai como anexo da venda.</div></div></div>
          <label class="drop" id="sim-drop" for="sim-ap"></label><input id="sim-ap" type="file" accept=".pdf,image/*" hidden>
          <div id="sim-leitura"></div></div>
        <div class="card"><div class="card-head"><div><div class="overline sim-passo">Passo 2</div><h2>Dados da simulação</h2><div class="muted" style="font-size:13px">Confira o que foi lido e ajuste o que precisar.</div></div></div>
          <form id="sim-form" novalidate onsubmit="return false"></form></div>
      </div>
      <div class="sim-col"><div class="card sim-res"><div class="card-head"><div><div class="overline sim-passo">Passo 3</div><h2>Proposta de comissão</h2></div></div><div id="sim-res"></div></div></div>
    </div>`);
  dropArquivo($("#sim-drop"), $("#sim-ap"), () => SIM.arquivo, a => { simLer(a); });
  simLigaForm();
  simDesenha();
}
function simDesenha() {
  if (!$("#sim-form")) return;
  const L = SIM.leitura, ok = (b, txt) => `<span class="sim-chip ${b ? "ok" : "falta"}">${icon(b ? "check" : "info")}${txt}</span>`;
  $("#sim-leitura").innerHTML = !L ? "" : L.status === "lendo" ? `<div class="sim-lido">${icon("scan-text")}Lendo o documento…</div>`
    : L.status === "ok" ? `<div class="sim-lido"><b>${icon("scan-text")}Lido: ${L.paginas} página${L.paginas > 1 ? "s" : ""}</b><div class="sim-chips">${ok(L.achou.produto, L.achou.produto ? "Produto: " + esc(prodById(SIM.produtoId)?.nome || "") : "Produto não identificado")}${ok(L.achou.fornecedor, L.achou.fornecedor ? "Fornecedor: " + esc(SIM.fornecedor) : "Fornecedor não identificado")}${ok(L.achou.base, L.achou.base ? "Valor: " + brl(SIM.base) : "Valor não encontrado")}${ok(L.achou.cliente, L.achou.cliente ? "Cliente: " + esc(SIM.cliente) : "Cliente não encontrado")}</div></div>`
    : `<div class="sim-lido falta">${icon("info")}${L.status === "imagem" ? "Imagem não tem leitura automática. Preencha os dados abaixo; a imagem vai como anexo da venda." : L.status === "sem-texto" ? "Este PDF não tem texto (parece digitalizado). Preencha os dados abaixo; o arquivo vai como anexo da venda." : esc(L.msg || "Não deu para ler o documento.")}</div>`;
  const pid = SIM.produtoId, forns = fornecedoresSim(pid), rs = regrasDe(pid).filter(r => r.fornecedor === SIM.fornecedor), r = regraAtual(), B = SIM_BASE[pid] || {rot: "Valor-base", ajuda: ""};
  if (pid === "vida" && r) SIM.anual = !!r.anual;
  const est = r && (REGRAS.estornos || []).find(e => mesmoForn(e.fornecedor, r.fornecedor) && (!e.produto || semAcento(r.produto).startsWith(semAcento(e.produto).slice(0, 18))));
  const opcUni = DB.franquias.filter(f => f.ativa || f.id === SIM.franquiaId).map(f => ({valor: f.id, rotulo: f.codigo + " · " + nomeUni(f), codigo: f.codigo}));
  $("#sim-form").innerHTML = `
    <div class="grid2">${busca("sim-f", "Unidade franqueada", opcUni, SIM.franquiaId, "Digite o número ou o nome")}
      <div class="field"><label for="sim-cli">Cliente</label><input class="input" id="sim-cli" value="${esc(SIM.cliente)}" placeholder="Nome do cliente"></div></div>
    <div class="grid2"><div class="field"><label for="sim-p">Produto</label><select class="select" id="sim-p"><option value="">Selecione o produto</option>${DB.produtos.map(p => `<option value="${p.id}" ${pid === p.id ? "selected" : ""}>${esc(p.nome)}</option>`).join("")}</select></div>
      <div class="field"><label for="sim-fo">Fornecedor</label><select class="select" id="sim-fo" ${pid ? "" : "disabled"}><option value="">${pid ? (forns.length ? "Selecione o fornecedor" : "Nenhum fornecedor na tabela") : "Escolha o produto primeiro"}</option>${forns.map(n => `<option ${n === SIM.fornecedor ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></div></div>
    ${rs.length ? `<div class="field"><label for="sim-r">Regra de comissão</label><select class="select" id="sim-r">${rs.map((x, i) => `<option value="${i}" ${i === SIM.regra ? "selected" : ""}>${esc(titulo(x.produto))}</option>`).join("")}</select>
      <span class="help">${esc(simDescreve(r))}${r && r.obs ? " · " + esc(titulo(r.obs)) : ""}</span>${est ? `<span class="sim-est">${icon("info")}Estorno: ${esc(titulo(est.texto))}</span>` : ""}</div>` : ""}
    <div class="grid2"><div class="field"><label for="sim-b">${pid === "vida" && SIM.anual ? B.rotAnual : B.rot}</label><div class="input-affix"><span class="pre">R$</span><input class="input num" id="sim-b" inputmode="decimal" data-mask="dinheiro" value="${SIM.base ? fmtIn(SIM.base) : ""}" placeholder="0,00"></div><span class="help">${esc(B.ajuda)}</span></div>
      ${pid === "cambio" && r ? `<div class="field"><label for="sim-sp">Spread total da operação</label><div class="input-affix"><input class="input num" id="sim-sp" inputmode="decimal" data-mask="pct" value="${String(Math.round(SIM.spread * 100000) / 1000).replace(".", ",")}"><span class="suf">%</span></div><span class="help">Repasse do banco: ${fracPct(r.repasse)} do spread.</span></div>`
      : pid === "seguros" && r ? `<div class="field"><label for="sim-cr">Comissão escolhida na cotação</label><div class="input-affix"><input class="input num" id="sim-cr" inputmode="decimal" data-mask="pct" value="${String(Math.round(SIM.comRe * 1000) / 10).replace(".", ",")}"><span class="suf">%</span></div><span class="help">Entre ${fracPct(r.comissaoMin)} e ${fracPct(r.comissaoMax)}. Tributação ${fracPct(r.tributacao)} · repasse ${fracPct(r.repasse)}.</span></div>`
      : `<div class="field"><label for="sim-d">Data da venda</label><input class="input" id="sim-d" type="date" value="${SIM.data}"></div>`}</div>
    <div class="grid2">${pid === "cambio" || pid === "seguros" ? `<div class="field"><label for="sim-d">Data da venda</label><input class="input" id="sim-d" type="date" value="${SIM.data}"></div>` : ""}
      <div class="field"><label for="sim-i">1º recebimento</label><select class="select" id="sim-i">${OPC_MESES.map(m => `<option value="${m}" ${SIM.inicio === m ? "selected" : ""}>${mesMedio(m)}</option>`).join("")}</select><span class="help">Mês em que a primeira comissão deve cair.</span></div>
      ${pid === "seguros" && r ? `<div class="field"><label for="sim-pr">Pagamento da comissão</label><select class="select" id="sim-pr">${[1, 2, 3, 4, 5, 6, 10, 12].map(n => `<option value="${n}" ${SIM.parcRe === n ? "selected" : ""}>${n === 1 ? "Único" : n + " parcelas iguais"}</option>`).join("")}</select></div>` : ""}
      ${simTemVitalicio(r) ? `<div class="field"><label for="sim-v">Projetar o vitalício por</label><select class="select" id="sim-v">${[0, 12, 24, 36, 60].map(n => `<option value="${n}" ${SIM.vitMeses === n ? "selected" : ""}>${n ? n + " meses" : "Não projetar"}</option>`).join("")}</select><span class="help">Recorrência que segue enquanto o cliente pagar.</span></div>` : ""}</div>`;
  ligaBusca("sim-f");
  $("#sim-f").addEventListener("change", simLerCampos);
  simResultado();
}
function simLerCampos() {
  SIM.franquiaId = $("#sim-f").value; SIM.cliente = $("#sim-cli").value.trim(); SIM.base = parseBR($("#sim-b").value) || 0;
  SIM.data = $("#sim-d").value || HOJE; SIM.inicio = $("#sim-i").value;
  if ($("#sim-sp")) SIM.spread = (parseBR($("#sim-sp").value) || 0) / 100;
  if ($("#sim-cr")) SIM.comRe = (parseBR($("#sim-cr").value) || 0) / 100;
  if ($("#sim-pr")) SIM.parcRe = +$("#sim-pr").value;
  if ($("#sim-v")) SIM.vitMeses = +$("#sim-v").value;
  simResultado();
}
// Eventos do formulário: registrados uma vez por tela (o conteúdo do form é redesenhado, o form não)
function simLigaForm() {
  const fm = $("#sim-form");
  fm.addEventListener("input", simLerCampos);
  fm.addEventListener("change", e => {
    if (e.target.id === "sim-p") { simLerCampos(); SIM.produtoId = e.target.value; SIM.fornecedor = ""; SIM.regra = 0; return simDesenha(); }
    if (e.target.id === "sim-fo") { simLerCampos(); SIM.fornecedor = e.target.value; SIM.regra = melhorRegra(SIM.doc); return simDesenha(); }
    if (e.target.id === "sim-r") { simLerCampos(); SIM.regra = +e.target.value; return simDesenha(); }
    if (e.target.id === "sim-d") $("#sim-i").value = addM(ymOf(e.target.value || HOJE), 1);
    simLerCampos();
  });
}
function simTemVitalicio(r) { return !!r && !r.manual && ((SIM.produtoId === "vida" && r.anos.some(a => a > 0)) || ((SIM.produtoId === "saude") && r.vitalicio > 0)); }
function simDescreve(r) {
  if (!r) return "";
  if (r.manual) return r.texto ? `Regra em texto: ${titulo(r.texto)}.` : "Regra sem percentuais na tabela.";
  const pid = SIM.produtoId;
  if (pid === "consorcio" || pid === "saude" || pid === "previdencia") { const ps = r.parcelas.filter(p => p > 0); return `${r.parcelas.length} parcela${r.parcelas.length > 1 ? "s" : ""}, total de ${fracPct(r.parcelas.reduce((a, b) => a + b, 0))}${pid === "consorcio" ? " da carta" : ""}${r.vitalicio ? ` · vitalício de ${fracPct(r.vitalicio)}` : ""}${ps.length && new Set(ps).size === 1 ? ` (${fracPct(ps[0])} em cada)` : ""}.`; }
  if (pid === "vida") return r.anual ? `Pagamento anual: ${fracPct(r.mes1)} no 1º ano${r.anos[0] ? `, ${fracPct(r.anos[0])} no 2º` : ""}.` : `${fracPct(r.mes1)} na 1ª parcela, ${fracPct(r.mes2)} na 2ª e ${fracPct(r.demais)} nas demais do 1º ano${r.anos[0] ? `; ${fracPct(r.anos[0])} no 2º ano` : ""}.`;
  if (pid === "credito") return `${r.pctTexto || fracPct(r.pct)} do valor${r.intermediario ? " · " + titulo(r.intermediario) : ""}.`;
  if (pid === "cambio") return `Repasse de ${fracPct(r.repasse)} do spread (exemplo da tabela: spread de ${fracPct(r.spread)}).`;
  return "";
}
function simResultado() {
  const box = $("#sim-res"); if (!box) return;
  const pid = SIM.produtoId, p = prodById(pid), f = franqById(SIM.franquiaId);
  if (!pid || !(SIM.base > 0)) { box.innerHTML = `<div class="sim-vazio">${icon("calculator")}<b>A proposta aparece aqui</b><span>Envie o documento ou escolha o produto e informe o ${(SIM_BASE[pid] || {rot: "valor-base"}).rot.toLowerCase()}.</span></div>`; return; }
  const {L, aviso} = simular(), V = L.map(valoresLinha), fe = V.filter(l => l.tipo === "fechamento"), vi = V.filter(l => l.tipo === "vitalicio");
  const tot = ls => ({bruto: sum(ls, l => l.bruto), imp: sum(ls, l => l.imp), liq: sum(ls, l => l.liq), rep: sum(ls, l => l.rep), roy: sum(ls, l => l.roy)});
  const T = tot(fe), TV = tot(vi), pctU = f ? f.comissao : 65, imp = p?.imposto ?? 21;
  // Meses seguidos com o mesmo rótulo e valor (ex.: vitalício do 2º ano) viram uma linha só: "12× R$ 81,00"
  const grupos = []; V.forEach(l => { const g = grupos[grupos.length - 1]; if (g && g.tipo === l.tipo && g.rot === l.rot && g.bruto === l.bruto) g.ate = l.mes, g.n++; else grupos.push({...l, ate: l.mes, n: 1}); });
  const linha = l => `<tr class="${l.tipo === "vitalicio" ? "vit" : ""}"><td><b>${esc(l.rot)}</b><div class="muted">${l.n > 1 ? `${mesCurto(l.mes)} a ${mesCurto(l.ate)}` : mesMedio(l.mes)}</div></td><td class="r num">${l.pct == null ? "—" : fracPct(l.pct)}</td><td class="r num">${l.n > 1 ? `<span class="sim-x">${l.n}×</span>` : ""}${brl(l.bruto)}</td><td class="r num">${brl(l.liq)}</td><td class="r num">${brl(l.roy)}</td><td class="r num"><b>${brl(l.rep)}</b></td></tr>`;
  const rodape = (rot, t) => `<tr><td colspan="2">${rot}</td><td class="r num">${brl(t.bruto)}</td><td class="r num">${brl(t.liq)}</td><td class="r num">${brl(t.roy)}</td><td class="r num">${brl(t.rep)}</td></tr>`;
  box.innerHTML = `
    ${aviso ? `<div class="sim-aviso">${icon("info")}${esc(aviso)}</div>` : ""}
    ${pid === "internacional" && imp ? `<div class="sim-aviso">${icon("info")}O internacional não tem o desconto de 21%. Hoje o imposto do produto está em ${pctf(imp)}: ajuste em Configurações → Produtos.</div>` : ""}
    <div class="sim-kpis">
      <div><span>Faturamento bruto</span><b class="num">${brl(T.bruto)}</b><small>${fe.length} parcela${fe.length === 1 ? "" : "s"}</small></div>
      <div><span>Líquido (−${pctf(imp)})</span><b class="num">${brl(T.liq)}</b><small>Imposto ${brl(T.imp)}</small></div>
      <div class="hl"><span>Comissão da unidade</span><b class="num">${brl(T.rep)}</b><small>${pctf(pctU)} do líquido${f ? "" : " (padrão)"}</small></div>
      <div><span>Royalties</span><b class="num">${brl(T.roy)}</b><small>${pctf(100 - pctU)} do líquido</small></div>
    </div>
    ${vi.length ? `<div class="sim-vit">${icon("refresh-cw")}<div><b>Vitalício projetado: ${brl(TV.rep)} de comissão em ${vi.length} ${SIM.anual ? (vi.length === 1 ? "ano" : "anos") : (vi.length === 1 ? "mês" : "meses")}</b><span>Faturamento bruto ${brl(TV.bruto)} · royalties ${brl(TV.roy)}. Segue enquanto o cliente estiver ativo.</span></div></div>` : ""}
    <div class="tbl-wrap" style="margin:0;padding:0"><table class="compact sim-tbl"><thead><tr><th>Parcela</th><th class="r">%</th><th class="r">Fat. bruto</th><th class="r">Líquido</th><th class="r">Royalties</th><th class="r">Comissão</th></tr></thead><tbody>
      ${grupos.map(linha).join("") || `<tr><td colspan="6" class="empty">A regra não gera comissão para este valor.</td></tr>`}
    </tbody><tfoot>${rodape("Fechamento", T)}${vi.length ? rodape("Vitalício projetado", TV) : ""}</tfoot></table></div>
    <div class="sim-fluxo">Como chega à comissão: % da regra sobre o valor = <b>faturamento bruto</b> → menos ${pctf(imp)} de imposto = <b>líquido</b> → ${pctf(pctU)} para a unidade (<b>comissão</b>) e o restante em <b>royalties</b>.</div>
    <div class="dialog-foot" style="margin-top:16px"><button class="btn btn-primary" onclick="simCriarVenda()" ${V.length ? "" : "disabled"}>${icon("plus")}Criar venda com esta proposta</button></div>`;
}
function simCriarVenda() {
  const {L} = simular(), r = regraAtual();
  const fe = L.filter(l => l.tipo === "fechamento").map(l => ({mes: l.mes, bruto: l.bruto})), vi = L.filter(l => l.tipo === "vitalicio");
  // vitalício com o mesmo valor todo mês vira a recorrência da venda; se variar (ou for anual), entra mês a mês
  let rec = null;
  if (vi.length && !SIM.anual && vi.every(l => l.bruto === vi[0].bruto)) rec = {bruto: vi[0].bruto, inicio: vi[0].mes, meses: vi.length};
  else vi.forEach(l => fe.push({mes: l.mes, bruto: l.bruto}));
  const doSistema = fornecedoresDe(SIM.produtoId).find(f => mesmoForn(f.nome, SIM.fornecedor));
  dlgVenda(null, null, {franquiaId: SIM.franquiaId, produtoId: SIM.produtoId, fornecedor: doSistema ? doSistema.nome : SIM.fornecedor, cliente: SIM.cliente, data: SIM.data,
    arquivo: SIM.arquivo, parcelas: fe, rec, obs: r ? `Simulação: ${titulo(r.fornecedor)} · ${titulo(r.produto)}.` : ""});
}

/* ---- Configurações ---- */
let CTAB = "produtos", FFP = "", FBUSCA = "";
// Configurações → Fornecedores: quadro "Total de fornecedores" (uma linha por categoria, com a quantidade e o botão que
// abre o modal com o logo e o nome de cada um)
const fornsDaCategoria = pid => (DB.fornecedores || []).filter(f => (f.produtos || []).includes(pid)).sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
function totalFornecedores() {
  const linhas = DB.produtos.map(p => { const fs = fornsDaCategoria(p.id); return {p, n: fs.length, h: fs.filter(f => fornHabilitado(f, p.id)).length}; });
  const total = (DB.fornecedores || []).length;
  return `<p class="tf-resumo">A Best conta com um total de <b>${total} fornecedor${total === 1 ? "" : "es"}</b></p>
    <div class="tf-box"><h3 class="tf-t">Total de fornecedores por categoria</h3>
    <table class="compact tf-tbl"><thead><tr><th>Categoria</th><th class="r">Fornecedores</th><th class="r">Habilitados</th><th></th></tr></thead><tbody>
    ${linhas.map(({p, n, h}) => `<tr><td>${esc(p.nome)}</td><td class="r num"><b>${n}</b></td><td class="r num"><span class="${h < n ? "tf-hab-menos" : ""}">${h}</span></td><td class="r">${n ? `<button type="button" class="btn btn-ghost btn-s" onclick="dlgFornsCategoria('${p.id}')">${icon("eye")}Ver fornecedores</button>` : '<span class="muted">Nenhum</span>'}</td></tr>`).join("")}
    </tbody></table></div>`;
}
// Modal da categoria: cada fornecedor com a chave "Habilitado" (pode ser vendido pela unidade franqueada). Desabilitado
// sai da Regra de comissões e do Simulador; a venda não muda.
const tfSub = (fs, pid) => { const h = fs.filter(f => fornHabilitado(f, pid)).length; return `${fs.length} fornecedor${fs.length === 1 ? "" : "es"} · ${h} habilitado${h === 1 ? "" : "s"} para a unidade franqueada`; };
function dlgFornsCategoria(pid) {
  const p = prodById(pid), fs = fornsDaCategoria(pid);
  openDialog(`${dlgHead(`Fornecedores de ${esc((p?.nome || "").toLowerCase())}`, `<span id="tf-sub">${tfSub(fs, pid)}</span>`)}
    <p class="muted" style="font-size:13px;margin:0 0 12px">Desligue o fornecedor que a unidade franqueada não pode vender nesta categoria. Ele deixa de aparecer na Regra de comissões e no Simulador.</p>
    <div class="tf-lista">${fs.map(f => { const on = fornHabilitado(f, pid);
      return `<div class="tf-item${on ? "" : " off"}">${logoForn(f)}<span class="tf-nome">${esc(f.nome)}${f.ativo ? "" : ' <span class="badge b-off">Inativo</span>'}</span>
        <button type="button" class="switch ${on ? "on" : ""}" role="switch" aria-checked="${on}" aria-label="${esc(f.nome)} habilitado para a unidade franqueada" title="${on ? "Habilitado" : "Não habilitado"} para a unidade franqueada" onclick="tfHabilita('${f.id}', '${pid}', this)"></button></div>`; }).join("")}</div>
    <div class="dialog-foot" style="margin-top:18px"><button type="button" class="btn btn-primary" onclick="closeDialog()">Fechar</button></div>`, "wide");
}
async function tfHabilita(fid, pid, btn) {
  const f = DB.fornecedores.find(x => x.id === fid); if (!f) return;
  const on = !btn.classList.contains("on");
  btn.disabled = true;
  try { await api("PATCH", `/fornecedores/${encodeURIComponent(fid)}/habilitado`, {produtoId: pid, habilitado: on}); }
  catch (e) { btn.disabled = false; return toast(e.message, true); }
  btn.disabled = false;
  f.desabilitado = on ? (f.desabilitado || []).filter(x => x !== pid) : [...new Set([...(f.desabilitado || []), pid])];
  btn.classList.toggle("on", on); btn.setAttribute("aria-checked", on); btn.title = `${on ? "Habilitado" : "Não habilitado"} para a unidade franqueada`;
  btn.closest(".tf-item").classList.toggle("off", !on);
  const sub = $("#tf-sub"); if (sub) sub.textContent = tfSub(fornsDaCategoria(pid), pid);
  const box = $(".tf-box"); if (box) box.outerHTML = totalFornecedores().replace(/^[\s\S]*?(<div class="tf-box">)/, "$1");
  toast(`${f.nome} ${on ? "habilitado" : "desabilitado"} em ${prodById(pid)?.nome || "categoria"}`);
}
// Configurações → Fornecedores: busca pelo nome, sem redesenhar a tela (o campo não perde o foco)
function filtrarFornecedores() {
  const q = normal(FBUSCA.trim()); let n = 0;
  document.querySelectorAll("tr[data-busca]").forEach(tr => { const v = !q || tr.dataset.busca.includes(q); tr.hidden = !v; if (v) n++; });
  const nada = $("#forn-nada"); if (nada) nada.hidden = n > 0;
}
const PERFIS = {admin:"Administrador", operador:"Operador", franqueado:"Franqueado"};
function telaConfig() {
  let corpo = "";
  if (CTAB === "produtos") {
    corpo = `<div class="card"><form onsubmit="salvarImpostos(event)">
      <div class="card-head"><div><h2>Categorias</h2><div class="muted" style="font-size:13px">As categorias de venda (consórcio, crédito, seguros…). O imposto preenche o líquido na venda: líquido = bruto − imposto. A comissão e os royalties ficam no cadastro de cada unidade.</div></div><button type="button" class="btn btn-primary btn-s" onclick="dlgProduto()">${icon("plus")}Nova categoria</button></div>
      <div class="tbl-wrap"><table class="tbl-cards" style="min-width:720px"><thead><tr><th>Categoria</th><th>Imposto</th><th class="r">Fornecedores</th><th>CNPJ padrão da nota</th><th></th></tr></thead><tbody>
      ${DB.produtos.map(p => { const n = fornecedoresDe(p.id).length; return `<tr><td>${prodTag(p.id)}</td><td><div class="input-affix" style="width:120px"><input class="input ov-input num" data-imp="${p.id}" inputmode="decimal" data-mask="pct" value="${String(p.imposto).replace(".",",")}" aria-label="Imposto de ${esc(p.nome)}"><span class="suf">%</span></div></td>
        <td class="r">${n ? `<button type="button" class="btn btn-ghost btn-s cat-forn" onclick="FFP='${p.id}';CTAB='fornecedores';telaConfig()">${n} ${n > 1 ? "fornecedores" : "fornecedor"}</button>` : '<span class="muted cat-forn">Nenhum</span>'}</td>
        <td>${celCnpjCat(p)}</td>
        <td class="r"><button type="button" class="btn btn-ghost btn-s" onclick="dlgProduto('${p.id}')">${icon("pencil")}Editar</button></td></tr>`; }).join("")}
      </tbody></table></div>
      <div class="dialog-foot" style="margin-top:16px"><button class="btn btn-primary" type="submit">Salvar impostos</button></div>
    </form></div>`;
  } else if (CTAB === "fornecedores") {
    const fs = (DB.fornecedores || []).filter(f => !FFP || f.produtos.includes(FFP));
    corpo = `<div class="card"><div class="card-head"><div><h2>Fornecedores</h2><div class="muted" style="font-size:13px">Bancos, seguradoras e parceiros. Na venda, o fornecedor é escolhido entre os ligados à categoria da venda.</div></div><button class="btn btn-primary btn-s" onclick="dlgFornecedor()">${icon("plus")}Novo fornecedor</button></div>
      ${totalFornecedores()}
      <div class="filters" style="margin-bottom:12px"><select class="select" aria-label="Categoria" onchange="FFP=this.value;telaConfig()"><option value="">Todas as categorias</option>${DB.produtos.map(p => `<option value="${p.id}" ${FFP===p.id?"selected":""}>${esc(p.nome)}</option>`).join("")}</select><input class="input" type="search" placeholder="Buscar fornecedor pelo nome" aria-label="Buscar fornecedor pelo nome" value="${esc(FBUSCA)}" oninput="FBUSCA=this.value;filtrarFornecedores()"></div>
      ${fs.length ? `<div class="tbl-wrap"><table class="tbl-cards" style="min-width:560px"><thead><tr><th>Fornecedor</th><th>Categorias</th><th>Ativo</th><th></th></tr></thead><tbody>
      ${fs.map(f => `<tr data-busca="${esc(normal(f.nome))}" ${FBUSCA && !normal(f.nome).includes(normal(FBUSCA.trim())) ? "hidden" : ""}><td><span class="pessoa">${logoForn(f)}<b style="color:var(--text-strong)">${esc(f.nome)}</b></span></td><td>${f.produtos.map(pid => prodById(pid)).filter(Boolean).map(p => esc(p.nome)).join(", ") || '<span class="muted">Nenhum</span>'}</td>
        <td><span class="badge ${f.ativo ? "b-ok" : "b-off"}">${f.ativo ? "Ativo" : "Inativo"}</span></td>
        <td class="r"><button class="btn btn-ghost btn-s" onclick="dlgFornecedor('${f.id}')">${icon("pencil")}Editar</button></td></tr>`).join("")}
      </tbody></table></div><div class="empty" id="forn-nada" ${fs.some(f => !FBUSCA || normal(f.nome).includes(normal(FBUSCA.trim()))) ? "hidden" : ""}>Nenhum fornecedor com esse nome.</div>` : `<div class="empty">${FFP ? "Nenhum fornecedor ligado a esta categoria ainda." : "Nenhum fornecedor cadastrado ainda."}</div>`}</div>`;
  } else if (CTAB === "cnpjs") {
    corpo = `<div class="card"><form onsubmit="salvarFranqueadora(event)"><div class="card-head"><div><h2>Franqueadora</h2><div class="muted" style="font-size:13px">Emite a nota de royalties para o CNPJ de cada franqueado.</div></div></div>
      <div class="grid2" style="max-width:640px"><div class="field"><label for="fq-n">Nome</label><input class="input" id="fq-n" value="${esc(DB.config.franqueadora.nome)}"></div><div class="field"><label for="fq-c">CNPJ</label><input class="input num" id="fq-c" value="${esc(MASCARAS.cnpj(DB.config.franqueadora.cnpj))}" data-mask="cnpj" inputmode="numeric" maxlength="18"></div></div>
      <button class="btn btn-ghost btn-s" type="submit">Salvar</button></form></div>
      <div class="card"><div class="card-head"><div><h2>CNPJs da Be.Smart</h2><div class="muted" style="font-size:13px">O franqueado emite a nota de faturamento para um destes CNPJs. Eles aparecem no relatório mensal e na hora de registrar a nota.</div></div><button class="btn btn-primary btn-s" onclick="dlgCnpj()">${icon("plus")}Adicionar CNPJ</button></div>
      ${DB.config.cnpjs.length ? `<div class="tbl-wrap"><table class="tbl-cards" style="min-width:560px"><thead><tr><th>Empresa</th><th>Razão social</th><th>Nome fantasia</th><th>CNPJ</th><th></th></tr></thead><tbody>
      ${DB.config.cnpjs.map(c => `<tr><td><b style="color:var(--text-strong)">${esc(c.empresa || "—")}</b></td><td>${esc(c.nome)}</td><td>${esc(c.fantasia || "—")}</td><td class="num">${esc(c.cnpj)}</td><td class="r" style="white-space:nowrap"><button class="btn btn-ghost btn-s" onclick="dlgCnpj('${c.id}')">${icon("pencil")}Editar</button></td></tr>`).join("")}
      </tbody></table></div>
      <div class="dialog-foot" style="margin-top:16px"><button class="btn btn-ghost btn-s" onclick="copiar(DB.config.cnpjs.map(c=>(c.fantasia?c.fantasia+' · ':'')+c.nome+' · CNPJ '+c.cnpj).join('\\n'))">${icon("copy")}Copiar lista para enviar</button></div>` : `<div class="empty">Nenhum CNPJ cadastrado ainda.</div>`}</div>`;
  } else if (CTAB === "masters") {
    const ms = DB.masters || [];
    corpo = `<div class="card"><div class="card-head"><div><h2>Master franqueados</h2><div class="muted" style="font-size:13px">O master recebe os "Royalties MF": um % do líquido, tirado dos royalties da unidade. Escolha o master no cadastro de cada unidade.</div></div><button class="btn btn-primary btn-s" onclick="dlgMaster()">${icon("plus")}Novo master</button></div>
      ${ms.length ? `<div class="tbl-wrap"><table class="tbl-cards" style="min-width:640px"><thead><tr><th>Nome</th><th>CNPJ</th><th>E-mail</th><th class="r">Royalties MF</th><th class="r">Unidades</th><th>Ativo</th><th></th></tr></thead><tbody>
      ${ms.map(m => `<tr><td><b style="color:var(--text-strong)">${esc(m.nome)}</b></td><td class="num" style="white-space:nowrap">${esc(m.cnpj)}</td><td>${esc(m.email || "—")}</td><td class="r num">${pctf(m.royalties)}</td><td class="r num">${DB.franquias.filter(f => f.masterId === m.id).length}</td>
        <td><span class="badge ${m.ativo ? "b-ok" : "b-off"}">${m.ativo ? "Ativo" : "Inativo"}</span></td>
        <td class="r"><button class="btn btn-ghost btn-s" onclick="dlgMaster('${m.id}')">${icon("pencil")}Editar</button></td></tr>`).join("")}
      </tbody></table></div>` : `<div class="empty">Nenhum master franqueado cadastrado ainda.</div>`}</div>`;
  } else if (CTAB === "arte") {
    const a = DB.config.arte, tam = a && (a.tamanho >= 1024 ? (a.tamanho / 1024).toFixed(1).replace(".", ",") + " MB" : a.tamanho + " KB");
    corpo = `<div class="card"><div class="card-head"><div><h2>Arte de produtos e fornecedores</h2><div class="muted" style="font-size:13px">O arquivo que o botão da Regra de comissões baixa. PDF ou imagem, até 50 MB.</div></div>${a ? "" : `<button class="btn btn-primary btn-s" onclick="trocarArte(this)">${icon("upload")}Enviar arquivo</button>`}</div>
      ${a ? `<div class="arte-arq">${icon("file-check")}<div class="arte-txt"><b>${esc(a.nome)}</b><span class="muted">${tam} · enviado em ${new Date(a.em).toLocaleDateString("pt-BR")}</span></div>
        <div class="arte-acoes"><a class="btn btn-ghost btn-s" href="${urlArte(a)}" download>${icon("download")}Baixar</a><button class="btn btn-ghost btn-s" onclick="excluirArte()">${icon("trash-2")}Excluir</button><button class="btn btn-primary btn-s" onclick="trocarArte(this)">${icon("upload")}Trocar arquivo</button></div></div>` : `<div class="empty">Nenhum arquivo enviado ainda.</div>`}</div>`;
  } else {
    const eu = me();
    corpo = `<div class="card"><div class="card-head"><div><h2>Acessos</h2><div class="muted" style="font-size:13px">Quem entra no sistema.</div></div><button class="btn btn-primary btn-s" onclick="dlgUsuario()">${icon("user-plus")}Novo cadastro</button></div>
      <div class="tbl-wrap"><table class="tbl-cards"><thead><tr><th>Nome</th><th>E-mail</th><th>Perfil</th><th>Ativo</th><th></th></tr></thead><tbody>
      ${DB.usuarios.map(u => `<tr><td><span class="pessoa">${avatar(u, "avatar-s")}<span><b style="color:var(--text-strong)">${esc(u.nome)}</b>${u.id === eu.id ? ' <span class="muted">(você)</span>' : ""}${u.perfil === "franqueado" && franqById(u.franquiaId) ? `<span class="muted" style="display:block;font-size:12px">${esc(uniLabel(franqById(u.franquiaId)))}</span>` : ""}</span></span></td><td>${esc(u.email)}</td>
        <td><span class="badge ${u.perfil === "operador" ? "b-pend" : "b-brand"}">${PERFIS[u.perfil]}</span></td>
        <td><button class="switch ${u.ativo?"on":""}" role="switch" aria-checked="${u.ativo}" aria-label="Ativo" ${u.id === eu.id ? "disabled title='Você não pode desativar o próprio acesso'" : ""} onclick="toggleUsuario('${u.id}', this)"></button></td>
        <td class="r" style="white-space:nowrap">${u.perfil === "franqueado" && u.franquiaId ? `<button class="icon-btn" title="Ver o sistema como este franqueado" aria-label="Ver como franqueado" onclick="verComoFranqueado('${u.franquiaId}','${u.id}')">${icon("eye")}</button> ` : ""}<button class="btn btn-ghost btn-s" onclick="dlgUsuario('${u.id}')">${icon("pencil")}Editar</button></td></tr>`).join("")}
      </tbody></table></div>
      <p class="muted" style="margin:16px 0 0;font-size:13px"><b>Administrador:</b> tudo, inclusive configurações. <b>Operador:</b> cadastra vendas e notas e marca pagamentos. <b>Franqueado:</b> só consulta o Painel, as Vendas e as Notas fiscais da própria unidade.</p></div>`;
  }
  shell("config", `
    <div class="page-head"><div><div class="overline">Sistema</div><h1>Configurações</h1></div></div>
    <div class="tabs"><button class="tab ${CTAB==="produtos"?"on":""}" onclick="CTAB='produtos';telaConfig()">Categorias</button><button class="tab ${CTAB==="fornecedores"?"on":""}" onclick="CTAB='fornecedores';telaConfig()">Fornecedores</button><button class="tab ${CTAB==="cnpjs"?"on":""}" onclick="CTAB='cnpjs';telaConfig()">CNPJs</button><button class="tab ${CTAB==="masters"?"on":""}" onclick="CTAB='masters';telaConfig()">Master franqueados</button><button class="tab ${CTAB==="arte"?"on":""}" onclick="CTAB='arte';telaConfig()">Arte</button><button class="tab ${CTAB==="acessos"?"on":""}" onclick="CTAB='acessos';telaConfig()">Acessos</button></div>
    ${corpo}`);
}
function salvarFranqueadora(e) {
  e.preventDefault();
  acao(() => api("PUT", "/config", {franqueadora: {nome:$("#fq-n").value.trim(), cnpj:$("#fq-c").value.trim()}}), "Franqueadora salva", e.submitter);
}
function salvarImpostos(e) {
  e.preventDefault();
  const produtos = [...document.querySelectorAll("[data-imp]")].map(i => ({id: i.dataset.imp, imposto: parseBR(i.value)}));
  if (produtos.some(p => !(p.imposto >= 0 && p.imposto < 100))) return toast("Confira os impostos: precisam estar entre 0 e 99,99%.", true);
  acao(() => api("PUT", "/produtos", {produtos}), "Impostos salvos", e.submitter);
}
// Coluna "CNPJ padrão da nota" em Configurações → Categorias
function celCnpjCat(p) {
  if (p.semNota) return '<span class="muted">Não emite nota fiscal</span>';
  const c = cnpjById(p.cnpjId);
  return c ? `<div class="cat-cnpj"><b>${esc(c.fantasia || c.empresa || c.nome)}</b><span class="muted num">${esc(MASCARAS.cnpj(c.cnpj))}</span></div>` : '<span class="muted">Não definido</span>';
}
function dlgProduto(id) {
  const p = id ? prodById(id) : {nome:"", imposto:21, cnpjId:null, semNota:false};
  const temVenda = id && DB.vendas.some(v => v.produtoId === id);
  openDialog(`${dlgHead(id ? "Editar categoria" : "Nova categoria")}
  <form id="f-pr" novalidate>
    <div class="field"><label for="pr-n">Nome da categoria</label><input class="input" id="pr-n" value="${esc(p.nome)}" maxlength="80" required></div>
    <div class="field"><label for="pr-i">Imposto</label><div class="input-affix" style="max-width:160px"><input class="input num" id="pr-i" inputmode="decimal" data-mask="pct" value="${String(p.imposto).replace(".",",")}" required><span class="suf">%</span></div><span class="help">Descontado do bruto para chegar ao líquido.</span></div>
    <div class="field"><label for="pr-c">CNPJ padrão da nota</label><select class="select" id="pr-c"><option value="">Sem CNPJ padrão</option>${(DB.config.cnpjs || []).map(c => `<option value="${esc(c.id)}" ${!p.semNota && p.cnpjId === c.id ? "selected" : ""}>${esc(cnpjLabel(c))}</option>`).join("")}<option value="sem_nota" ${p.semNota ? "selected" : ""}>Não emite nota fiscal</option></select><span class="help">As vendas desta categoria saem com este CNPJ para a nota do franqueado. Dá para trocar em cada venda.</span></div>
    ${id ? `<p class="muted" style="font-size:13px;margin:0 0 16px">Para ligar fornecedores a esta categoria, use a aba Fornecedores.</p>` : ""}
    <div class="err" id="pr-err" hidden></div>
    <div class="dialog-foot">${id && !temVenda ? `<button type="button" class="btn btn-ghost" style="margin-right:auto;color:var(--danger-ink)" onclick="acao(async()=>{await api('DELETE','/produtos/${id}');closeDialog();},'Categoria removida',this)">Remover</button>` : ""}<button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div>
  </form>`);
  $("#f-pr").onsubmit = e => {
    e.preventDefault();
    const er = $("#pr-err"), fail = x => { er.hidden = false; er.textContent = x; };
    const cv = $("#pr-c").value, dados = {nome:$("#pr-n").value.trim(), imposto:parseBR($("#pr-i").value), cnpjId: cv && cv !== "sem_nota" ? cv : null, semNota: cv === "sem_nota"};
    if (!dados.nome) return fail("Informe o nome da categoria.");
    if (!(dados.imposto >= 0 && dados.imposto < 100)) return fail("O imposto precisa estar entre 0 e 99,99%.");
    acao(async () => { id ? await api("PUT", "/produtos/" + id, dados) : await api("POST", "/produtos", dados); closeDialog(); }, "Categoria salva", e.submitter);
  };
}
function logoDoFornecedor(id, remover) {
  const salva = arquivoId => acao(() => api("PUT", `/fornecedores/${id}/logo`, {arquivoId}), arquivoId ? "Logo do fornecedor atualizado" : "Logo do fornecedor removido").then(ok => { if (ok) dlgFornecedor(id); });
  if (remover) return salva(null);
  escolheFoto(salva);
}
function dlgFornecedor(id) {
  const f = id ? DB.fornecedores.find(x => x.id === id) : {nome:"", ativo:true, produtos:FFP ? [FFP] : []};
  const usado = id && DB.vendas.some(v => v.fornecedor === f.nome);
  openDialog(`${dlgHead(id ? "Editar fornecedor" : "Novo fornecedor")}
  <form id="f-fo" novalidate>
    ${id ? `<div class="foto-ed">${logoForn(f, "logo-forn logo-forn-l")}<div><b style="color:var(--text-strong)">Logo</b><div class="muted" style="font-size:12px">Imagem PNG, JPG ou WEBP. Fica melhor com fundo branco ou transparente.</div><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px"><button type="button" class="btn btn-ghost btn-s" onclick="logoDoFornecedor('${id}')">${icon("camera")}${logoSrc(f) ? "Trocar logo" : "Colocar logo"}</button>${logoSrc(f) ? `<button type="button" class="btn btn-ghost btn-s" onclick="logoDoFornecedor('${id}', true)">${icon("image-off")}Remover</button>` : ""}</div></div></div>` : `<p class="muted" style="font-size:13px;margin:0 0 16px">Depois de salvar, abra o fornecedor em Editar para colocar o logo.</p>`}
    <div class="field"><label for="fo-n">Nome do fornecedor</label><input class="input" id="fo-n" value="${esc(f.nome)}" maxlength="120" placeholder="Banco, seguradora, administradora…" required>${usado ? '<span class="help">Se mudar o nome, as vendas deste fornecedor passam a mostrar o nome novo.</span>' : ""}</div>
    <div class="field"><label>Categorias que ele atende</label><div class="checks">${DB.produtos.map(p => `<label class="check"><input type="checkbox" value="${p.id}" ${f.produtos.includes(p.id) ? "checked" : ""}>${esc(p.nome)}</label>`).join("")}</div></div>
    <div class="field"><label>Situação</label><div style="display:flex;align-items:center;gap:10px;height:44px"><button type="button" class="switch ${f.ativo?"on":""}" id="fo-a" role="switch" aria-checked="${f.ativo}" onclick="this.classList.toggle('on');this.setAttribute('aria-checked',this.classList.contains('on'))"></button><span>Ativo</span></div><span class="help">Inativo não aparece para novas vendas. As vendas já cadastradas continuam com ele.</span></div>
    <div class="err" id="fo-err" hidden></div>
    <div class="dialog-foot">${id ? `<button type="button" class="btn btn-ghost" style="margin-right:auto;color:var(--danger-ink)" onclick="confirmar('Remover fornecedor?','Ele sai das listas de fornecedores. As vendas já cadastradas continuam mostrando o nome dele.','Remover',b=>acao(async()=>{await api('DELETE','/fornecedores/${id}');closeDialog();},'Fornecedor removido',b))">Remover</button>` : ""}<button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div>
  </form>`);
  $("#f-fo").onsubmit = e => {
    e.preventDefault();
    const er = $("#fo-err"), fail = x => { er.hidden = false; er.textContent = x; };
    const dados = {nome:$("#fo-n").value.trim(), ativo:$("#fo-a").classList.contains("on"), produtos:[...document.querySelectorAll("#f-fo .checks input:checked")].map(i => i.value)};
    if (!dados.nome) return fail("Informe o nome do fornecedor.");
    if (!dados.produtos.length) return fail("Marque pelo menos uma categoria.");
    acao(async () => { id ? await api("PUT", "/fornecedores/" + id, dados) : await api("POST", "/fornecedores", dados); closeDialog(); }, "Fornecedor salvo", e.submitter);
  };
}
function dlgCnpj(id) {
  const c = id ? cnpjById(id) : {empresa:"", nome:"", fantasia:"", cnpj:""};
  openDialog(`${dlgHead(id ? "Editar CNPJ da Be.Smart" : "Adicionar CNPJ da Be.Smart")}
  <form id="f-c"><div class="field"><label for="c-em">Nome da empresa</label><input class="input" id="c-em" value="${esc(c.empresa || "")}" required></div>
  <div class="field"><label for="c-n">Razão social</label><input class="input" id="c-n" value="${esc(c.nome)}" required></div>
  <div class="field"><label for="c-fa">Nome fantasia</label><input class="input" id="c-fa" value="${esc(c.fantasia || "")}"></div>
  <div class="field"><label for="c-c">CNPJ</label><input class="input num" id="c-c" value="${esc(MASCARAS.cnpj(c.cnpj))}" placeholder="00.000.000/0000-00" data-mask="cnpj" inputmode="numeric" maxlength="18" required></div>
  <div class="dialog-foot">${id ? `<button type="button" class="btn btn-ghost" style="margin-right:auto;color:var(--danger-ink)" onclick="acao(async()=>{await api('DELETE','/cnpjs/${id}');closeDialog();},'CNPJ removido',this)">Remover</button>` : ""}<button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div></form>`);
  $("#f-c").onsubmit = e => {
    e.preventDefault(); const dados = {empresa:$("#c-em").value.trim(), nome:$("#c-n").value.trim(), fantasia:$("#c-fa").value.trim(), cnpj:$("#c-c").value.trim()};
    if (!dados.empresa || !dados.nome) return toast("Preencha o nome da empresa e a razão social.", true);
    if (!cnpjOk(dados.cnpj) || !digitos(dados.cnpj)) return toast("O CNPJ precisa ter 14 números.", true);
    acao(async () => { id ? await api("PUT", "/cnpjs/" + id, dados) : await api("POST", "/cnpjs", dados); closeDialog(); }, "CNPJ salvo", e.submitter);
  };
}
function dlgMaster(id) {
  const m = id ? DB.masters.find(x => x.id === id) : {nome:"", cnpj:"", email:"", royalties:5, ativo:true};
  openDialog(`${dlgHead(id ? "Editar master franqueado" : "Novo master franqueado")}
  <form id="f-ms" novalidate>
    <div class="field"><label for="ms-n">Nome do master franqueado</label><input class="input" id="ms-n" value="${esc(m.nome)}" required></div>
    <div class="grid2"><div class="field"><label for="ms-c">CNPJ</label><input class="input num" id="ms-c" value="${esc(MASCARAS.cnpj(m.cnpj))}" placeholder="00.000.000/0000-00" data-mask="cnpj" inputmode="numeric" maxlength="18" required></div>
    <div class="field"><label for="ms-e">E-mail</label><input class="input" id="ms-e" type="email" value="${esc(m.email || "")}"></div></div>
    <div class="grid2"><div class="field"><label for="ms-r">Royalties MF</label><div class="input-affix"><input class="input num" id="ms-r" inputmode="decimal" data-mask="pct" value="${String(m.royalties).replace(".",",")}" required><span class="suf">%</span></div><span class="help">Do líquido, tirado dos royalties da unidade.</span></div>
    <div class="field"><label>Situação</label><div style="display:flex;align-items:center;gap:10px;height:44px"><button type="button" class="switch ${m.ativo?"on":""}" id="ms-a" role="switch" aria-checked="${m.ativo}" onclick="this.classList.toggle('on');this.setAttribute('aria-checked',this.classList.contains('on'))"></button><span>Ativo</span></div></div></div>
    <div class="err" id="ms-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div>
  </form>`);
  $("#f-ms").onsubmit = async e => {
    e.preventDefault();
    const er = $("#ms-err"), fail = x => { er.hidden = false; er.textContent = x; };
    const dados = {nome:$("#ms-n").value.trim(), cnpj:$("#ms-c").value.trim(), email:$("#ms-e").value.trim(), royalties:parseBR($("#ms-r").value), ativo:$("#ms-a").classList.contains("on")};
    if (!dados.nome) return fail("Informe o nome do master franqueado.");
    if (digitos(dados.cnpj).length !== 14) return fail("O CNPJ precisa ter 14 números.");
    if (!(dados.royalties >= 0 && dados.royalties <= 100)) return fail("Os royalties MF precisam estar entre 0% e 100%.");
    const btn = e.submitter; btn.disabled = true;
    try { id ? await api("PUT", "/masters/" + id, dados) : await api("POST", "/masters", dados); closeDialog(); await recarregar(); render(); toast("Master franqueado salvo"); }
    catch (x) { fail(x.message); btn.disabled = false; }
  };
}
function fotoDeUsuario(id, remover) {
  const salva = arquivoId => acao(() => api("PUT", `/usuarios/${id}/foto`, {arquivoId}), arquivoId ? "Foto atualizada" : "Foto removida").then(ok => { if (ok) dlgUsuario(id); });
  if (remover) return salva(null);
  escolheFoto(salva);
}
function toggleUsuario(id, btn) { const u = DB.usuarios.find(x => x.id === id); acao(() => api("PUT", "/usuarios/" + id, {ativo: !u.ativo}), u.ativo ? "Cadastro desativado" : "Cadastro reativado", btn); }
function dlgUsuario(id) {
  const u = id ? DB.usuarios.find(x => x.id === id) : {nome:"", email:"", perfil:"operador", franquiaId:""};
  const souEu = id && id === me().id;
  openDialog(`${dlgHead(id ? "Editar cadastro" : "Novo cadastro")}
  <form id="f-u">
    ${id ? `<div class="foto-ed">${avatar(u, "avatar-l")}<div><b style="color:var(--text-strong)">Foto</b>${u.perfil === "franqueado" ? `<div class="muted" style="font-size:12px">É a foto da unidade: muda também no ranking e nas listas.</div>` : ""}<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px"><button type="button" class="btn btn-ghost btn-s" onclick="fotoDeUsuario('${id}')">${icon("camera")}${fotoDe(u) ? "Trocar foto" : "Colocar foto"}</button>${fotoDe(u) ? `<button type="button" class="btn btn-ghost btn-s" onclick="fotoDeUsuario('${id}', true)">${icon("image-off")}Remover</button>` : ""}</div></div></div>` : ""}
    <div class="field"><label for="u-p">Perfil</label><select class="select" id="u-p" ${souEu ? "disabled" : ""}>${Object.entries(PERFIS).map(([k,v]) => `<option value="${k}" ${u.perfil===k?"selected":""}>${v}</option>`).join("")}</select></div>
    <div class="field"><label for="u-n">Nome</label><input class="input" id="u-n" value="${esc(u.nome)}" required></div>
    <div class="field"><label for="u-e">E-mail</label><input class="input" id="u-e" type="email" value="${esc(u.email)}" required></div>
    <div id="u-uni-box">${busca("u-f", "Unidade do franqueado", DB.franquias.map(f => ({valor:f.id, rotulo:f.codigo + " · " + nomeUni(f), codigo:f.codigo})), u.franquiaId, "Digite o número da unidade ou o nome")}<p class="muted" style="font-size:12px;margin:-8px 0 16px">O franqueado vê só o Painel, as Vendas e as Notas fiscais desta unidade, sem poder alterar nada.</p></div>
    <div class="field" id="u-s-box"><label for="u-s">${id ? "Nova senha" : "Senha"}</label><input class="input" id="u-s" type="text" minlength="8" autocomplete="off" ${id ? 'placeholder="Deixe em branco para manter"' : ""}><span class="help">Mínimo de 8 caracteres. Passe para a pessoa e peça para ela trocar em "Minha senha".</span></div>
    <div class="err" id="u-err" hidden></div>
    <div class="dialog-foot"><button type="button" class="btn btn-ghost" onclick="closeDialog()">Cancelar</button><button class="btn btn-primary" type="submit">Salvar</button></div>
  </form>`);
  ligaBusca("u-f");
  const ajusta = () => { $("#u-uni-box").hidden = $("#u-s-box").hidden = $("#u-p").value !== "franqueado"; };
  $("#u-p").addEventListener("change", ajusta); ajusta();
  $("#f-u").onsubmit = async e => {
    e.preventDefault();
    const email = $("#u-e").value.trim().toLowerCase(), er = $("#u-err"), fail = m => { er.hidden = false; er.textContent = m; };
    const perfil = souEu ? u.perfil : $("#u-p").value;
    if (!$("#u-n").value.trim() || !email) return fail("Preencha nome e e-mail.");
    if (DB.usuarios.some(x => x.email.toLowerCase() === email && x.id !== id)) return fail("Já existe um cadastro com esse e-mail.");
    const dados = {nome:$("#u-n").value.trim(), email, perfil};
    if (perfil === "franqueado") { dados.franquiaId = $("#u-f").value; if (!dados.franquiaId) return fail("Escolha a unidade do franqueado."); }
    const s = $("#u-s").value; if (s) dados.senha = s; else if (!id && perfil === "franqueado") return fail("Defina uma senha de pelo menos 8 caracteres.");
    const btn = e.submitter; btn.disabled = true;
    try { id ? await api("PUT", "/usuarios/" + id, dados) : await api("POST", "/usuarios", dados); closeDialog(); await recarregar(); render(); toast("Cadastro salvo"); }
    catch (x) { fail(x.message); btn.disabled = false; }
  };
}

/* ---------------- roteador ---------------- */
function render() {
  CHART_DATA = {}; closeMenu();
  if (tokenRegistro()) return telaRegistro(tokenRegistro());
  if (!SESSAO || !DB) return telaLogin();
  const [, rota, sub] = (location.hash || "#/painel").split("/");
  if (rota === "config" && !isAdmin()) { location.hash = "#/painel"; return; }
  if (isFranq() && !["painel", "vendas", "notas", ""].includes(rota || "")) { location.hash = "#/painel"; return; }
  if (rota === "vendas") { if (sub === "nova") { history.replaceState(null, "", "#/vendas"); return telaVendas(true); } return telaVendas(); }
  if (rota === "franquias") { if (sub) { history.replaceState(null, "", "#/franquias"); } return telaFranquias(); }
  if (rota === "notas") return telaNotas();
  if (rota === "simulador") { if (!isAdmin() || !SIMULADOR_ATIVO) { location.hash = "#/painel"; return; } return telaSimulador(); }
  if (rota === "comparativo") return telaComparativo();
  if (rota === "simular") { if (!isAdmin()) { location.hash = "#/painel"; return; } return telaSimular(); }
  if (rota === "comissoes") { if (!isAdmin()) { location.hash = "#/painel"; return; } return telaComissoes(); }
  if (rota === "ranking") return telaRanking();
  if (rota === "config") return telaConfig();
  return telaPainel();
}
window.addEventListener("hashchange", () => { closeDialog(); if (["painel", ""].includes((location.hash || "#/painel").split("/")[1] || "")) MET_G = "global"; if ((location.hash || "").split("/")[1] === "comparativo") { SPC.lista = null; SPC.analises = null; SPC.cache = {}; SPC.mesId = undefined; } if ((location.hash || "").split("/")[1] === "notas") { SPC.lista = null; SPC.cache = {}; Object.keys(NF_DIV).forEach(k => delete NF_DIV[k]); } if (SESSAO) render(); });
// Página pública do link de vendas: o franqueado registra a venda sem login
async function telaRegistro(token) {
  const fundo = conteudo => { $("#app").innerHTML = `<div class="login reg"><div class="glass g1"></div><div class="glass g2"></div><div class="glass g3"></div><div class="reg-box"><img class="logo" src="${LOGO_BRANCO}" alt="best Franquias">${conteudo}</div></div>`; };
  let d;
  try { d = await api("GET", "/publico/" + token); }
  catch (e) { return fundo(`<div class="login-card"><h1>Link indisponível</h1><p class="muted" style="margin:6px 0 0">${esc(e.message)}</p></div>`); }
  const ob = '<span class="obrig" aria-hidden="true">*</span>';
  const formulario = () => fundo(`<form class="login-card reg-card" id="f-reg" novalidate>
      <div class="reg-quem">${d.unidade.temFoto ? `<img class="reg-foto" src="/api/publico/${token}/foto" alt="">` : `<span class="reg-foto">${esc(iniciais(d.unidade.nome))}</span>`}<div><div class="overline">Unidade ${esc(d.unidade.codigo)}</div><h1>${esc(d.unidade.nome)}</h1><p class="muted" style="margin:2px 0 0">Registre aqui uma venda nova. Campos com * são obrigatórios.</p></div></div>
      <div class="grid2">
        <div class="field"><label for="r-p">Categoria ${ob}</label><select class="select" id="r-p"><option value="">Selecione a categoria</option>${d.produtos.map(p => `<option value="${esc(p.id)}">${esc(p.nome)}</option>`).join("")}</select></div>
        <div class="field"><label for="r-f">Fornecedor <span id="r-f-ob">${ob}</span></label><select class="select" id="r-f" disabled><option value="">Escolha a categoria primeiro</option></select><input class="input" id="r-fo" placeholder="Escreva o nome do fornecedor" maxlength="120" style="margin-top:8px" hidden></div>
      </div>
      <div class="grid2">
        <div class="field"><label for="r-d">Data da venda ${ob}</label><input class="input" id="r-d" type="date"></div>
        <div class="field"><label for="r-c">Cliente ${ob}</label><input class="input" id="r-c" placeholder="Nome do cliente" maxlength="160"></div>
      </div>
      <div class="field"><label for="r-b">Link do card no Bitrix <span id="r-b-ob">${ob}</span></label><input class="input" id="r-b" type="url" placeholder="https://…bitrix24.com.br/crm/deal/details/…"></div>
      <div class="field"><label for="r-o">Observações da negociação</label><textarea class="input textarea" id="r-o" rows="3" maxlength="2000" placeholder="Condições combinadas, detalhes do cliente…"></textarea></div>
      <div class="field"><label for="r-ap">Apólice ou documento da negociação ${ob}</label><label class="drop" id="r-drop" for="r-ap"></label><input id="r-ap" type="file" accept=".pdf,image/*" hidden></div>
      <div class="err" id="r-err" hidden></div>
      <button class="btn btn-primary btn-block" type="submit">${icon("check")}Registrar venda</button>
    </form>`);
  const liga = () => {
    let apolice = null;
    dropArquivo($("#r-drop"), $("#r-ap"), () => apolice, a => apolice = a);
    const forn = () => {
      const pid = $("#r-p").value, sel = $("#r-f"), lista = d.fornecedores[pid] || [];
      sel.innerHTML = `<option value="">${pid ? (lista.length ? "Selecione o fornecedor" : "Nenhum fornecedor na lista") : "Escolha a categoria primeiro"}</option>` + lista.map(n => `<option value="${esc(n)}">${esc(n)}</option>`).join("") + (pid ? `<option value="${OUTRO}">Outros</option>` : "");
      sel.disabled = !pid; $("#r-fo").hidden = true; $("#r-f-ob").hidden = !!pid && !lista.length;
      const cambio = pid === "cambio", bx = $("#r-b"); bx.disabled = cambio; if (cambio) bx.value = ""; bx.placeholder = cambio ? "Câmbio não tem card no Bitrix" : "https://…bitrix24.com.br/crm/deal/details/…"; $("#r-b-ob").hidden = cambio;
    };
    $("#r-p").addEventListener("change", forn);
    $("#r-f").addEventListener("change", () => { const o = $("#r-f").value === OUTRO; $("#r-fo").hidden = !o; if (o) $("#r-fo").focus(); });
    $("#f-reg").addEventListener("input", () => { $("#r-err").hidden = true; });
    $("#f-reg").onsubmit = async e => {
      e.preventDefault();
      const er = $("#r-err"), fail = m => { er.hidden = false; er.textContent = m; er.scrollIntoView({block:"nearest"}); };
      const pid = $("#r-p").value, outro = $("#r-f").value === OUTRO, temLista = (d.fornecedores[pid] || []).length;
      const falta = [];
      if (!pid) falta.push("produto");
      if (pid && temLista && !$("#r-f").value) falta.push("fornecedor");
      if (outro && !$("#r-fo").value.trim()) falta.push("nome do fornecedor");
      if (!$("#r-d").value) falta.push("data da venda");
      if (!$("#r-c").value.trim()) falta.push("cliente");
      if (!$("#r-b").disabled && !$("#r-b").value.trim()) falta.push("link do Bitrix");
      if (!apolice || !apolice.file) falta.push("apólice ou documento da negociação");
      if (falta.length) return fail("Preencha: " + falta.join(", ") + ".");
      if (!$("#r-b").disabled && !/^https?:\/\//i.test($("#r-b").value.trim())) return fail("O link do Bitrix precisa começar com https://");
      const fd = new FormData();
      fd.append("produtoId", pid); fd.append("fornecedor", outro ? $("#r-fo").value.trim() : $("#r-f").value); fd.append("fornecedorOutro", outro ? "1" : "");
      fd.append("data", $("#r-d").value); fd.append("cliente", $("#r-c").value.trim()); fd.append("bitrix", $("#r-b").value.trim()); fd.append("observacoes", $("#r-o").value.trim());
      if (apolice && apolice.file) fd.append("apolice", apolice.file);
      const btn = e.submitter; btn.disabled = true;
      try { await api("POST", `/publico/${token}/vendas`, fd); }
      catch (x) { btn.disabled = false; return fail(x.message); }
      fundo(`<div class="login-card reg-card" style="text-align:center"><div class="reg-ok">${icon("circle-check")}</div><h1>Venda registrada</h1><p class="muted" style="margin:6px 0 20px">A equipe da Best Franquias vai conferir e lançar os pagamentos.</p><button class="btn btn-primary" id="r-mais">${icon("plus")}Registrar outra venda</button></div>`);
      $("#r-mais").onclick = () => { formulario(); liga(); };
    };
  };
  formulario(); liga();
}
const tokenRegistro = () => { const m = (location.hash || "").match(/^#\/registrar\/([0-9a-f]{32})$/); return m ? m[1] : null; };
async function iniciar() {
  if (tokenRegistro()) return telaRegistro(tokenRegistro());
  try {
    const s = await api("GET", "/sessao");
    if (s.precisaSetup) return telaSetup();
    if (!s.usuario) return telaLogin();
    await recarregar(); render();
  } catch (e) {
    $("#app").innerHTML = `<div class="login"><div class="login-box"><div class="login-card"><h1>Não deu para carregar</h1><p class="muted">${esc(e.message)}</p><button class="btn btn-primary btn-block" onclick="location.reload()">Tentar de novo</button></div></div></div>`;
  }
}
iniciar();
