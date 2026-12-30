"""2.0.0-alfa.135: agendar a reunião não encerra a atividade em que o SDR está; ela só sai com o check."""

from datetime import timedelta

from app.goals import now_br
from app.models import db
from app.v2 import atividades as at
from app.v2.models import V2Activity, V2Lead, V2Meeting

from .conftest import login

from .test_v2_ajustes_alfa85 import _focus
from .test_v2_ajustes_alfa94 import _ready
from .test_v2_atividades import _open
from .test_v2_crm import QUAL

# 2.0.0-alfa.261: as mesmas em toda ligação da prospecção
CALL_RESULTS = ["nao_con", "agendou", "sem_interesse", "ligar_depois", "desligou", "invalido"]


def _t1(app, lead_id):
    with app.app_context():
        return V2Activity.query.filter_by(lead_id=lead_id, kind="t1").one().id


def test_ligacao_continua_aberta_ate_o_check(app):
    admin, lead_id, url, form = _ready(app)
    t1 = _t1(app, lead_id)
    admin.post(f"{url}/reuniao", data={**form, "atividade": t1})
    assert {a.kind for a in _open(app, lead_id)} == {"t1", "meeting", "confirm"}
    done = f"/v2/crm/atividades/{t1}/concluir"
    _page, focus = _focus(admin, lead_id, "sdr")
    assert f'class="bp-chk" href="{done}' in focus and "Ligar</a>" in focus  # o check e o botão Ligar seguem ali
    window = admin.get(done).get_data(as_text=True)
    assert "Reunião agendada com o closer" in window and "Não conectada" in window
    assert "pediu para reagendar" not in window and 'name="closer"' not in window  # não pede a reunião de novo
    admin.post(done, data={**QUAL, "resultado": "agendou", "obs": "Falei com ela"})
    with app.app_context():
        act, lead = db.session.get(V2Activity, t1), db.session.get(V2Lead, lead_id)
        assert act.done and not act.cancelled and act.result == "agendou"
        assert lead.sdr_stage == "reuniao" and V2Meeting.query.filter_by(lead_id=lead_id).count() == 1
    assert {a.kind for a in _open(app, lead_id)} == {"meeting", "confirm"}


def test_nao_conectada_depois_da_reuniao_nao_cria_outra(app):
    admin, lead_id, url, form = _ready(app)
    t1 = _t1(app, lead_id)
    admin.post(f"{url}/reuniao", data=form)
    admin.post(f"/v2/crm/atividades/{t1}/concluir", data={"resultado": "nao_con:ocupado"})
    with app.app_context():
        assert db.session.get(V2Activity, t1).done and db.session.get(V2Lead, lead_id).sdr_stage == "reuniao"
    assert {a.kind for a in _open(app, lead_id)} == {"meeting", "confirm"}


def test_agendar_pelo_check_conclui_a_atividade(app):
    admin, lead_id, _url, form = _ready(app)
    t1 = _t1(app, lead_id)
    admin.post(f"/v2/crm/atividades/{t1}/concluir", data={**form, **QUAL, "resultado": "agendou"})
    with app.app_context():
        assert db.session.get(V2Activity, t1).done and db.session.get(V2Lead, lead_id).sdr_stage == "reuniao"
    assert {a.kind for a in _open(app, lead_id)} == {"meeting", "confirm"}


def test_mensagem_antiga_nao_perde_o_lead_que_volta_para_reagendar(app):
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/etapa", data={"etapa": "retorno"})
    now = now_br()
    with app.app_context():
        act = V2Activity.query.filter_by(lead_id=lead_id, kind="t1").one()
        act.wait_from, act.created_at, act.due_at = now, now, now + timedelta(days=1)
        db.session.commit()
        assert at.loses_without_reply(act, db.session.get(V2Lead, lead_id))
    admin.post(f"{url}/reuniao", data=form)
    with app.app_context():
        V2Activity.query.filter_by(lead_id=lead_id, kind="t1").update({"due_at": now - timedelta(minutes=5)})
        db.session.commit()
    with app.app_context():
        meeting_id = V2Meeting.query.filter_by(lead_id=lead_id).one().id
    admin.post(f"/v2/crm/reunioes/{meeting_id}/cancelar", data={"quem": "lead", "obs": "Viagem"})
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        assert lead.sdr_stage == "reagendar" and at.expire_whatsapp() == 0
        assert db.session.get(V2Lead, lead_id).sdr_stage == "reagendar"


def test_perdido_continua_encerrando_tudo(app):
    admin, lead_id, url, _form = _ready(app)
    admin.post(f"{url}/etapa", data={"etapa": "perdido", "motivo": "Sem interesse no momento"})
    assert _open(app, lead_id) == []


def test_ordem_dos_botoes_da_reuniao(app):
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/reuniao", data=form)
    _page, focus = _focus(admin, lead_id, "sdr")
    focus = focus.split("<b>Reunião com ")[1]
    places = [focus.index(text) for text in ("Aguardando confirmação", "Qualificação SDR", "Link da reunião")]
    assert places == sorted(places) and "Abrir link" not in focus  # status ao lado da data desde a 2.0.0-alfa.169


def test_mesma_pessoa_sdr_e_closer(app):
    """A ligação da cadência (sem tipo t1) é da prospecção, mesmo com o SDR também sendo o closer do lead."""
    admin, lead_id, url, form = _ready(app)
    t1 = _t1(app, lead_id)
    with app.app_context():
        act, lead = db.session.get(V2Activity, t1), db.session.get(V2Lead, lead_id)
        act.kind, act.owner_id, lead.sdr_id = None, form["closer"], form["closer"]
        db.session.commit()
    admin.post(f"{url}/reuniao", data=form)
    with app.app_context():
        found = at.results_for(db.session.get(V2Activity, t1), db.session.get(V2Lead, lead_id))
        assert [r.id for r in found] == CALL_RESULTS


def test_editar_ao_lado_do_botao(app):
    admin, lead_id, _url, _form = _ready(app)
    _page, focus = _focus(admin, lead_id, "sdr")
    actions = focus.split('<div class="bp-fa">')[1].split("</div>")[0]
    assert "Ligar</a>" in actions and "bp-fedit" in actions.split("Ligar</a>")[1]


def test_conectada_com_mais_opcoes(app):
    """2.0.0-alfa.156: desligou no início (nova tentativa) e não desejou seguir (perdido); janela sem quadro e sem título."""
    admin, lead_id, _url, _form = _ready(app)
    t1 = _t1(app, lead_id)
    page = admin.get(f"/v2/crm/atividades/{t1}/concluir").get_data(as_text=True).split("data-modal-body")[1]
    assert "bp-facts" not in page and "<legend class=visually-hidden>" in page and "ou recusou" not in page
    connected = page.split(">Conectada<")[1]
    assert "Atendeu e desligou logo no início" in connected and "Sem interesse</b>" not in connected
    assert "Atendeu, ouviu a proposta e não desejou seguir" in connected
    admin.post(f"/v2/crm/atividades/{t1}/concluir", data={"resultado": "desligou"})
    [t2] = _open(app, lead_id)
    assert t2.kind == "t2"
    with app.app_context():
        assert db.session.get(V2Activity, t1).result_label == "Conectada · atendeu e desligou logo no início"
        count = at.wa_count(db.session.get(V2Lead, lead_id).sdr_id)
    admin.post(f"/v2/crm/atividades/{t2.id}/concluir", data={"resultado": "desligou"})  # na T2: não perde o lead nem conta
    [again] = _open(app, lead_id)
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        assert (again.type, again.kind, lead.sdr_stage, at.wa_count(lead.sdr_id)) == ("ligacao", None, "tentativa", count)
    admin.post(f"/v2/crm/atividades/{again.id}/concluir", data={**QUAL, "resultado": "sem_interesse"})
    with app.app_context():
        assert db.session.get(V2Lead, lead_id).sdr_stage == "perdido"


def test_conectada_com_a_reuniao_marcada_so_registra(app):
    admin, lead_id, url, form = _ready(app)
    t1 = _t1(app, lead_id)
    admin.post(f"{url}/reuniao", data=form)
    page = admin.get(f"/v2/crm/atividades/{t1}/concluir").get_data(as_text=True)
    assert "A reunião já está marcada" not in page and page.split(">Conectada<")[1].count("bp-ropt") == 5
    admin.post(f"/v2/crm/atividades/{t1}/concluir", data={**QUAL, "resultado": "sem_interesse"})
    with app.app_context():
        assert db.session.get(V2Lead, lead_id).sdr_stage == "reuniao"
        assert V2Meeting.query.filter_by(lead_id=lead_id).one().status == "agendada"
    assert {a.kind for a in _open(app, lead_id)} == {"meeting", "confirm"}


def test_presenca_na_atividade_de_confirmar(app):
    """2.0.0-alfa.157: Aguardando confirmação também na atividade do SDR, na ficha e na tela Atividades."""
    admin, lead_id, url, form = _ready(app)
    admin.post(f"{url}/reuniao", data=form)
    _page, focus = _focus(admin, lead_id, "sdr")
    item = focus.split("<b>Confirmar presença na reunião")[1].split("bp-fitem")[0]
    assert "bp-confirm is-aguardando is-sm" in item  # pequeno, ao lado da data (2.0.0-alfa.160)
    assert item.index("Aguardando confirmação") < item.index("bp-fown") < item.index("Enviar mensagem") < item.index("bp-fedit")
    row = admin.get("/v2/crm/atividades?funcao=sdr").get_data(as_text=True).split("<b>Confirmar presença na reunião")[1]
    assert "Aguardando confirmação" in row.split('class="bp-ab"')[1].split("</div>")[0]


def test_concluidas_e_anotacoes_acima_dos_registros(app):
    """2.0.0-alfa.158: as finalizadas de qualquer responsável e as anotações à vista; Registros recolhido."""
    admin, lead_id, url, form = _ready(app)
    page = admin.get(url).get_data(as_text=True)
    assert "Nenhuma atividade concluída ainda." in page and "Nenhuma anotação ainda." in page
    t1 = _t1(app, lead_id)
    admin.post(f"/v2/crm/atividades/{t1}/concluir", data={"resultado": "nao_con:caixa"})
    admin.post(f"{url}/nota", data={"texto": "Prefere falar à tarde"})
    admin.post(f"{url}/reuniao", data=form)
    [meeting] = [a for a in _open(app, lead_id) if a.kind == "meeting"]
    with app.app_context():  # uma cancelada fica só nos Registros
        db.session.get(V2Activity, [a.id for a in _open(app, lead_id) if a.kind == "confirm"][0]).cancelled = True
        db.session.commit()
    page = login(app, "carla").get(f"{url}?funil=vendas").get_data(as_text=True)  # a closer vê a que o SDR fez
    done, rest = page.split('id="concluidas"')[1].split('id="anotacoes"')
    notes, records = rest.split('id="registros"')
    assert "Não conectada · caixa postal" in done and "Confirmar presença" not in done and "Prefere falar" not in done
    assert "Prefere falar à tarde" in notes and '<details class="bp-regs">' in records
    assert "Prefere falar à tarde" in records and "Cancelada" in records and "data-hfilter" in records


def test_cores_do_resultado_da_ligacao(app):
    """2.0.0-alfa.159: Não conectada em vermelho e Conectada em verde, nas opções também."""
    admin, lead_id, _url, _form = _ready(app)
    page = admin.get(f"/v2/crm/atividades/{_t1(app, lead_id)}/concluir").get_data(as_text=True)
    lost, talked = page.split('bp-res-h is-no"')[1].split('bp-res-h is-yes"')
    head = lost.split("</p>")[0]
    assert "<small>Não conseguimos falar com a pessoa</small>" in head
    assert lost.count("bp-ropt is-no") == 4 and "bp-ropt is-yes" not in lost
    assert talked.count("bp-ropt is-yes") == 5 and "bp-ropt is-no" not in talked
