from datetime import date

from app.goals import goal_candidates
from app.models import PipedriveUser, SalesGoal, User, db

from .conftest import login
from .test_pipedrive import post, v1_activity, webhook_env  # noqa: F401


def test_roles_hide_non_sdrs(app, client):
    hook = app.test_client()
    post(hook, v1_activity(1, user_id=7))
    post(hook, v1_activity(2, user_id=8))
    post(hook, v1_activity(3, user_id=9))
    with app.app_context():
        for pid, name in [(7, "Ana SDR"), (8, "Filipe"), (9, "Carla Closer")]:
            db.session.get(PipedriveUser, pid).name = name
        db.session.commit()
    page = client.get("/usuarios").get_data(as_text=True)
    assert "Pessoas do Pipedrive" in page and "Não definido (conta como SDR)" in page
    login(app, "comum").post("/usuarios/pipedrive/8/papel", data={"papel": "desligado"})  # só admin
    with app.app_context():
        assert db.session.get(PipedriveUser, 8).role is None
    client.post("/usuarios/pipedrive/8/papel", data={"papel": "desligado"})
    client.post("/usuarios/pipedrive/9/papel", data={"papel": "closer"})
    with app.app_context():
        assert [u.name for u in goal_candidates()] == ["Ana SDR"]
    client.get("/usuarios")  # consome os avisos
    metas = client.get("/metas").get_data(as_text=True)
    assert "Ana SDR" in metas and "Filipe" not in metas and "Carla Closer" not in metas
    calls = client.get("/ligacoes?periodo=90").get_data(as_text=True)
    filter_menu = calls.split('class="multiselect-menu"')[1].split("</div>")[0]
    assert "Ana SDR" in filter_menu and "Filipe" not in filter_menu
    # desligado com meta no mês continua aparecendo naquele mês
    with app.app_context():
        db.session.add(SalesGoal(owner_id=8, month=date.today().replace(day=1), meetings=5))
        db.session.commit()
    assert "Filipe" in client.get("/metas").get_data(as_text=True)
    client.post("/usuarios/pipedrive/8/papel", data={"papel": "talvez"})
    with app.app_context():
        assert db.session.get(PipedriveUser, 8).role is None


def test_deactivate_user_keeps_history(app, client):
    with app.app_context():
        user_id = User.query.filter_by(username="comum").one().id
    client.post(f"/usuarios/{user_id}/status")
    with app.app_context():
        assert db.session.get(User, user_id).active is False
    response = app.test_client().post("/login", data={"username": "comum", "password": "senha123"})
    assert response.status_code == 403
