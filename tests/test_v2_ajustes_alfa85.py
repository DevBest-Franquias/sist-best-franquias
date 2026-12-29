"""2.0.0-alfa.85: no pipeline do SDR a reunião não se conclui, ninguém vê a bolinha da atividade de outro responsável, e
Tempo em cada etapa fica nos Registros, só para o admin."""

from app.models import User, db
from app.v2 import secoes
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa72 import _scheduled
from .test_v2_atividades import _open, add_user


def _focus(client, lead_id, funnel):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil={funnel}").get_data(as_text=True)
    return page, page.split('id="foco"')[1].split('id="registros"')[0]


def _setup(app):
    admin = login(app, "admin")
    lead, closer_id = _scheduled(app, admin)
    sdr_id = add_user(app, "sergio", pd_role="sdr")
    with app.app_context():
        db.session.get(V2Lead, lead.id).sdr_id = sdr_id
        V2Activity.query.filter(V2Activity.lead_id == lead.id, V2Activity.kind.in_(("t1", "confirm"))).update(
            {"owner_id": sdr_id})  # a T1 segue aberta depois da reunião (2.0.0-alfa.135)
        db.session.commit()
        meeting_id = V2Meeting.query.filter_by(lead_id=lead.id).one().id
    return admin, lead, meeting_id


def test_reuniao_sem_concluir_no_pipeline_do_sdr(app):
    admin, lead, meeting_id = _setup(app)
    record = f'data-dialog-open="resultado-{meeting_id}"'
    page, focus = _focus(admin, lead.id, "sdr")  # nem o admin, no pipeline do SDR
    assert record not in page and "bp-chk-none" in focus and "Reunião com" in focus
    page, focus = _focus(admin, lead.id, "vendas")
    assert record in focus
    page, focus = _focus(login(app, "carla"), lead.id, "vendas")
    assert record in focus


def test_sdr_so_conclui_as_atividades_dele(app):
    admin, lead, meeting_id = _setup(app)
    sdr = login(app, "sergio")
    confirm = [a for a in _open(app, lead.id) if a.kind == "confirm"][0]
    done = f"/v2/crm/atividades/{confirm.id}/concluir"
    page, focus = _focus(sdr, lead.id, "sdr")
    # 2.0.0-alfa.147: vê e conclui as dele; a reunião, do closer, nem aparece (o líder e o admin veem todas)
    assert done in focus and "bp-chk-none" not in focus and "Reunião com" not in focus
    assert "Reunião com" in _focus(admin, lead.id, "sdr")[1]
    page, focus = _focus(login(app, "carla"), lead.id, "vendas")
    assert "Reunião com" in focus and done not in page and "Confirmar presença na reunião" not in focus
    assert sdr.post(f"/v2/crm/reunioes/{meeting_id}/resultado", data={"resultado": "compareceu"}).status_code in (302, 403)
    with app.app_context():
        assert db.session.get(V2Meeting, meeting_id).status == "agendada"
        db.session.get(V2Activity, confirm.id).owner_id = db.session.get(V2Lead, lead.id).closer_id
        db.session.commit()
    page, focus = _focus(sdr, lead.id, "sdr")
    assert done not in page and "Confirmar presença na reunião" not in focus
    assert sdr.post(done, data={"resultado": "confirmada"}).status_code in (302, 403)
    with app.app_context():
        assert not db.session.get(V2Activity, confirm.id).done


def test_tempo_em_cada_etapa_so_para_o_admin_nos_registros(app):
    admin, lead, _ = _setup(app)
    page, focus = _focus(admin, lead.id, "sdr")
    assert "Tempo em cada etapa" not in focus and "Tempo em cada etapa" in page.split('id="registros"')[1]
    chips = page.split('class="bp-hchips"')[1].split('class="v2-journey')[0]  # 2.0.0-alfa.130: ao lado dos filtros
    assert chips.index("Movimentações no card") < chips.index("Tempo em cada etapa")
    for who, funnel in (("sergio", "sdr"), ("carla", "vendas")):
        assert "Tempo em cada etapa" not in _focus(login(app, who), lead.id, funnel)[0]
    leader_id = add_user(app, "lider", pd_role="sdr")
    with app.app_context():
        secoes.save_access(db.session.get(User, leader_id), "gestor", [], None)
    assert "Tempo em cada etapa" not in _focus(login(app, "lider"), lead.id, "sdr")[0]


def test_sdr_no_fim_dos_dados(app):
    """2.0.0-alfa.130: nos Dados do potencial franqueado, o SDR vem depois do canal de origem."""
    admin, lead, _ = _setup(app)
    page = _focus(admin, lead.id, "sdr")[0]
    data = page.split("data-sec-view>")[1].split("</dl>")[0]
    names = ["Nome", "Telefone", "E-mail", "Canal de origem", "Base de leads", "SDR"]
    assert [part.split("</dt>")[0] for part in data.split("<dt>")[1:]][:6] == names
    form = page.split("data-sec-form")[1].split("</form>")[0]
    assert form.index('name="origem"') < form.index('name="sdr"')


def test_janela_da_qualificacao_so_com_o_nome(app):
    """2.0.0-alfa.131: abaixo de "Qualificação SDR", só o nome do cliente; e sem o campo da gravação."""
    admin, lead, _ = _setup(app)
    window = _focus(admin, lead.id, "sdr")[0].split('id="qualificacao"')[1].split("</dialog>")[0]
    assert window.count('id="qual-titulo"') == 1 and "respostas. Para agendar" not in window
    assert 'name="s2_grav"' not in window
    assert window.split('id="qual-titulo">Qualificação SDR</h2>')[1].startswith(f'<p class="muted">{lead.name}</p>')


def test_ordem_dos_campos_da_atividade(app):
    """2.0.0-alfa.132: Responsável e Quando na primeira linha, O que fazer embaixo (na ficha e na janela)."""
    admin, lead, _ = _setup(app)
    record = _focus(admin, lead.id, "sdr")[0].split('data-panel="atividade" hidden')[1].split("</form>")[0]
    window = admin.get(f"/v2/crm/atividades/nova?lead={lead.id}").get_data(as_text=True)
    for form in (record, window):
        places = [form.index(f'name="{name}"') for name in ("tipo", "responsavel", "quando", "titulo", "mensagem")]
        assert places == sorted(places)


def test_sem_atividade_propria_no_lead(app):
    """2.0.0-alfa.147: sem atividade dela no lead, a pessoa não vê as dos outros nem o alerta de negócio parado."""
    admin, lead, _meeting = _setup(app)
    with app.app_context():
        V2Activity.query.filter_by(lead_id=lead.id).update({"owner_id": db.session.get(V2Lead, lead.id).closer_id})
        db.session.commit()
    sdr = login(app, "sergio")
    _page, focus = _focus(sdr, lead.id, "sdr")
    assert "Você não tem atividade aberta neste lead" in focus and "bp-fitem" not in focus
    assert "Nenhuma atividade agendada" not in focus
    assert "Sem atividade agendada" not in sdr.get("/v2/crm/funil-prospeccao").get_data(as_text=True)
    assert "bp-fitem" in _focus(admin, lead.id, "sdr")[1]


def test_toda_atividade_tem_responsavel(app):
    """2.0.0-alfa.147: quem agenda fica com a atividade; tirado o SDR, fica com quem tirou, até outro assumir."""
    from sqlalchemy import text

    from app.v2 import atividades as at
    from app.v2 import crm, migrations
    from .test_v2_atividades import _business, _fmt

    admin, lead, _meeting = _setup(app)
    sdr = login(app, "sergio")
    sdr.post("/v2/crm/atividades/nova", data={"lead": lead.id, "tipo": "ligacao", "titulo": "Mandar o material",
                                              "quando": _fmt(_business(2))})
    _page, focus = _focus(sdr, lead.id, "sdr")
    assert "Mandar o material" in focus and "(você)" in focus
    with app.app_context():
        got = db.session.get(V2Lead, lead.id)
        sergio, boss = got.sdr_id, 1
        crm.set_owner(got, "sdr", None, boss)
        mine = {a.kind for a in at.open_of(got) if a.owner_id == boss}
        assert mine >= {"t1", "confirm"} and all(a.owner_id for a in at.open_of(got))
        crm.set_owner(got, "sdr", str(sergio), boss)
        # as da prospecção voltam para o SDR; a avulsa, criada depois da reunião, segue com quem a recebeu
        owners = {a.title if a.kind is None else a.kind: a.owner_id for a in at.open_of(got)}
        assert owners["t1"] == owners["confirm"] == sergio and owners["meeting"] == got.closer_id
        assert owners["Mandar o material"] == boss
        # as antigas, sem ninguém: a migração acerta
        V2Activity.query.filter_by(lead_id=lead.id).update({"owner_id": None})
        db.session.commit()
        with db.engine.begin() as conn:
            migrations._atividades_com_responsavel(conn)
            assert conn.execute(text("SELECT COUNT(*) FROM v2_activity WHERE owner_id IS NULL AND lead_id = :l"),
                                {"l": lead.id}).scalar() == 0
        db.session.expire_all()
        by_kind = {a.kind: a.owner_id for a in at.open_of(got)}
        assert by_kind["confirm"] == sergio and by_kind["meeting"] == got.closer_id
