"""Cópia dos dados do envio-cof para as tabelas v2_cof_ do BestPipe (fase 1).

O banco antigo só é lido (SELECT): o endereço fica na variável COF_DATABASE_URL da Vercel. A cópia mantém ids,
tokens, ID da COF, datas (convertidas para UTC), IP e navegador; JSON vira texto. Pode rodar quantas vezes for
preciso: linha que já está aqui e mudou lá é atualizada, linha nova entra, nada é apagado. Na virada (fase 5) roda
uma última vez com o sistema antigo só para consulta.

Pessoas: cada linha de admins vira v2_cof_pessoa, sem a senha, ligada ao login do BestPipe de mesmo e-mail. Ninguém
ganha crachá nem cargo sozinho: o relatório lista quem não tem login e quem era master lá.

No fim confere: quantidade de linhas de cada tabela lá e aqui, e, em cada envio, token, ID da COF, PDF (sha256) e as
datas de abertura e confirmação. O relatório fica em v2_document (space "cof", collection "copia", doc "ultima").
"""

import json
import os
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import create_engine, text

from ..models import db, find_user_by_email
from . import cof_models as m
from .models import V2Document

# tabela de lá -> modelo daqui, na ordem das chaves estrangeiras
TABLES = [
    ("admins", m.V2CofPessoa),
    ("modelos_cof", m.V2CofModelo),
    ("envios", m.V2CofEnvio),
    ("eventos_envio", m.V2CofEvento),
    ("formularios_qualificacao", m.V2CofFormulario),
    ("respostas_qualificacao", m.V2CofResposta),
    ("modelos_contrato", m.V2CofModeloContrato),
    ("contratos", m.V2CofContrato),
    ("aditivos", m.V2CofAditivo),
    ("modelos_aditivo", m.V2CofModeloAditivo),
    ("aditivos_gerados", m.V2CofAditivoGerado),
    ("mensagens_padrao", m.V2CofMensagem),
    ("variaveis_mensagem", m.V2CofVariavel),
]
LABELS = {"admins": "Pessoas", "modelos_cof": "Modelos de COF", "envios": "Envios de COF",
          "eventos_envio": "Registros dos envios", "formularios_qualificacao": "Versões do formulário",
          "respostas_qualificacao": "Respostas do formulário", "modelos_contrato": "Modelos de contrato",
          "contratos": "Contratos", "aditivos": "Aditivos", "modelos_aditivo": "Modelos de aditivo",
          "aditivos_gerados": "Aditivos gerados", "mensagens_padrao": "Mensagens padrão",
          "variaveis_mensagem": "Variáveis das mensagens"}
# colunas que só existem aqui (não vêm de lá e a cópia não mexe)
LOCAL_ONLY = {"user_id", "lead_id", "mandado_em", "cancelada_em", "substituida_por", "tempos"}
# conferidas uma a uma em cada envio
ENVIO_CHECK = ["token", "id_cof", "pdf_sha256", "pdf_r2_key", "enviado_em", "aberto_em", "confirmado_em",
               "confirmado_ip", "status", "excluido_em"]
REPORT = ("cof", "copia", "ultima")
ENV = "COF_DATABASE_URL"


class CopyError(Exception):
    pass


def source_url() -> str:
    return os.environ.get(ENV, "").strip()


def _engine_url(raw: str) -> str:
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    if raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw


def _value(value, is_date: bool = False):
    """Valor de lá no formato daqui: datas em UTC sem fuso, uuid em texto, JSON em texto."""
    if is_date and isinstance(value, str) and value:
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, date):
        return value
    if hasattr(value, "value") and not isinstance(value, (str, bytes)):  # enum
        return value.value
    return value


def _same(a, b) -> bool:
    if isinstance(a, str) and isinstance(b, str) and a[:1] in "[{" and b[:1] in "[{":
        try:
            return json.loads(a) == json.loads(b)
        except ValueError:
            return a == b
    return a == b


def _rows(conn, table: str) -> list[dict]:
    return [dict(r) for r in conn.execute(text(f'SELECT * FROM "{table}"')).mappings().all()]


def _columns(model) -> set[str]:
    return {c.name for c in model.__table__.columns} - LOCAL_ONLY


def copy(url: str | None = None, user_id: int | None = None) -> dict:
    """Copia tudo do envio-cof e devolve (e guarda) o relatório."""
    url = url or source_url()
    if not url:
        raise CopyError(f"Falta a variável {ENV} na Vercel com o endereço do banco do envio-cof.")
    engine = create_engine(_engine_url(url), pool_pre_ping=True)
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    tables, source = [], {}
    try:
        with engine.connect() as conn:
            if engine.dialect.name == "postgresql":
                conn.execute(text("SET TRANSACTION READ ONLY"))  # só leitura, por garantia
            for table, _model in TABLES:
                source[table] = _rows(conn, table)
    except Exception as exc:  # noqa: BLE001 (o relatório mostra o motivo)
        raise CopyError(f"Não foi possível ler o banco do envio-cof: {exc.__class__.__name__}: "
                        f"{str(exc).splitlines()[0][:200]}") from exc
    finally:
        engine.dispose()

    people_report = []
    for table, model in TABLES:
        cols = _columns(model)
        dates = {c.name for c in model.__table__.columns if isinstance(c.type, db.DateTime)}
        existing = {obj.id: obj for obj in model.query.all()}
        added = updated = 0
        for raw in source[table]:
            row = {k: _value(v, k in dates) for k, v in raw.items() if k in cols}
            obj = existing.get(row.get("id"))
            if obj is None:
                if table == "admins" and m.V2CofPessoa.query.filter(
                        db.func.lower(m.V2CofPessoa.email) == (row.get("email") or "").lower()).first():
                    continue  # mesmo e-mail já cadastrado aqui com outro id: fica o daqui
                obj = model(**row)
                db.session.add(obj)
                added += 1
            else:
                changed = False
                for key, value in row.items():
                    if not _same(getattr(obj, key), value):
                        setattr(obj, key, value)
                        changed = True
                updated += changed
            if table == "admins":
                if obj.user_id is None:
                    login = find_user_by_email(obj.email or "")
                    obj.user_id = login.id if login else None
                people_report.append({"email": obj.email, "nome": obj.nome, "papel": obj.papel, "ativo": obj.ativo,
                                      "user_id": obj.user_id})
        db.session.flush()
        tables.append({"table": table, "label": LABELS[table], "source": len(source[table]), "added": added,
                       "updated": updated, "here": model.query.filter(model.id.in_(
                           [str(r["id"]) for r in source[table]])).count() if source[table] else 0})
    db.session.commit()

    problems = [f"{t['label']}: {t['source']} lá, {t['here']} aqui" for t in tables if t["source"] != t["here"]
                and t["table"] != "admins"]
    here = {e.id: e for e in m.V2CofEnvio.query.all()}
    for raw in source["envios"]:
        mine = here.get(str(raw["id"]))
        if mine is None:
            continue
        for col in ENVIO_CHECK:
            if col in raw and not _same(getattr(mine, col), _value(raw[col], col.endswith("_em"))):
                problems.append(f"Envio {raw.get('id_cof') or raw['id']}: {col} diferente")
    report = {"when": started.isoformat(timespec="seconds"), "by": user_id, "tables": tables,
              "people": people_report, "problems": problems[:50], "ok": not problems}
    anterior = last_report() or {}
    if anterior.get("files"):  # a conferência dos arquivos no R2 continua valendo depois de uma cópia nova
        report["files"] = anterior["files"]
    save_report(report, user_id)
    return report


def save_report(report: dict, user_id: int | None) -> None:
    doc = V2Document.query.filter_by(space=REPORT[0], collection=REPORT[1], doc_id=REPORT[2]).first()
    if doc is None:
        doc = V2Document(space=REPORT[0], collection=REPORT[1], doc_id=REPORT[2])
        db.session.add(doc)
    doc.data, doc.updated_by = json.dumps(report, ensure_ascii=False), user_id
    db.session.commit()


def last_report() -> dict | None:
    doc = V2Document.query.filter_by(space=REPORT[0], collection=REPORT[1], doc_id=REPORT[2]).first()
    return doc.as_dict() if doc else None


def check_files(limit: int = 400) -> dict:
    """Confere no R2 se os PDFs apontados pelas tabelas existem (modelos e PDFs gerados)."""
    from . import cof_arquivos

    keys = []
    for model in (m.V2CofModelo, m.V2CofModeloContrato, m.V2CofModeloAditivo):
        keys += [r for (r,) in db.session.query(model.r2_key)]
    for model in (m.V2CofEnvio, m.V2CofContrato, m.V2CofAditivoGerado):
        keys += [r for (r,) in db.session.query(model.pdf_r2_key)]
    keys = list(dict.fromkeys(k for k in keys if k))
    missing, checked = [], 0
    for key in keys[:limit]:
        if cof_arquivos.size(key) is None:
            missing.append(key)
        checked += 1
    report = last_report() or {}
    report["files"] = {"when": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"),
                       "total": len(keys), "checked": checked, "missing": missing[:50],
                       "missing_count": len(missing)}
    save_report(report, None)
    return report["files"]
