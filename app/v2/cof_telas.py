"""Envio de COF no BestPipe, fase 2 (2.0.0-alfa.24): as telas do time, só para consulta.

Lista com os cards e os filtros do envio-cof, detalhe de cada envio (dados, histórico, contratos e aditivos), as
respostas do formulário de qualificação e os PDFs (link assinado do R2, que vence em minutos). Tudo lê as tabelas
v2_cof_, preenchidas pela cópia da fase 1 ("Trazer os dados"). Criar e enviar COF continua no envio-cof até a virada,
quando chegam também as páginas do candidato: assim nenhuma COF fica dividida entre os dois sistemas.

Regras que vêm do envio-cof: envio excluído (excluido_em) não aparece; datas em America/Sao_Paulo; nada aqui
altera o texto de uma COF ou de um contrato.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_

from ..models import db, utcnow
from ..pipedrive import BRASILIA_OFFSET, to_brasilia
from .cof_models import (V2CofAditivo, V2CofAditivoGerado, V2CofContrato, V2CofEnvio, V2CofFormulario,
                         V2CofModelo, V2CofModeloAditivo, V2CofModeloContrato, V2CofPessoa, V2CofResposta)

DIAS_PARA_ASSINAR = 10  # depois do envio da COF (Lei 13.966/2019); até a 2.0.0-alfa.200, da confirmação de recebimento
POR_PAGINA = 20

MODELO = {"home_office": "Home Office", "sala_comercial": "Sala comercial/Loja física"}
NEGOCIACAO = {"em_andamento": "Em andamento", "cancelada": "Cancelada", "convertida": "Convertida"}
STATUS_QUALIFICACAO = {"nao_enviada": "Não enviada", "enviada": "Enviada", "aprovado": "Aprovado",
                       "reprovado": "Reprovado"}
ORIGEM = {"painel": "Painel", "rapido": "Link para mobile", "link_cadastro": "Link de cadastro (candidato preencheu)"}
UUID = re.compile(r"^[0-9a-f-]{36}$")


# ------------------------------------------------------------------ formatos

def br(value: datetime | None, fmt: str = "%d/%m/%Y às %H:%M") -> str:
    """Data gravada em UTC, mostrada no horário de Brasília."""
    return to_brasilia(value).strftime(fmt) if value else "—"


def liberado(mandado_em: datetime | None) -> datetime | None:
    """Liberado para assinar: 10 dias depois do envio, na mesma hora."""
    return mandado_em + timedelta(days=DIAS_PARA_ASSINAR) if mandado_em else None


def situacao(mandado_em: datetime | None) -> tuple[str, str]:
    """Status da seção COF na ficha do lead, com a cor (2.0.0-alfa.207)."""
    libera = liberado(mandado_em)
    if libera is None:
        return "Envio pendente", "red"
    return ("Prazo vencido", "green") if libera <= utcnow() else ("Aguardando 10 dias", "amber")


def digits(value) -> str:
    return re.sub(r"\D", "", str(value or ""))


def telefone(value) -> str:
    d = digits(value)
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return str(value or "")


def cpf(value) -> str:
    d = digits(value)[:11]
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (value or "—")


def pessoas() -> dict[str, V2CofPessoa]:
    return {p.id: p for p in V2CofPessoa.query.all()}


def nome_pessoa(people: dict, pessoa_id: str | None) -> str:
    p = people.get(pessoa_id)
    return (p.nome or p.email) if p else "—"


# ------------------------------------------------------------------ lista

def filtros(args) -> dict:
    def one(key, valid=None):
        value = (args.get(key) or "").strip()[:100]
        return value if value and (valid is None or value in valid) else ""

    page = args.get("pagina", type=int) or 1
    return {"q": one("q"), "rec": one("rec", ("pendente", "aberta")), "modelo": one("modelo", MODELO),
            "de": one("de"), "ate": one("ate"), "por": one("por"), "qual": one("qual", ("preenchido", "pendente")),
            "sq": one("sq", STATUS_QUALIFICACAO), "neg": one("neg", NEGOCIACAO), "pagina": max(page, 1)}


def _day(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None


def _query(f: dict):
    query = V2CofEnvio.query.join(V2CofModelo, V2CofModelo.id == V2CofEnvio.modelo_cof_id) \
        .filter(V2CofEnvio.excluido_em.is_(None))
    if f.get("q"):
        term = "%" + re.sub(r"([\\%_])", r"\\\1", f["q"]) + "%"
        terms = [V2CofEnvio.nome_completo.ilike(term), V2CofEnvio.email.ilike(term), V2CofEnvio.id_cof.ilike(term)]
        d = digits(f["q"])
        if len(d) >= 3:
            terms += [V2CofEnvio.telefone.like(f"%{d}%"), V2CofEnvio.cpf.like(f"%{d}%")]
        query = query.filter(or_(*terms))
    if f.get("rec") == "aberta":
        query = query.filter(V2CofEnvio.aberto_em.isnot(None))
    elif f.get("rec") == "pendente":
        query = query.filter(V2CofEnvio.aberto_em.is_(None), V2CofEnvio.cancelada_em.is_(None))
    if f.get("modelo"):
        query = query.filter(V2CofModelo.tipo == f["modelo"])
    start, end = _day(f.get("de", "")), _day(f.get("ate", ""))
    if start:  # dias em Brasília → instantes em UTC
        query = query.filter(V2CofEnvio.mandado_em >= start - BRASILIA_OFFSET)
    if end:
        query = query.filter(V2CofEnvio.mandado_em < end + timedelta(days=1) - BRASILIA_OFFSET)
    if f.get("por") and UUID.match(f["por"]):
        query = query.filter(V2CofEnvio.enviado_por == f["por"])
    if f.get("qual") == "preenchido":
        query = query.filter(V2CofEnvio.qualificacao_preenchida_em.isnot(None))
    elif f.get("qual") == "pendente":
        query = query.filter(V2CofEnvio.qualificacao_preenchida_em.is_(None))
    if f.get("sq"):
        query = query.filter(V2CofEnvio.status_qualificacao == f["sq"])
    if f.get("neg"):
        query = query.filter(V2CofEnvio.negociacao == f["neg"])
    return query


def listar(f: dict) -> tuple[list, int]:
    query = _query(f)
    total = query.count()
    rows = (query.add_entity(V2CofModelo)
            .order_by(V2CofEnvio.enviado_em.desc(), V2CofEnvio.id.desc())
            .offset((f["pagina"] - 1) * POR_PAGINA).limit(POR_PAGINA).all())
    return rows, total


@dataclass
class Resumo:
    enviadas: int = 0
    abertas: int = 0
    prazo_cumprido: int = 0
    convertidas: int = 0
    canceladas: int = 0


def resumo(f: dict, now: datetime | None = None) -> Resumo:
    """Cards do topo, com os mesmos filtros da tabela."""
    now = now or datetime.utcnow()
    query = _query(f)
    limit = now - timedelta(days=DIAS_PARA_ASSINAR)
    counts = query.with_entities(
        func.count(V2CofEnvio.mandado_em),
        func.count(V2CofEnvio.aberto_em),
        func.sum(_case(V2CofEnvio.mandado_em <= limit)),
        func.sum(_case(V2CofEnvio.negociacao == "convertida")),
        func.sum(_case(V2CofEnvio.negociacao == "cancelada")),
    ).one()
    return Resumo(*[int(v or 0) for v in counts])


def _case(condition):
    from sqlalchemy import case

    return case((condition, 1), else_=0)


def remetentes() -> list[V2CofPessoa]:
    ids = {i for (i,) in V2CofEnvio.query.with_entities(V2CofEnvio.enviado_por).distinct()}
    return sorted([p for p in V2CofPessoa.query.all() if p.id in ids], key=lambda p: (p.nome or p.email).lower())


def tem_dados() -> bool:
    return V2CofEnvio.query.limit(1).count() > 0


# ------------------------------------------------------------------ detalhe

def envio(envio_id: str) -> V2CofEnvio | None:
    if not UUID.match(envio_id or ""):
        return None
    item = db.session.get(V2CofEnvio, envio_id)
    return item if item is not None and item.excluido_em is None else None


@dataclass
class Documento:
    id: str
    tipo: str  # contrato | aditivo
    titulo: str
    versao: int
    gerado_em: datetime
    por: str


def documentos(item: V2CofEnvio, people: dict) -> list[Documento]:
    """Contratos e aditivos gerados para o candidato (não excluídos), do mais recente para o mais antigo."""
    out = []
    rows = (V2CofContrato.query.filter_by(envio_id=item.id, excluido_em=None)
            .join(V2CofModeloContrato, V2CofModeloContrato.id == V2CofContrato.modelo_contrato_id)
            .add_entity(V2CofModeloContrato).all())
    for doc, modelo in rows:
        out.append(Documento(doc.id, "contrato", f"Contrato {MODELO.get(modelo.tipo, modelo.tipo)}", modelo.versao,
                             doc.gerado_em, nome_pessoa(people, doc.gerado_por)))
    rows = (V2CofAditivoGerado.query.filter_by(envio_id=item.id, excluido_em=None)
            .join(V2CofModeloAditivo, V2CofModeloAditivo.id == V2CofAditivoGerado.modelo_aditivo_id)
            .join(V2CofAditivo, V2CofAditivo.id == V2CofModeloAditivo.aditivo_id)
            .add_entity(V2CofModeloAditivo).add_entity(V2CofAditivo).all())
    for doc, modelo, aditivo in rows:
        out.append(Documento(doc.id, "aditivo", aditivo.nome, modelo.versao, doc.gerado_em,
                             nome_pessoa(people, doc.gerado_por)))
    return sorted(out, key=lambda d: d.gerado_em, reverse=True)


def pdf_do_documento(tipo: str, doc_id: str) -> tuple[str, str] | None:
    """(chave no R2, nome do arquivo) de um contrato ou aditivo gerado (não excluído)."""
    if not UUID.match(doc_id or ""):
        return None
    model = V2CofContrato if tipo == "contrato" else V2CofAditivoGerado if tipo == "aditivo" else None
    doc = db.session.get(model, doc_id) if model else None
    if doc is None or doc.excluido_em is not None:
        return None
    parent = db.session.get(V2CofEnvio, doc.envio_id) if doc.envio_id else None
    if parent is not None and parent.excluido_em is not None:
        return None
    label = "Contrato" if tipo == "contrato" else "Aditivo"
    return doc.pdf_r2_key, f"{label}-{arquivo(doc.nome_franqueado)}.pdf"


def arquivo(nome: str) -> str:
    import unicodedata

    plain = unicodedata.normalize("NFD", nome or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9-]+", "-", plain).strip("-") or "documento"


# ------------------------------------------------------------------ respostas do formulário

def _visivel(pergunta: dict, respostas: dict, por_id: dict, depth: int = 0) -> bool:
    cond = pergunta.get("condicao")
    if not cond:
        return True
    origem = por_id.get(cond.get("perguntaId"))
    if origem is None or depth > 50 or not _visivel(origem, respostas, por_id, depth + 1):
        return False
    value = respostas.get(origem["id"])
    return cond.get("opcao") in value if isinstance(value, list) else value == cond.get("opcao")


def _endereco(e: dict) -> str:
    numero = (e.get("numero") or "").strip()
    cidade_uf = "/".join(x for x in ((e.get("cidade") or "").strip(), (e.get("uf") or "").strip()) if x)
    cep = digits(e.get("cep"))[:8]
    parts = [(e.get("logradouro") or "").strip(), (f"nº {numero}" if numero[:1].isdigit() else numero),
             (e.get("complemento") or "").strip(), (e.get("bairro") or "").strip(), cidade_uf,
             (f"CEP {cep[:5]}-{cep[5:]}" if len(cep) > 5 else (f"CEP {cep}" if cep else ""))]
    return ", ".join(p for p in parts if p)


def texto_da_resposta(pergunta: dict, value) -> str:
    if isinstance(value, dict):
        return _endereco(value)
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    if not isinstance(value, str) or not value.strip():
        return ""
    tipo = pergunta.get("tipo")
    if tipo == "data":
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value)
        return f"{m[3]}/{m[2]}/{m[1]}" if m else value
    if tipo == "cpf":
        return cpf(value)
    if tipo == "telefone":
        return telefone(value)
    return value


def respostas(item: V2CofEnvio) -> dict | None:
    """Seções com as perguntas visíveis e as respostas do candidato, na versão do formulário que ele preencheu."""
    row = V2CofResposta.query.filter_by(envio_id=item.id).first()
    if row is None:
        return None
    form = db.session.get(V2CofFormulario, row.formulario_id)
    try:
        estrutura = json.loads(form.estrutura) if form else {}
        dados = json.loads(row.respostas or "{}")
    except ValueError:
        estrutura, dados = {}, {}
    secoes = estrutura.get("secoes") or []
    por_id = {p["id"]: p for s in secoes for p in s.get("perguntas") or [] if isinstance(p, dict) and "id" in p}
    out = []
    for secao in secoes:
        itens = [{"titulo": p.get("titulo", ""), "texto": texto_da_resposta(p, dados.get(p["id"]))}
                 for p in secao.get("perguntas") or [] if p.get("id") in por_id and _visivel(p, dados, por_id)]
        out.append({"titulo": secao.get("titulo", ""), "descricao": secao.get("descricao", ""), "itens": itens})
    return {"titulo": estrutura.get("titulo") or "Formulário de qualificação",
            "preenchido_em": row.preenchido_em, "versao": form.versao if form else None, "ip": row.ip,
            "user_agent": row.user_agent, "secoes": out}


def tempo(segundos: int) -> str:
    """"45 s", "12 min 30 s", "1 h 5 min", "2 dias e 3 h"."""
    s = max(int(segundos), 0)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min" + (f" {s % 60} s" if s % 60 else "")
    if s < 86400:
        return f"{s // 3600} h" + (f" {s % 3600 // 60} min" if s % 3600 >= 60 else "")
    dias, horas = s // 86400, s % 86400 // 3600
    return f"{dias} dia{'s' if dias > 1 else ''}" + (f" e {horas} h" if horas else "")


def tempo_formulario(item: V2CofEnvio) -> dict | None:
    """Tempo de preenchimento (de abrir o link a enviar) e quanto dele foi em cada etapa (2.0.0-alfa.207). As etapas contam só
    com o formulário na tela; o resto do tempo aparece à parte. None: não preenchido, ou a abertura não foi registrada."""
    abriu, enviou = item.qualificacao_aberta_em, item.qualificacao_preenchida_em
    if not abriu or not enviou or enviou <= abriu:
        return None
    total = round((enviou - abriu).total_seconds())
    row = V2CofResposta.query.filter_by(envio_id=item.id).first()
    form = db.session.get(V2CofFormulario, row.formulario_id) if row and row.tempos else None
    etapas, fora = [], 0
    if form:
        tempos, secoes = json.loads(row.tempos), form.estrutura_dict.get("secoes") or []
        nomes = ["Antes de começar"] + [f"{i}. {s.get('titulo') or f'Etapa {i}'}" for i, s in enumerate(secoes, 1)]
        maior = max(tempos) or 1
        etapas = [{"nome": n, "tempo": tempo(s), "parte": round(100 * s / maior)} for n, s in zip(nomes, tempos, strict=False)]
        fora = max(total - sum(tempos), 0)
    return {"total": tempo(total), "abriu": abriu, "enviou": enviou, "etapas": etapas,
            "fora": tempo(fora) if fora > 5 else None}  # poucos segundos são o carregamento e o envio


# ------------------------------------------------------------------ ficha do lead

def do_lead(lead) -> list[V2CofEnvio]:
    """COFs do lead: as ligadas a ele e as do mesmo e-mail ou telefone (as que vieram do envio-cof)."""
    terms = [V2CofEnvio.lead_id == lead.id]
    if lead.email:
        terms.append(func.lower(V2CofEnvio.email) == lead.email.lower())
    phone = digits(lead.phone)
    if len(phone) >= 10:
        terms.append(V2CofEnvio.telefone.like(f"%{phone[-8:]}"))
    rows = (V2CofEnvio.query.filter(V2CofEnvio.excluido_em.is_(None), or_(*terms))
            .order_by(V2CofEnvio.enviado_em.desc()).limit(10).all())
    if len(phone) >= 10:  # o mesmo final não basta: confere o DDD e o número inteiro
        rows = [r for r in rows if r.lead_id == lead.id or (lead.email and r.email.lower() == lead.email.lower())
                or digits(r.telefone)[-len(phone):] == phone or digits(r.telefone)[-10:] == phone[-10:]]
    return rows


def atuais(leads) -> dict[int, V2CofEnvio]:
    """atual(do_lead(lead)) de vários leads com uma consulta só, para o quadro."""
    if not leads:
        return {}
    by_lead, by_email, by_phone = {}, {}, {}
    for c in (V2CofEnvio.query.filter(V2CofEnvio.excluido_em.is_(None), V2CofEnvio.cancelada_em.is_(None))
              .order_by(V2CofEnvio.enviado_em.desc())):  # a primeira de cada chave é a mais nova
        by_lead.setdefault(c.lead_id, c)
        by_email.setdefault((c.email or "").lower(), c)
        by_phone.setdefault(digits(c.telefone)[-10:], c)
    out = {}
    for lead in leads:
        phone = digits(lead.phone)
        found = [by_lead.get(lead.id), by_email.get(lead.email.lower()) if lead.email else None,
                 by_phone.get(phone[-10:]) if len(phone) >= 10 else None]
        found = [c for c in found if c is not None]
        if found:
            out[lead.id] = max(found, key=lambda c: c.enviado_em)
    return out


def atual(cofs: list[V2CofEnvio]) -> V2CofEnvio | None:
    """A COF que vale, das do lead: a última gerada, fora as canceladas (2.0.0-alfa.183)."""
    return next((c for c in cofs if c.cancelada_em is None), None)
