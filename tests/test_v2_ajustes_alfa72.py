"""2.0.0-alfa.72: foto do closer no card do Pipeline SDR, confirmação de presença só por WhatsApp, Gerar COF com ou sem
lead, dados da pessoa (nome, e-mail, telefone e foto) em Usuários, Sessões liberadas por área e o closer na lista de
candidatos do contrato."""

import base64
import io

from PIL import Image

from app.models import User, db
from app.v2 import cof_publico
from app.v2.models import V2Activity, V2UserProfile

from .conftest import login
from .test_v2 import add_user
from .test_v2_atividades import _business, _fmt, _new_lead, _open
from .test_v2_cof_contratos import _seed as seed_contrato
from .test_v2_cof_envio import DADOS, r2  # noqa: F401 (fixture)
from .test_v2_cof_envio import _seed as seed_cof


def _scheduled(app, admin):
    closer_id = add_user(app, "carla", pd_role="closer")
    lead = _new_lead(app, admin)
    url = f"/v2/crm/leads/{lead.id}"
    admin.post(f"{url}/etapa", data={"etapa": "tentativa"})
    admin.post(f"{url}/qualificacao", data={"q_vendas": "Sim", "q_atual": "Vendas", "q_fin": "Não",
                                            "q_empreender": "Sim", "q_desafio": "Renda",
                                            "s2_grav": "https://gravacao.example.com/1"})
    admin.post(f"{url}/reuniao", data={"quando": _fmt(_business(3)), "closer": closer_id, "tipo": "online",
                                       "link": "https://meet.example.com/x", "email": "x@x.com"})
    return lead, closer_id


def test_card_do_sdr_com_foto_do_closer_e_confirmacao_so_whatsapp(app):
    admin = login(app, "admin")
    lead, closer_id = _scheduled(app, admin)
    board = admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    card = board.split('id="etapa-reuniao"')[1].split("</section>")[0]
    assert "v2-deal-av" in card and "Closer:" in card
    confirm = [a for a in _open(app, lead.id) if a.kind == "confirm"]
    if confirm:  # a confirmação só nasce se a reunião não for logo em seguida
        assert confirm[0].type == "whatsapp"
        focus = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True).split("<h2>Foco</h2>")[1]
        card = focus.split("Confirmar presença na reunião")[1].split('class="bp-fcard')[0]
        assert 'href="tel:' not in card
    # a confirmação antiga (Ligação + WhatsApp) também perde o Ligar
    with app.app_context():
        for a in V2Activity.query.filter_by(lead_id=lead.id, kind="confirm").all():
            a.type = "ligacao_whatsapp"
        db.session.commit()
    if confirm:
        focus = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True).split("<h2>Foco</h2>")[1]
        assert 'href="tel:' not in focus.split("Confirmar presença na reunião")[1].split('class="bp-fcard')[0]


def test_gerar_cof_com_ou_sem_lead(app, r2):  # noqa: F811
    lead_id = seed_cof(app)
    with app.app_context():
        cof_publico.ligar(True)
    closer = login(app, "closer")
    lista = closer.get("/v2/cof/").get_data(as_text=True)
    assert "Vincular a um lead" in lista and "Sem vincular a um lead" in lista
    assert 'href="/v2/cof/nova?sem_lead=1"' in lista
    form = closer.get("/v2/cof/nova?sem_lead=1").get_data(as_text=True)
    assert 'name="nome_completo"' in form and 'name="sem_lead" value="1"' in form and 'name="lead"' not in form
    resp = closer.post("/v2/cof/nova", data=dict(DADOS, sem_lead="1"))
    assert resp.status_code == 302 and resp.headers["Location"].endswith("#cof")
    # sem nenhuma das duas escolhas, continua começando pelo lead
    assert closer.post("/v2/cof/nova", data=DADOS).status_code == 400
    assert lead_id


def _png() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 30, 90)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_dados_da_pessoa_em_usuarios(app):
    uid = add_user(app, "bia", pd_role="sdr")
    add_user(app, "outra", pd_role="sdr")
    admin = login(app, "admin")
    modal = admin.get(f"/v2/configuracoes/usuarios/{uid}/editar").get_data(as_text=True)
    for field in ('name="nome"', 'name="email"', 'name="telefone"', "data-photo-editor", "data-photo-input"):
        assert field in modal
    url = f"/v2/configuracoes/usuarios/{uid}/dados"
    admin.post(url, data={"nome": "  Beatriz   Souza ", "email": "Bia@Empresa.com.br", "telefone": "(21) 98765-4321"})
    with app.app_context():
        bia = db.session.get(User, uid)
        assert bia.name == "Beatriz Souza" and bia.email == "bia@empresa.com.br"
        assert db.session.get(V2UserProfile, uid).phone == "21987654321"
    modal = admin.get(f"/v2/configuracoes/usuarios/{uid}/editar").get_data(as_text=True)
    assert 'value="(21) 98765-4321"' in modal
    # e-mail de outra pessoa, telefone inválido e nome vazio não passam
    with app.app_context():
        other = User.query.filter_by(username="outra").one()
        other.email = "outra@empresa.com.br"
        db.session.commit()
    admin.post(url, data={"nome": "Bia", "email": "outra@empresa.com.br", "telefone": ""})
    admin.post(url, data={"nome": "Bia", "email": "", "telefone": "123"})
    admin.post(url, data={"nome": "  ", "email": "", "telefone": ""})
    with app.app_context():
        assert db.session.get(User, uid).name == "Beatriz Souza"
        assert db.session.get(V2UserProfile, uid).phone == "21987654321"
    # telefone apagado
    admin.post(url, data={"nome": "Beatriz Souza", "email": "bia@empresa.com.br", "telefone": ""})
    with app.app_context():
        assert db.session.get(V2UserProfile, uid).phone is None
    # foto: sobe e tira
    admin.post(f"/v2/configuracoes/usuarios/{uid}/foto", data={"foto": _png()})
    assert admin.get(f"/v2/fotos/{uid}").status_code == 200
    assert "Remover" in admin.get(f"/v2/configuracoes/usuarios/{uid}/editar").get_data(as_text=True)
    admin.post(f"/v2/configuracoes/usuarios/{uid}/foto", data={"action": "remover"})
    assert admin.get(f"/v2/fotos/{uid}").status_code == 404
    # só admin mexe
    bia_client = login(app, "bia")
    assert bia_client.post(url, data={"nome": "X"}).status_code in (302, 403)
    with app.app_context():
        assert db.session.get(User, uid).name == "Beatriz Souza"


def test_sessoes_liberadas_por_area(app):
    uid = add_user(app, "bia", pd_role="sdr")
    admin = login(app, "admin")
    modal = admin.get(f"/v2/configuracoes/usuarios/{uid}/editar").get_data(as_text=True)
    assert modal.count('class="v2-sessions-grid"') == modal.count('class="v2-sessions-group"') > 1
    assert "· em Bases de leads" in modal  # Envios fica dentro de Bases de leads


def test_candidatos_do_contrato_com_o_closer(app):
    seed_contrato(app)
    closer = login(app, "closer")
    page = closer.get("/v2/cof/contratos/novo?q=paula").get_data(as_text=True)
    item = page.split('class="v2-cand"')[1].split("</li>")[0]
    assert "Paula Lima Souza" in item and "paula@exemplo.com.br" not in item and "COF em" not in item
    assert "v2-cand-closer" in item
