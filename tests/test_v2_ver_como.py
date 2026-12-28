"""Ver como: o admin vê o sistema como outra pessoa, sem gravar nada (2.0.0-alfa.126)."""
from app import db
from app.models import User
from app.v2.models import V2Lead
from tests.conftest import login
from tests.test_v2 import add_user
from tests.test_v2_play import BOARD, _board, _get, _lead

USERS = "/v2/configuracoes/usuarios"


def _enter(client, user_id):
    return client.post(f"{USERS}/{user_id}/ver-como")


def test_ve_exatamente_o_que_a_pessoa_ve(app):
    sergio, sonia = add_user(app, "sergio", pd_role="sdr"), add_user(app, "sonia", pd_role="sdr")
    _lead(app, sdr=sergio), _lead(app, "Bia Reis", "21987654322", sdr=sonia)
    admin = login(app, "admin")
    assert f'action="{USERS}/{sergio}/ver-como"' in admin.get(USERS).get_data(as_text=True)
    assert "Bia Reis" in _board(admin) and "data-pick-start" in _board(admin)
    assert _enter(admin, sergio).status_code == 302
    page, own = _board(admin), _board(login(app, "sergio"))
    assert "Vendo como <b>Sergio</b>" in page and "Vendo como" not in own
    # 2.0.0-alfa.147: reduzido no rodapé do menu, logo acima do logo, e não mais solto sobre a tela
    side = page.split('id="v2-menu"')[1].split("</aside>")[0]
    assert "/v2/ver-como/sair" in side.split('class="v2-side-scroll"')[1].split('class="v2-brand"')[0]
    assert "Ana Prado" in page and "Bia Reis" not in page and "data-pick-start" not in page
    # o menu e o quadro são iguais aos da pessoa
    for start, end in (('id="v2-menu"', "</aside>"), ('class="v2-board"', "</main>")):
        assert page.split(start)[1].split(end)[0].split("devolver")[0].count("href=") == \
            own.split(start)[1].split(end)[0].count("href=")
    # tela que a pessoa não tem também não abre
    assert admin.get(USERS).status_code == 302
    back = admin.post("/v2/ver-como/sair")
    assert back.headers["Location"].endswith(f"{USERS}#u{sergio}")
    assert "Bia Reis" in _board(admin) and "Vendo como" not in _board(admin)


def test_nada_e_gravado(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    lead = _lead(app, sdr=sergio)
    admin = login(app, "admin")
    _enter(admin, sergio)
    page = admin.post(f"/v2/crm/leads/{lead}/play", follow_redirects=True).get_data(as_text=True)
    assert "só visualização, nada foi alterado" in page and _get(app, lead).sdr_stage == "novo"
    modal = admin.post("/v2/crm/leads/novo", data={"nome": "Nova", "telefone": "21987650000"},
                       headers={"X-Modal-Form": "1"})
    assert "nada foi alterado" in modal.get_json()["errors"][0]
    api = admin.post(f"/v2/crm/leads/{lead}/ligar", headers={"X-Requested-With": "fetch"})
    assert api.status_code == 403 and "nada foi alterado" in api.get_json()["error"]
    assert admin.put("/v2/comissoes/api/arte", json={}).status_code == 403
    admin.post("/conta", data={"action": "name", "name": "Trocado"})
    with app.app_context():
        assert V2Lead.query.count() == 1 and db.session.get(User, sergio).name == "Sergio"


def test_sair_volta_para_a_conta_do_admin(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    admin = login(app, "admin")
    _enter(admin, sergio)
    admin.post("/logout")
    assert admin.get(USERS).status_code == 200


def test_quem_pode(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    chefe, fora = add_user(app, "chefe", admin=True), add_user(app, "fora")
    with app.app_context():
        db.session.get(User, chefe).is_superadmin = True
        db.session.get(User, fora).active = False
        me = User.query.filter_by(username="admin").one()
        me.is_superadmin = False
        admin_id = me.id
        db.session.commit()
    # quem não é admin não entra
    sdr = login(app, "sergio")
    _enter(sdr, admin_id)
    assert "Vendo como" not in _board(sdr)
    # admin comum não vê como admin master, nem como desativado, nem como ele mesmo
    admin = login(app, "admin")
    page = admin.get(USERS).get_data(as_text=True)
    for person in (chefe, fora, admin_id):
        assert f"{USERS}/{person}/ver-como" not in page
        _enter(admin, person)
        assert "Vendo como" not in _board(admin)
    master = login(app, "chefe")
    _enter(master, admin_id)
    assert "Vendo como" in _board(master)
    # dentro da visão de um admin não dá para passar para outra pessoa sem voltar
    _enter(master, sergio)
    assert "Vendo como <b>Sergio</b>" not in _board(master)


def test_acaba_quando_o_admin_perde_o_cracha(app):
    sergio, chefe = add_user(app, "sergio", pd_role="sdr"), add_user(app, "chefe", admin=True)
    client = login(app, "chefe")
    _enter(client, sergio)
    assert "Vendo como" in client.get(BOARD).get_data(as_text=True)
    with app.app_context():
        db.session.get(User, chefe).is_admin = False
        db.session.commit()
    assert "Vendo como" not in client.get(BOARD, follow_redirects=True).get_data(as_text=True)
    assert client.get(USERS).status_code in (302, 403)


def test_quem_ainda_nao_fez_o_primeiro_acesso(app):
    sergio = add_user(app, "sergio", pd_role="sdr")
    with app.app_context():
        db.session.get(User, sergio).must_change_password = True
        db.session.commit()
    admin = login(app, "admin")
    _enter(admin, sergio)
    assert "Vendo como" in _board(admin)
