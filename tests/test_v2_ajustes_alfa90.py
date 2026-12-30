"""2.0.0-alfa.90: resumo da qualificação (quem ligou, duração e gravação), só closers na reunião e tipo em destaque."""

from datetime import timedelta

from app.goals import now_br
from app.models import User, db
from app.v2 import crm, secoes, telefonia
from app.v2.models import V2Call, V2Lead

from .test_v2 import add_user
from .test_v2_ajustes_alfa85 import _setup


def _qualify(lead_id, user_id, **extra):
    lead = db.session.get(V2Lead, lead_id)
    data = lead.fields()
    data.update({"q_vendas": "Sim", "q_atual": "Corretor", "q_fin": "Não", "q_empreender": "Sim",
                 "q_desafio": "Renda", "qual_at": now_br().strftime("%Y-%m-%dT%H:%M"), "qual_by": user_id, "s2_grav": "", **extra})
    lead.set_fields(data)
    db.session.commit()
    return lead


def _call(ref, lead_id, user_id, minutes, **extra):
    values = {"answered": True, "duration": 269, "status": "encerrada", "record_url": "https://audio.exemplo/segredo",
              **extra}
    at = now_br() - timedelta(minutes=minutes)
    call = V2Call(ref=ref, user_id=user_id, lead_id=lead_id, phone="21999990000", source="bestpipe", started_at=at,
                  created_at=at, **values)
    db.session.add(call)
    db.session.commit()
    return call.id


def _dialog(client, lead_id):
    page = client.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    return page.split('id="qualificacao"')[1].split("</dialog>")[0]


def test_resumo_com_quem_ligou_duracao_e_gravacao(app):
    admin, lead, _meeting = _setup(app)
    lead_id = lead.id
    with app.app_context():
        sergio = User.query.filter_by(username="sergio").one().id
        _qualify(lead_id, 1)
        _call("naoatendida", lead_id, sergio, 1, answered=False, duration=0)
        call_id = _call("atendida", lead_id, sergio, 3)
    html = _dialog(admin, lead_id)
    assert "Ligação feita por" in html and "Sergio" in html and "4min29" in html
    assert f"/v2/crm/ligacoes/{call_id}/gravacao" in html and "audio.exemplo" not in html
    with app.app_context():
        _qualify(lead_id, 1, s2_grav="https://drive.exemplo/ligacao")
    assert "https://drive.exemplo/ligacao" in _dialog(admin, lead_id)


def test_resumo_nao_adivinha_a_ligacao(app):
    admin, lead, _meeting = _setup(app)
    lead_id = lead.id
    with app.app_context():
        saved = _qualify(lead_id, 1)
        _call("antiga", lead_id, 1, 60 * 24 * 3)  # outro dia, sem atividade: não é a da qualificação
        _call("depois", lead_id, 1, -30)
        assert telefonia.of_qualification(saved, set()) is None
        same = _call("daatividade", lead_id, 1, 60 * 24 * 2, activity_id=77)
        assert telefonia.of_qualification(saved, {77}).id == same
    html = _dialog(admin, lead_id)
    assert "Qualificação feita por" in html and "Sem gravação" in html


def test_reuniao_so_com_quem_e_closer(app):
    _admin, _lead, _meeting = _setup(app)
    add_user(app, "naocloser", pd_role="sdr")
    with app.app_context():
        assert [u.username for u in crm.closers_only()] == ["carla"]
        secoes.save_access(User.query.filter_by(username="carla").one(), "sdr", [], None)
        assert crm.closers_only() == [] and crm.closer_choices()  # os filtros e as metas seguem com todos


def test_tipo_da_reuniao_em_destaque(app):
    admin, lead, _meeting = _setup(app)
    lead_id = lead.id
    page = admin.get(f"/v2/crm/leads/{lead_id}").get_data(as_text=True)
    box = page.split('id="agendamento"')[1].split("</details>")[0]
    assert "bp-meet-mode is-online" in box and "</svg>Online</span>" in box  # 2.0.0-alfa.101: pequeno, em cima
    assert "badge-warning" not in box and "Só o closer da reunião" not in box
