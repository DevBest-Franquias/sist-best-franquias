"""2.0.0-alfa.74: Reunião realizada é o ganho do SDR (só pelo closer), ficha do lead sem troca de funil e sem a linha
de baixo do nome, qualificação só para ler até clicar em Editar, reunião com a foto do closer e o botão da sala, sem COF
no funil do SDR e Gestão à Vista vira Liderança."""

from sqlalchemy import text

from app.models import db
from app.v2 import crm
from app.v2.migrations import _reuniao_realizada
from app.v2.models import V2Lead, V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled
from .test_v2_crm import _past


def _meeting(app, lead_id) -> V2Meeting:
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead_id).one()
        db.session.expunge(meeting)
        return meeting


def _stage(app, lead_id) -> str:
    with app.app_context():
        return db.session.get(V2Lead, lead_id).sdr_stage


def test_reuniao_realizada_e_o_ganho_do_sdr(app):
    admin = login(app, "admin")
    lead, closer_id = _scheduled(app, admin)
    url = f"/v2/crm/leads/{lead.id}"
    board = admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    # a coluna nova fica entre Reunião agendada e Perdido e é ela que leva a marca de ganho
    assert board.index('id="etapa-reuniao"') < board.index('id="etapa-realizada"') < board.index('id="etapa-perdido"')
    head = board.split('id="etapa-realizada"')[0].rsplit("<section", 1)[1] + board.split('id="etapa-realizada"')[1][:400]
    assert "is-win" in head and "<small>ganho</small>" in head
    assert "<small>ganho</small>" not in board.split('id="etapa-reuniao"')[1].split("</header>")[0]
    # agendar não é ganho: nem no registro, nem em mover à mão para Reunião realizada
    assert "Ganho do SDR" not in admin.get(url).get_data(as_text=True)
    admin.post(f"{url}/etapa", data={"etapa": "realizada"})
    assert _stage(app, lead.id) == "reuniao"
    # o closer registra o comparecimento: o lead vai para Reunião realizada, com a marca de ganho no registro
    meeting = _meeting(app, lead.id)
    _past(app, meeting.id)
    closer = login(app, "carla")
    closer.post(f"/v2/crm/reunioes/{meeting.id}/resultado", data={"resultado": "compareceu",
                                                                 "gravacao": "https://gravacao.example.com/r", "gravacao_min": "45"})
    assert _stage(app, lead.id) == "realizada"
    assert "Ganho do SDR" in admin.get(f"{url}?funil=sdr").get_data(as_text=True)
    with app.app_context():
        assert crm.sdr_targets(db.session.get(V2Lead, lead.id)) == []
    admin.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": crm.SDR_LOST[0]})
    assert _stage(app, lead.id) == "realizada"
    board = admin.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert lead.name in board.split('id="etapa-realizada"')[1].split("</section>")[0]


def test_no_show_nao_e_ganho(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    meeting = _meeting(app, lead.id)
    _past(app, meeting.id)
    login(app, "carla").post(f"/v2/crm/reunioes/{meeting.id}/resultado", data={"resultado": "noshow_lead"})
    assert _stage(app, lead.id) == "reagendar"


def test_migracao_leva_reunioes_com_comparecimento_para_realizada(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)

    def migrate():
        with app.app_context(), db.engine.begin() as conn:
            _reuniao_realizada(conn)
            return conn.execute(text("SELECT sdr_stage FROM v2_lead WHERE id = :i"), {"i": lead.id}).scalar()

    assert migrate() == "reuniao"  # reunião ainda sem resultado: fica
    with app.app_context():
        V2Meeting.query.filter_by(lead_id=lead.id).one().status = "compareceu"
        db.session.commit()
    assert migrate() == "realizada"


def test_ficha_do_lead_ajustes(app):
    admin = login(app, "admin")
    lead, _ = _scheduled(app, admin)
    page = admin.get(f"/v2/crm/leads/{lead.id}?funil=sdr").get_data(as_text=True)
    head = page.split('<header class="bp-dh">')[1].split("bp-steprow")[0]
    # sem a troca de funil e sem a linha "Lead # · categoria · origem · desde"
    assert "bp-seg" not in head and "Ver no funil" not in head and "Lead #" not in head and "desde" not in head
    # o # do lead fica no registro "Lead criado"
    assert f"Lead criado · #{lead.id}" in page
    # reunião: sem o texto de regra, com a foto do closer e o botão da sala em nova aba
    meet = page.split('class="bp-meet ')[1].split("</details>")[0]
    assert "Até o horário" not in meet and "bp-meet-av" in meet
    # 2.0.0-alfa.243: a sala abre pelo botão, entre a data e o closer; o formato, em cima, é só o texto
    assert 'class="btn btn-sm" href="https://meet.example.com/x" target="_blank"' in meet and "</svg>Online</span>" in meet
    assert meet.index("Data e hora da reunião") < meet.index("Abrir link da sala") < meet.index("<small>Closer</small>")
    # qualificação: "Ver qualificação" abre a leitura; o formulário só com Editar
    assert 'data-qual-mode="ver">' in page and "data-qual-view" in page and "data-qual-edit" in page
    assert "data-qual-form" in page
    # COF não aparece no funil do SDR
    assert 'id="cof"' not in page
    with app.app_context():
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, kind="criado").count() == 1


def test_gestao_a_vista_vira_lideranca(app):
    admin = login(app, "admin")
    page = admin.get("/v2/", follow_redirects=True).get_data(as_text=True)
    assert ">Liderança<" in page and ">Gestão à Vista<" not in page
