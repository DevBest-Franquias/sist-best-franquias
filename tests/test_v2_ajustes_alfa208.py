"""2.0.0-alfa.208: na atividade Prazo da COF, mensagem e ligação só depois dos 10 dias do envio; ícones de ligar e de
mensagem ao lado do telefone, que registram uma atividade concluída."""

from datetime import datetime, timedelta

from app.models import db, utcnow
from app.v2 import atividades as at
from app.v2.cof_models import V2CofEnvio
from app.v2.models import V2Activity, V2Call, V2CallUser, V2Lead, V2Template

from .conftest import login
from .test_v2_ajustes_alfa195 import _aberta, _enviar
from .test_v2_cof_envio import r2  # noqa: F401 (fixture)
from .test_v2_ligacoes import _notice, _ref, api, cena  # noqa: F401 (fixtures)


def _cena(app):
    closer, lead_id, _act, envio_id = _aberta(app)
    _enviar(closer, envio_id, lead_id)
    with app.app_context():
        V2Activity.query.filter_by(lead_id=lead_id, title="Follow-up").delete()  # a outra do cenário, com o próprio Ligar
        db.session.commit()
        return closer, lead_id, envio_id, V2Activity.query.filter_by(lead_id=lead_id, title=at.COF_NEXT["title"]).one().id


def _botoes(client, lead_id, act_id):
    page = client.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    return f'name="atividade" value="{act_id}"' in page, 'class="btn btn-sm" href="tel:' in page, "Mensagem e ligação liberadas" in page


def test_travada_ate_o_fim_do_prazo(app, r2):  # noqa: F811
    closer, lead_id, envio_id, act_id = _cena(app)
    with app.app_context():
        when = at.cof_hold(db.session.get(V2Activity, act_id), db.session.get(V2Lead, lead_id))
    assert _botoes(closer, lead_id, act_id) == (False, False, True)
    assert when in closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    for client in (closer, login(app, "admin")):  # nem chamando o endereço direto
        page = client.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id}, follow_redirects=True)
        assert at.COF_HELD in page.get_data(as_text=True)
        answer = client.post(f"/v2/crm/leads/{lead_id}/ligar", data={"atividade": act_id})
        assert answer.status_code == 409 and answer.get_json()["error"] == at.COF_HELD
    with app.app_context():
        assert db.session.get(V2Activity, act_id).wait_from is None and V2CallUser.query.count() == 0
        db.session.get(V2CofEnvio, envio_id).mandado_em = utcnow() - timedelta(days=10)
        db.session.commit()
    assert _botoes(closer, lead_id, act_id) == (True, True, False)
    answer = closer.post(f"/v2/crm/leads/{lead_id}/whatsapp", data={"atividade": act_id}, headers={"X-Modal-Form": "1"})
    assert answer.get_json()["whatsapp"].startswith("https://wa.me/")


def test_outras_atividades_do_lead_seguem_livres(app, r2):  # noqa: F811
    _closer, lead_id, _envio, act_id = _cena(app)
    with app.app_context():
        act, lead = db.session.get(V2Activity, act_id), db.session.get(V2Lead, lead_id)
        act.title = "Follow-up"
        assert at.cof_hold(act, lead) == ""


def test_mensagem_mandada_antes_da_hora_volta_para_a_data_certa(app, r2):  # noqa: F811
    closer, lead_id, envio_id, act_id = _cena(app)
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        right = act.due_at
        act.wait_from, act.due_at = datetime.now(), datetime.now() + timedelta(days=2)
        db.session.commit()
    page = closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert "Resposta até" not in page
    with app.app_context():
        act = db.session.get(V2Activity, act_id)
        assert act.wait_from is None and abs(act.due_at - right) <= timedelta(minutes=1)
        assert at.align_cofs() == 0  # já certa
        act.due_at = right + timedelta(days=3)  # adiada à mão: fica
        db.session.commit()
        assert at.align_cofs() == 0
        # depois do prazo, a espera pela resposta é normal
        db.session.get(V2CofEnvio, envio_id).mandado_em = utcnow() - timedelta(days=11)
        act.wait_from = datetime.now()
        db.session.commit()
        assert at.align_cofs() == 0


def test_prazo_nunca_antes_da_hora_do_envio(app):
    with app.app_context():
        due = lambda text: at.cof_due(None, datetime.fromisoformat(text)).isoformat()  # noqa: E731
        assert due("2026-12-29T08:15:00") == "2027-01-08T10:00:00"
        assert due("2026-12-29T14:43:20") == "2027-01-08T14:44:00"
        assert due("2026-12-29T22:00:00") == "2027-01-11T10:00:00"  # terminou depois do expediente de sexta: segunda


def _contatos(lead_id):
    return V2Activity.query.filter_by(lead_id=lead_id, kind=at.CONTACT_KIND).all()


def test_ligar_ao_lado_do_telefone_registra_atividade(app, api, cena):  # noqa: F811
    url, ficha = f"/v2/crm/leads/{cena['lead']}/ligar/contato", f"/v2/crm/leads/{cena['lead']}"
    assert f'data-dial="{url}"' in cena["sdr"].get(ficha).get_data(as_text=True)
    api.errors["POST", "/calls"] = 424
    assert cena["sdr"].post(url).status_code == 409
    with app.app_context():
        assert _contatos(cena["lead"]) == []  # a ligação não saiu: sem registro
    api.errors.clear()
    answer = cena["sdr"].post(url).get_json()
    assert answer["status"] == "chamando" and answer["finish"] is None
    app.test_client().post(cena["hook"], json=_notice(_ref(api)))
    with app.app_context():
        [act] = _contatos(cena["lead"])
        assert (act.done, act.type, act.owner_id, act.done_by, act.result_label) == (
            True, "ligacao", cena["sdr1"], cena["sdr1"], "Ligação feita")
        call = V2Call.query.filter_by(activity_id=act.id).one()
        assert call.status == "encerrada" and call.duration == 269
        lead = db.session.get(V2Lead, cena["lead"])
        assert lead.sdr_stage == "tentativa" and db.session.get(V2Activity, cena["act"]).is_open  # nada mais muda
    page = cena["sdr"].get(ficha).get_data(as_text=True)
    assert "Ligação para o potencial franqueado" in page and "4min29" in page
    cena["outro"].post(url)  # o lead não é dela
    with app.app_context():
        assert len(_contatos(cena["lead"])) == 1 and len(api.sent("POST", "/calls")) == 2


def test_ligar_sem_api4com_so_registra(app, r2):  # noqa: F811
    closer, lead_id, _envio, _act = _cena(app)
    url = f"/v2/crm/leads/{lead_id}/ligar/contato"
    assert f'data-dial-log="{url}"' in closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert closer.post(url).get_json() == {"ok": True}
    with app.app_context():
        assert [a.type for a in _contatos(lead_id)] == ["ligacao"] and V2Call.query.count() == 0


def test_mensagem_ao_lado_do_telefone(app, r2):  # noqa: F811
    closer, lead_id, _envio, act_id = _cena(app)
    with app.app_context():
        for title, text in (("Oi", "Oi, {{primeiro_nome}}!"), ("Sala", "Entre em {{link_reuniao}}")):
            db.session.add(V2Template(key=title, title=title, text=text, variations_json="[]", updated_at=datetime.now()))
        db.session.commit()
        ids = {t.title: t.id for t in V2Template.query}
        first = db.session.get(V2Lead, lead_id).name.split()[0]
    url, head = f"/v2/crm/leads/{lead_id}/mensagem", {"X-Modal-Form": "1"}
    with app.app_context():
        two = db.session.get(V2Template, ids["Oi"])
        two.variations_json = '["Oi, {{primeiro_nome}}!", "Olá, {{primeiro_nome}}!"]'
        db.session.commit()
    page = closer.get(url).get_data(as_text=True)
    assert (f"Oi, {first}!" in page and f'value="{ids["Oi"]}:0"' in page) or (
        f"Olá, {first}!" in page and f'value="{ids["Oi"]}:1"' in page)  # a que aparece é a que sai
    assert "Falta o link da reunião online" in page
    for bad in (ids["Sala"], ""):  # falta dado no lead, ou nada escolhido
        assert "whatsapp" not in (closer.post(url, data={"mensagem": bad}, headers=head).get_json(silent=True) or {})
    with app.app_context():
        assert _contatos(lead_id) == []
    answer = closer.post(url, data={"mensagem": f"{ids['Oi']}:1"}, headers=head).get_json()
    assert answer["whatsapp"].startswith("https://wa.me/55") and "text=Ol%C3%A1" in answer["whatsapp"]
    with app.app_context():
        [act] = _contatos(lead_id)
        assert (act.title, act.type, act.done, act.result_label, act.wait_from) == (
            "WhatsApp: Oi", "whatsapp", True, "Mensagem enviada", None)
        assert db.session.get(V2Activity, act_id).is_open
    assert "WhatsApp: Oi" in closer.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)


def test_whatsapp_segue_travado_na_prospeccao(app, api, cena):  # noqa: F811
    url = f"/v2/crm/leads/{cena['lead']}/mensagem"
    assert url not in cena["sdr"].get(f"/v2/crm/leads/{cena['lead']}").get_data(as_text=True)
    assert "WhatsApp bloqueado nesta etapa" in cena["sdr"].post(url, data={"mensagem": 1}, follow_redirects=True).get_data(as_text=True)
    with app.app_context():
        assert _contatos(cena["lead"]) == []
