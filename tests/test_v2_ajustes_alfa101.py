"""2.0.0-alfa.101: duração da reunião lida do link da gravação, campo do link direto e o formato pequeno em cima."""

import struct
import urllib.error

import pytest

from app.models import db
from app.v2 import crm
from app.v2 import duracao_reuniao as dur
from app.v2.models import V2LeadEvent, V2Meeting

from .conftest import login
from .test_v2_ajustes_alfa85 import _setup

DRIVE = "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?usp=sharing"
OUTRO = "https://gravacao.example.com/r.mp4"


def _box(kind, body):
    return struct.pack(">I", len(body) + 8) + kind + body


def _mp4(seconds, *, version=0, moov_first=False, video=300_000):
    """MP4 de mentira: ftyp, o vídeo e o moov (no fim, como as gravações costumam vir, ou no começo)."""
    if version:
        head = b"\1\0\0\0" + struct.pack(">QQIQ", 0, 0, 1000, seconds * 1000)
    else:
        head = b"\0\0\0\0" + struct.pack(">IIII", 0, 0, 1000, seconds * 1000)
    moov = _box(b"moov", _box(b"mvhd", head + b"\0" * 80) + _box(b"trak", b"\0" * 500))
    mdat = struct.pack(">I", 1) + b"mdat" + struct.pack(">Q", video + 16) + b"\0" * video  # tamanho em 64 bits
    return _box(b"ftyp", b"isom" + b"\0" * 12) + (moov + mdat if moov_first else mdat + moov)


@pytest.mark.parametrize("version, first", [(0, False), (1, False), (0, True)])
def test_le_so_o_cabecalho_do_video_no_drive(monkeypatch, version, first):
    video, asked = _mp4(2832, version=version, moov_first=first), []

    def get(url, start=None, size=dur.MAX_PAGE):
        assert url.startswith("https://drive.usercontent.google.com/download?id=1AbCdEfGhIjKlMnOp&")
        asked.append(size)
        return 206, video[start:start + size]

    monkeypatch.setattr(dur, "_get", get)
    assert dur.seconds(DRIVE) == 2832 and sum(asked) < 20_000  # o vídeo não é baixado
    assert dur.seconds("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp") == 2832


def test_outros_sites_e_links_que_nao_da_para_ler(monkeypatch):
    pages = {"www.loom.com": b'{"duration": 1830.4}', "vimeo.com": b'{"duration": 61}',
             "www.youtube.com": b'x"lengthSeconds":"754"x', "drive.usercontent.google.com": b"<html>Entrar</html>"}
    monkeypatch.setattr(dur, "_get", lambda url, *a: (200, pages[dur._host(url)]))
    assert dur.seconds("https://www.loom.com/share/abc") == 1830
    assert dur.seconds("https://vimeo.com/123") == 61
    assert dur.seconds("https://www.youtube.com/watch?v=abc") == 754
    assert dur.seconds(DRIVE) is None  # veio uma página, não o vídeo
    for bad in (b"", b"[]", b'{"duration": null}', b'{"duration": 999999}', b"<html>"):
        pages["www.loom.com"] = bad
        assert dur.seconds("https://www.loom.com/share/abc") is None

    def offline(*_):
        raise urllib.error.URLError("fora do ar")

    monkeypatch.setattr(dur, "_get", offline)
    assert dur.seconds(DRIVE) is None


def test_so_acessa_os_sites_da_lista():
    for bad in ("http://drive.google.com/file/d/1AbCdEfGhIjKlMnOp", "https://drive.google.com.example.com/x", OUTRO,
                "https://drive.google.com@127.0.0.1/x", "https://127.0.0.1/x", "https://drive.google.com:8443/x", ""):
        assert not dur.knows(bad) and dur.seconds(bad) is None
        with pytest.raises(urllib.error.URLError):
            dur._get(bad)
    with pytest.raises(urllib.error.URLError):  # arquivo não compartilhado: o Google manda para o login
        dur._Known().redirect_request(None, None, 302, "", {}, "https://accounts.google.com/v3/signin")


def _scene(app, **values):
    admin, lead, meeting_id = _setup(app)
    with app.app_context():
        meeting = db.session.get(V2Meeting, meeting_id)
        for key, value in dict({"status": "compareceu"}, **values).items():
            setattr(meeting, key, value)
        db.session.commit()
    return admin, lead.id, f"/v2/crm/reunioes/{meeting_id}"


def _saved(app, lead_id):
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead_id).one()
        logs = [e.text for e in V2LeadEvent.query.filter(V2LeadEvent.text.like("Duração da reunião%"))]
        return meeting.record_link, meeting.record_seconds, logs


def test_ao_colar_le_e_ao_salvar_registra(app, monkeypatch):
    monkeypatch.setattr(dur, "seconds", lambda url: 2832 if url == DRIVE else None)
    admin, lead_id, url = _scene(app)
    assert admin.post(f"{url}/duracao", data={"link": DRIVE}).get_json()["segundos"] == 2832
    assert admin.post(f"{url}/duracao", data={"link": OUTRO}).get_json()["navegador"] is True  # quem tenta é a tela
    assert login(app, "sergio").post(f"{url}/duracao", data={"link": DRIVE}).status_code in (302, 403)
    assert _saved(app, lead_id) == (None, None, [])  # colar não grava
    # salvou antes de a tela terminar de ler: o servidor lê
    page = admin.post(f"{url}/gravacao", data={"gravacao": DRIVE, "gravacao_seg": ""}, follow_redirects=True)
    assert "Duração da reunião: 47min12." in page.get_data(as_text=True)
    link, seconds, logs = _saved(app, lead_id)
    assert (link, seconds, len(logs)) == (DRIVE, 2832, 1) and "47min12 (lida da gravação)" in logs[0]
    admin.post(f"{url}/gravacao", data={"gravacao": DRIVE, "gravacao_seg": "0"})  # mesmo link: a duração fica
    assert _saved(app, lead_id) == (link, seconds, logs)
    admin.post(f"{url}/gravacao", data={"gravacao": OUTRO, "gravacao_seg": "600"})  # lida pelo navegador
    assert _saved(app, lead_id)[:2] == (OUTRO, 600)
    admin.post(f"{url}/gravacao", data={"gravacao": OUTRO + "?2", "gravacao_seg": "0", "gravacao_min": "50"})
    assert _saved(app, lead_id)[1] == 3000 and "50min00 (informada)" in _saved(app, lead_id)[2][-1]
    for bad in ({"gravacao_seg": "-5"}, {"gravacao_seg": "999999"}, {"gravacao_seg": "0", "gravacao_min": "x"}):
        admin.post(f"{url}/gravacao", data=dict(bad, gravacao=OUTRO + "?" + str(bad)[-9:-2]))
        # link novo sem duração não herda a do outro: desde a alfa.105 é recusado e fica o que estava
        assert _saved(app, lead_id)[:2] == (OUTRO + "?2", 3000)


def test_status_da_reuniao_tambem_registra(app, monkeypatch):
    monkeypatch.setattr(dur, "seconds", lambda url: 2832)
    admin, lead_id, url = _scene(app, status="agendada")
    page = admin.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
    assert f'data-meet-rec="{url}/duracao"' in page.split('data-held-link hidden>')[1]
    admin.post(f"{url}/resultado", data={"resultado": "compareceu", "gravacao": DRIVE})
    assert _saved(app, lead_id)[:2] == (DRIVE, 2832)


def test_campo_direto_e_formato_pequeno(app):
    admin, lead_id, url = _scene(app)

    def section():
        page = admin.get(f"/v2/crm/leads/{lead_id}?funil=vendas").get_data(as_text=True)
        return page.split('id="agendamento"')[1].split("</details>")[0]

    sec = section()
    assert f"{url}/gravacao" in sec and "Informar a gravação" not in sec  # sem sanfona: ainda dentro da seção
    top = sec.split('class="bp-meet-top"')[1].split("</div>")[0]
    assert crm.MEETING_STATUS["compareceu"] in top and "</svg>Online</span>" in top and "Reunião online" not in sec
    assert "Abrir link da sala" not in sec  # só enquanto a reunião está agendada
    assert top.index("</svg>Online</span>") < top.index(crm.MEETING_STATUS["compareceu"])  # 2.0.0-alfa.184
    with app.app_context():
        meeting = V2Meeting.query.filter_by(lead_id=lead_id).one()
        meeting.mode, meeting.link, meeting.place = "presencial", None, "Escritório Best · 30º andar · sala 5"
        db.session.commit()
    sec = section()
    assert sec.index("Data e hora da reunião") < sec.index("Local da reunião") < sec.index("<small>Closer</small>")  # 2.0.0-alfa.243
    assert "</svg>Presencial</span>" in sec and "<b>Escritório Best</b><span class=\"bp-mwhere\">30º andar · sala 5</span>" in sec and f"{url}/granola" in sec


def test_gravacao_da_ligacao_do_sdr(app):
    admin, lead, _meeting_id = _setup(app)
    url = f"/v2/crm/leads/{lead.id}"

    def section(client):
        page = client.get(f"{url}?funil=vendas").get_data(as_text=True)
        return page.split("<span>Qualificação SDR</span>")[1].split("</details>")[0], page

    admin.post(f"{url}/qualificacao", data={"s2_grav": OUTRO, "s2_grav_seg": "557"})
    sec, page = section(admin)
    assert f'<a href="{OUTRO}" target="_blank"' in sec and "Gravação da ligação do SDR" in sec and "9min17" in sec
    assert 'data-dialog-open="gravacao-sdr"' in sec and "<input" not in sec  # o link se troca na janela
    window = page.split('id="gravacao-sdr"')[1].split("</dialog>")[0]
    assert f'value="{OUTRO}"' in window and 'name="s2_grav_seg"' in window
    # link novo sem a duração lida: não fica a do link antigo; o navegador lê
    admin.post(f"{url}/qualificacao", data={"s2_grav": OUTRO + "?2", "s2_grav_seg": ""})
    sec, _page = section(admin)
    assert "9min17" not in sec and f'data-audio-clock="{OUTRO}?2"' in sec
    admin.post(f"{url}/qualificacao", data={"s2_grav": "", "s2_grav_seg": ""})
    sec, _page = section(admin)  # 2.0.0-alfa.143: sem gravação, nem botão nem aviso
    assert "Informar a gravação" not in sec and "</svg><span>Aguardando" not in sec
    # quem não edita a qualificação vê o link, sem o lápis
    admin.post(f"{url}/qualificacao", data={"s2_grav": OUTRO, "s2_grav_seg": "557"})
    sec, page = section(login(app, "carla"))
    assert "Gravação da ligação do SDR" in sec and "gravacao-sdr" not in page
