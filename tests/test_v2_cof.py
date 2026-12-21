"""Envio de COF no BestPipe, fase 1 (2.0.0-alfa.19): tabelas v2_cof_, cópia dos dados do envio-cof e acesso ao R2."""

import json
import sqlite3
from datetime import datetime

from app.models import User, db
from app.v2 import cof_arquivos, cof_copia
from app.v2.cof_models import V2CofEnvio, V2CofEvento, V2CofFormulario, V2CofPessoa, V2CofResposta

from .conftest import login
from .test_v2 import make_master

KEY, SECRET = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"


def test_r2_signatures_match_aws_examples():
    """Assinatura feita à mão (sem boto3), conferida com os dois exemplos da documentação da AWS."""
    query = cof_arquivos.presign("GET", "examplebucket.s3.amazonaws.com", "/test.txt", KEY, SECRET,
                                 datetime(2013, 5, 24), 86400, region="us-east-1")
    assert query.endswith("aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404")
    auth = cof_arquivos.sign_headers(
        "GET", "/test.txt", {"Host": "examplebucket.s3.amazonaws.com", "Range": "bytes=0-9",
                             "x-amz-content-sha256": cof_arquivos.EMPTY_HASH, "x-amz-date": "20130524T000000Z"},
        cof_arquivos.EMPTY_HASH, KEY, SECRET, datetime(2013, 5, 24), region="us-east-1")
    assert auth.endswith("f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")


def test_r2_not_configured(monkeypatch):
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)
    ok, message = cof_arquivos.check()
    assert not ok and "R2_ACCOUNT_ID" in message
    monkeypatch.setenv("R2_ACCOUNT_ID", "conta")
    monkeypatch.setenv("R2_ACCESS_KEY_ID", "k")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "s")
    link = cof_arquivos.url("envios/abc.pdf", 60)
    assert link.startswith("https://conta.r2.cloudflarestorage.com/sist-envio-cof/envios/abc.pdf?")
    assert "X-Amz-Signature=" in link and "X-Amz-Expires=60" in link


SCHEMA = """
CREATE TABLE admins (id TEXT PRIMARY KEY, email TEXT, nome TEXT, papel TEXT, ativo BOOLEAN, senha_hash TEXT,
  senha_atualizada_em TEXT, sessao_versao INTEGER, ultimo_acesso_em TEXT, codigo_link TEXT, criado_em TEXT);
CREATE TABLE modelos_cof (id TEXT PRIMARY KEY, tipo TEXT, versao INTEGER, r2_key TEXT, nome_arquivo TEXT,
  tamanho_bytes INTEGER, sha256 TEXT, atual BOOLEAN, enviado_por TEXT, criado_em TEXT);
CREATE TABLE envios (id TEXT PRIMARY KEY, token TEXT, nome_completo TEXT, cpf TEXT, id_cof TEXT, email TEXT,
  telefone TEXT, modelo_cof_id TEXT, pdf_r2_key TEXT, pdf_sha256 TEXT, enviado_por TEXT, enviado_em TEXT,
  status TEXT, aberto_em TEXT, aberto_ip TEXT, aberto_user_agent TEXT, confirmado_em TEXT, confirmado_ip TEXT,
  confirmado_user_agent TEXT, erro_envio TEXT, origem TEXT, visualizado_em TEXT, token_qualificacao TEXT,
  qualificacao_enviada_em TEXT, qualificacao_aberta_em TEXT, qualificacao_preenchida_em TEXT, negociacao TEXT,
  status_qualificacao TEXT, excluido_em TEXT, excluido_por TEXT);
CREATE TABLE eventos_envio (id TEXT PRIMARY KEY, envio_id TEXT, tipo TEXT, ip TEXT, user_agent TEXT, admin_id TEXT,
  detalhe TEXT, criado_em TEXT);
CREATE TABLE formularios_qualificacao (id TEXT PRIMARY KEY, versao INTEGER, estrutura TEXT, atual BOOLEAN,
  criado_por TEXT, criado_em TEXT);
CREATE TABLE respostas_qualificacao (id TEXT PRIMARY KEY, envio_id TEXT, formulario_id TEXT, respostas TEXT,
  preenchido_em TEXT, ip TEXT, user_agent TEXT);
CREATE TABLE modelos_contrato (id TEXT PRIMARY KEY);
CREATE TABLE contratos (id TEXT PRIMARY KEY);
CREATE TABLE aditivos (id TEXT PRIMARY KEY);
CREATE TABLE modelos_aditivo (id TEXT PRIMARY KEY);
CREATE TABLE aditivos_gerados (id TEXT PRIMARY KEY);
CREATE TABLE mensagens_padrao (id TEXT PRIMARY KEY, chave TEXT, assunto TEXT, texto TEXT, criado_por TEXT,
  criado_em TEXT);
CREATE TABLE variaveis_mensagem (id TEXT PRIMARY KEY, nome TEXT, texto TEXT, url TEXT, criado_por TEXT,
  criado_em TEXT, atualizado_por TEXT, atualizado_em TEXT);
"""
ANA, BRUNO = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
MODELO, ENVIO, FORM = "33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444", \
    "55555555-5555-5555-5555-555555555555"


def _source(tmp_path) -> str:
    path = tmp_path / "envio-cof.db"
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO admins VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (ANA, "Admin@Best.com", "Ana Master", "master", 1, "scrypt$segredo", None, 3, None, "ana123",
                 "2026-11-01T12:00:00+00:00"))
    con.execute("INSERT INTO admins VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (BRUNO, "bruno@best.com", "Bruno", "admin", 1, "scrypt$outro", None, 1, None, None,
                 "2026-11-02T12:00:00+00:00"))
    con.execute("INSERT INTO modelos_cof VALUES (?,?,?,?,?,?,?,?,?,?)",
                (MODELO, "home_office", 1, "modelos/ho-v1.pdf", "COF.pdf", 1000, "ab" * 32, 1, ANA,
                 "2026-11-01T12:00:00+00:00"))
    con.execute("INSERT INTO envios (id, token, nome_completo, cpf, id_cof, email, telefone, modelo_cof_id, "
                "pdf_r2_key, pdf_sha256, enviado_por, enviado_em, status, aberto_em, aberto_ip, confirmado_em, "
                "confirmado_ip, origem, token_qualificacao, negociacao, status_qualificacao) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ENVIO, "tok-carla", "Carla Souza", "12345678901", "AB12CD34EF56", "carla@x.com", "21999990000",
                 MODELO, "envios/carla.pdf", "cd" * 32, BRUNO, "2026-12-01T10:00:00-03:00", "confirmado",
                 "2026-12-01T10:05:00-03:00", "200.1.1.1", "2026-12-01T10:07:30-03:00", "200.1.1.1", "painel",
                 "q" * 64, "em_andamento", "enviada"))
    con.execute("INSERT INTO eventos_envio VALUES (?,?,?,?,?,?,?,?)",
                ("e1", ENVIO, "enviado", None, None, BRUNO, None, "2026-12-01T13:00:00+00:00"))
    con.execute("INSERT INTO eventos_envio VALUES (?,?,?,?,?,?,?,?)",
                ("e2", ENVIO, "confirmado", "200.1.1.1", "Mozilla", None, None, "2026-12-01T13:07:30+00:00"))
    con.execute("INSERT INTO formularios_qualificacao VALUES (?,?,?,?,?,?)",
                (FORM, 1, json.dumps({"perguntas": [{"id": "p1", "titulo": "Profissão"}]}), 1, ANA,
                 "2026-11-01T12:00:00+00:00"))
    con.execute("INSERT INTO respostas_qualificacao VALUES (?,?,?,?,?,?,?)",
                ("r1", ENVIO, FORM, json.dumps({"p1": "Engenheira"}), "2026-12-02T15:00:00+00:00", None, None))
    con.commit()
    con.close()
    return f"sqlite:///{path}"


def test_copy_from_envio_cof(app, tmp_path):
    url = _source(tmp_path)
    with app.app_context():
        db.session.query(User).filter_by(username="admin").one().email = "admin@best.com"
        db.session.commit()
        report = cof_copia.copy(url=url, user_id=1)
        assert report["ok"], report["problems"]
        by_table = {t["table"]: t for t in report["tables"]}
        assert by_table["envios"]["source"] == by_table["envios"]["here"] == 1
        assert by_table["eventos_envio"]["added"] == 2
        envio = db.session.get(V2CofEnvio, ENVIO)
        # prova de entrega intacta: token, ID da COF, PDF e horários (convertidos para UTC)
        assert envio.token == "tok-carla" and envio.id_cof == "AB12CD34EF56" and envio.pdf_sha256 == "cd" * 32
        assert envio.enviado_em == datetime(2026, 12, 1, 13, 0) and envio.confirmado_em == datetime(2026, 12, 1, 13, 7, 30)
        assert envio.confirmado_ip == "200.1.1.1" and envio.enviado_por == BRUNO and envio.lead_id is None
        assert json.loads(db.session.get(V2CofResposta, "r1").respostas) == {"p1": "Engenheira"}
        assert db.session.get(V2CofFormulario, FORM).estrutura_dict["perguntas"][0]["titulo"] == "Profissão"
        # pessoas: ligadas ao login de mesmo e-mail, sem senha e sem ganhar crachá
        ana = db.session.get(V2CofPessoa, ANA)
        admin = User.query.filter_by(username="admin").one()
        assert ana.user_id == admin.id and ana.papel == "master" and ana.codigo_link == "ana123"
        assert not hasattr(ana, "senha_hash") and db.session.get(V2CofPessoa, BRUNO).user_id is None
        assert not admin.is_superadmin
        assert cof_copia.last_report()["ok"]

    # mudou lá: atualiza o que mudou, traz o novo, não duplica nem apaga
    con = sqlite3.connect(url[len("sqlite:///"):])
    con.execute("UPDATE envios SET negociacao = 'convertida' WHERE id = ?", (ENVIO,))
    con.execute("INSERT INTO eventos_envio VALUES (?,?,?,?,?,?,?,?)",
                ("e3", ENVIO, "negociacao_alterada", None, None, ANA, "convertida", "2026-12-03T12:00:00+00:00"))
    con.commit()
    con.close()
    with app.app_context():
        # a conferência dos arquivos no R2 continua valendo depois de uma cópia nova (a virada depende dela)
        files = {"when": "2026-12-21T17:00:00", "checked": 1, "total": 1, "missing_count": 0, "missing": []}
        cof_copia.save_report({**cof_copia.last_report(), "files": files}, None)
        report = cof_copia.copy(url=url)
        assert cof_copia.last_report()["files"] == files
        by_table = {t["table"]: t for t in report["tables"]}
        assert by_table["envios"]["updated"] == 1 and by_table["envios"]["added"] == 0
        assert by_table["eventos_envio"]["added"] == 1 and V2CofEvento.query.count() == 3
        assert db.session.get(V2CofEnvio, ENVIO).negociacao == "convertida"
        again = cof_copia.copy(url=url)
        assert sum(t["added"] + t["updated"] for t in again["tables"]) == 0 and again["ok"]


def test_copy_screen(app, client, tmp_path, monkeypatch):
    page = client.get("/v2/configuracoes/dados").get_data(as_text=True)
    assert 'id="cof"' in page and "COF_DATABASE_URL" in page and "Só o admin master traz os dados" in page
    # administrador comum não traz os dados
    monkeypatch.setenv("COF_DATABASE_URL", _source(tmp_path))
    client.post("/v2/configuracoes/dados/cof/copiar")
    with app.app_context():
        assert V2CofEnvio.query.count() == 0
    make_master(app)
    master = login(app, "admin")
    response = master.post("/v2/configuracoes/dados/cof/copiar", follow_redirects=True)
    text = response.get_data(as_text=True)
    assert "trazidos e conferidos" in text and "Envios de COF" in text and "Sem login" in text
    with app.app_context():
        assert V2CofEnvio.query.count() == 1
    # sem a variável, explica o que falta
    monkeypatch.delenv("COF_DATABASE_URL")
    text = master.post("/v2/configuracoes/dados/cof/copiar", follow_redirects=True).get_data(as_text=True)
    assert "Falta a variável COF_DATABASE_URL" in text
