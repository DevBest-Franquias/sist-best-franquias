"""2.0.0-alfa.164: mensagem padrão de cada atividade, 50 variações por mensagem e envio direto para o WhatsApp."""

import json
import re
from datetime import timedelta
from urllib.parse import unquote

from sqlalchemy import text

from app.goals import now_br
from app.models import db
from app.v2 import atividades as at
from app.v2 import variacoes
from app.v2.migrations import _variacoes_whatsapp
from app.v2.models import V2Activity, V2Lead, V2LeadEvent, V2Meeting, V2Template

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup
from .test_v2_atividades import add_user


def _add(app, lead_id, title="Mandar material", **extra):
    with app.app_context():
        lead = db.session.get(V2Lead, lead_id)
        act = at.create(lead, "whatsapp", title, now_br() + timedelta(hours=1), lead.sdr_id, lead.sdr_id, fit=False, **extra)
        db.session.commit()
        return act.id


def _send(client, lead_id, act_id):
    return client.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id}, headers={"X-Modal-Form": "1"}).get_json()


def test_cinquenta_variacoes_de_cada_mensagem(app):
    with app.app_context():
        for template in at.templates():
            items = json.loads(template.variations_json)
            assert len(items) == len(set(items)) == variacoes.TOTAL, template.title
            for item in items:
                assert sorted(at.template_vars(item)) == sorted(at.template_vars(template.text)), item
                assert "|" not in item and not re.search(r"[\ue000-\ue101]", item)


def test_variacao_nao_quebra_a_frase_nem_o_endereco():
    link = "https://x.com/tudo-certo?a=Posso te ligar"
    for item in variacoes.generate(f"Oi, {{{{primeiro_nome}}}}, tudo bem? Não consigo te ligar agora. Está tudo certo? "
                                   f"Veja como funciona a franquia: {link}", seed=7):
        assert "Não consigo te ligar agora" in item and "Está tudo certo?" in item
        assert "como funciona a franquia" in item and link in item
    curta = variacoes.generate("Contrato enviado", seed=7)
    assert len(curta) == 50 and all("ontrato enviado" in item for item in curta)
    assert variacoes.generate("") == []


def test_envio_direto_com_a_mensagem_da_atividade(app):
    admin, lead, meeting_id = _setup(app)
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert "data-wa-go" in page and "Enviar mensagem</button>" in page
    with app.app_context():
        confirm = V2Activity.query.filter_by(lead_id=lead.id, kind="confirm").one()
        act_id, title = confirm.id, V2Template.query.filter_by(key="t3").one().title
        assert confirm.template_id is None  # vale a mensagem escolhida em Mensagens
    answer = _send(admin, lead.id, act_id)
    message = unquote(answer["whatsapp"].split("?text=")[1])
    assert answer["location"] == f"/v2/crm/leads/{lead.id}" and "/reuniao/" in message and "{{" not in message
    assert lead.name.split()[0] in message
    with app.app_context():
        assert db.session.get(V2Activity, act_id).wait_from is not None
        assert V2LeadEvent.query.filter_by(lead_id=lead.id, text=f"WhatsApp enviado: {title}").count() == 1
    assert "Mensagem registrada" in admin.get(answer["location"]).get_data(as_text=True)  # o aviso vai para a tela
    assert "aguardando resposta" in _send(admin, lead.id, act_id)["errors"][0]


def test_mensagem_propria_padrao_e_sorteio(app):
    admin, lead, _meeting = _setup(app)
    with app.app_context():
        mine, slot = V2Template(title="Própria", text="Texto próprio"), V2Template(title="Da equipe", text="Texto da equipe")
        mine.variations_json, slot.variations_json = json.dumps(["Própria A", "Própria B"]), json.dumps(["Equipe A"])
        db.session.add_all([mine, slot])
        db.session.commit()
        mine_id, slot_id = mine.id, slot.id
    admin.post("/v2/crm/mensagens/atividades", data={"msg_outras": slot_id, "msg_cof": "999999"})
    seen = set()
    for _ in range(12):
        seen.add(_send(admin, lead.id, _add(app, lead.id, template_id=mine_id))["whatsapp"].split("?text=")[1])
    assert seen == {"Pr%C3%B3pria%20A", "Pr%C3%B3pria%20B"}
    assert _send(admin, lead.id, _add(app, lead.id))["whatsapp"].endswith("?text=Equipe%20A")
    with app.app_context():
        row = db.session.get(V2Lead, lead.id)
        names = {title: at.template_for(V2Activity(title=title), row).key for title in (
            "Prazo da COF: verificar liberação para CFE", "Reagendar reunião (No-show closer)",
            "Enviar contrato para assinatura", "Acompanhar assinatura do contrato")}
        assert list(names.values()) == ["t8", "t7", "t9", "t10"]
    # mensagem excluída: volta a que vem pronta
    admin.post(f"/v2/crm/mensagens/{slot_id}/excluir")
    with app.app_context():
        assert at.slot_templates()["outras"].key == "t2"
    add_user(app, "sonia", pd_role="sdr")
    login(app, "sonia").post("/v2/crm/mensagens/atividades", data={"msg_outras": mine_id})
    with app.app_context():
        assert at.slot_templates()["outras"].key == "t2"


def test_nao_sai_mensagem_com_variavel_vazia(app):
    admin, lead, meeting_id = _setup(app)
    with app.app_context():
        db.session.get(V2Meeting, meeting_id).link = None
        template_id = V2Template.query.filter_by(key="t6").one().id
        db.session.commit()
    act_id = _add(app, lead.id, template_id=template_id)
    admin.get(f"/v2/crm/leads/{lead.id}")  # mostra os avisos do agendamento
    assert "o link da reunião online" in _send(admin, lead.id, act_id)["errors"][0]
    with app.app_context():
        assert db.session.get(V2Activity, act_id).wait_from is None
        db.session.get(V2Meeting, meeting_id).link = "https://sala.example.com/1"
        db.session.commit()
    assert "https%3A//sala.example.com/1" in _send(admin, lead.id, act_id)["whatsapp"]


def test_tela_de_mensagens(app):
    admin = login(app, "admin")
    page = admin.get("/v2/crm/mensagens").get_data(as_text=True)
    assert "Mensagem de cada atividade" in page and "Ver as 50 variações" in page
    bad = admin.post("/v2/crm/mensagens/salvar", data={"titulo": "Errada", "texto": "Oi {{nome}}"}, headers={"X-Modal-Form": "1"})
    assert "nome" in bad.get_json()["errors"][0]
    admin.post("/v2/crm/mensagens/salvar", data={"titulo": "Feriado", "texto": "Oi, {{primeiro_nome}}! Voltamos na segunda."})
    with app.app_context():
        row = V2Template.query.filter_by(title="Feriado").one()
        template_id, first = row.id, row.variations_json
        assert len(at.variations(row)) == 50
    # só o título: as variações ficam; texto novo ou "Gerar outras": refaz
    admin.post("/v2/crm/mensagens/salvar", data={"id": template_id, "titulo": "Recesso", "texto": "Oi, {{primeiro_nome}}! Voltamos na segunda."})
    with app.app_context():
        assert db.session.get(V2Template, template_id).variations_json == first
    admin.post(f"/v2/crm/mensagens/{template_id}/variacoes")
    with app.app_context():
        assert db.session.get(V2Template, template_id).variations_json != first
    assert "Voltamos na segunda" in admin.get(f"/v2/crm/mensagens/{template_id}/variacoes").get_data(as_text=True)
    add_user(app, "sonia", pd_role="sdr")
    sdr = login(app, "sonia")
    seen = sdr.get(f"/v2/crm/mensagens/{template_id}/variacoes").get_data(as_text=True)
    assert "Voltamos na segunda" in seen and "Gerar outras" not in seen


def test_migracao_mantem_o_texto_da_equipe(app):
    _admin, lead, _meeting = _setup(app)
    with app.app_context():
        for row in V2Template.query.filter(V2Template.key.in_(["t7", "t8"])):
            db.session.delete(row)
        t3 = V2Template.query.filter_by(key="t3").one()
        t6 = V2Template.query.filter_by(key="t6").one()
        t3.text, t3.variations_json, t6.text = "Texto da equipe", None, t6.text.replace("\n\n{{link_reuniao}}", "")
        confirm = V2Activity.query.filter_by(lead_id=lead.id, kind="confirm").one()
        confirm.template_id, act_id = t3.id, confirm.id
        db.session.flush()
        _variacoes_whatsapp(db.session.connection())
        db.session.commit()
        db.session.expire_all()
        by_key = {t.key: t for t in V2Template.query.all()}
        assert {"t7", "t8"} <= set(by_key) and by_key["t3"].text == "Texto da equipe"
        assert "{{link_reuniao}}" in by_key["t6"].text and all(t.variations_json for t in by_key.values())
        assert db.session.get(V2Activity, act_id).template_id is None
        assert db.session.execute(text("SELECT count(*) FROM v2_template WHERE key = 't7'")).scalar() == 1


def test_ajustes_da_ficha(app):
    admin, lead, meeting_id = _setup(app)
    act_id = _add(app, lead.id, "Tarefa pronta")
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        act.done, act.done_at, act.result_label = True, now_br(), "Feita"
        day = db.session.get(V2Meeting, meeting_id).starts_at
        db.session.commit()
    page = admin.get(f"/v2/crm/leads/{lead.id}").get_data(as_text=True)
    assert f"{day:%d/%m/%Y} ({at.WEEKDAYS_LONG[day.weekday()].lower()}) às {day:%H:%M}" in page
    done = page.split('id="concluidas"')[1].split("</section>")[0]
    assert '<span class="bp-fown">' in done and "bp-fav" in done  # 2.0.0-alfa.180: o responsável embaixo, com a foto
    assert re.search(r"\d\d/\d\d/\d{4} \((segunda|terça|quarta|quinta|sexta|sábado|domingo)\) \d\d:\d\d</small>", done)  # alfa.183
    assert "bp-tcard is-act" in page and 'nxt">Próximo passo</span>' not in page  # saiu na alfa.184
