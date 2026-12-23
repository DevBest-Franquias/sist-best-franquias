"""2.0.0-alfa.108: duração das gravações do Teams, que ficam no SharePoint."""

import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.test_v2_ajustes_alfa101 import _mp4, _saved, _scene, dur

SHARE = "https://contoso-my.sharepoint.com/:v:/g/personal/ana_contoso_com/EaBcD123?e=xYz9"
SHARE_NAV = SHARE.replace("?e=", "?nav=" + "eyJyZWZlcnJhbEluZm8i" * 20 + "%3D%3D&e=")
STREAM = ("https://contoso-my.sharepoint.com/personal/ana_contoso_com/_layouts/15/stream.aspx?id=%2Fpersonal%2Fana_contoso_com"
          "%2FDocuments%2FRecordings%2FReuni%C3%A3o%20com%20Carla.mp4&referrer=StreamWebApp%2EWeb&nav=" + "eyJyZWZl" * 60)


def test_enderecos_do_sharepoint():
    assert dur.clean(SHARE_NAV) == dur.clean(SHARE) == SHARE
    assert len(STREAM) > 500 > len(dur.clean(STREAM)) and "stream.aspx?id=%2Fpersonal" in dur.clean(STREAM)
    assert dur.clean(dur.clean(STREAM)) == dur.clean(STREAM)
    assert dur.browser_video(SHARE_NAV) == SHARE + "&download=1"
    assert dur.browser_video(STREAM) == (
        "https://contoso-my.sharepoint.com/personal/ana_contoso_com/_layouts/15/download.aspx?SourceUrl=%2Fpersonal"
        "%2Fana_contoso_com%2FDocuments%2FRecordings%2FReuni%C3%A3o+com+Carla.mp4")
    for other in ("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?x=1", "https://contoso.sharepoint.com/sites/x?a=1", ""):
        assert dur.clean(other) == other and dur.browser_video(other) == ""


def test_so_o_sharepoint_de_verdade():
    for bad in ("https://sharepoint.com.example.com/:v:/g/x", "https://a.b.sharepoint.com/:v:/g/x", "https://sharepoint.com/:v:/x",
                "http://contoso.sharepoint.com/:v:/g/x", "https://contoso.sharepoint.com@127.0.0.1/:v:/g/x",
                "https://contoso.sharepoint.com:8443/:v:/g/x"):
        assert not dur.knows(bad) and dur.browser_video(bad) == "" and dur.seconds(bad) is None
    with pytest.raises(urllib.error.URLError):  # link só para quem é da empresa: a Microsoft manda para o login
        dur._Known().redirect_request(None, None, 302, "", {}, "https://login.microsoftonline.com/common")


@pytest.mark.parametrize("ranges", [True, False])
def test_link_aberto_libera_o_video_por_cookie(monkeypatch, ranges):
    """O link redireciona para o arquivo e só entrega com o cookie; o vídeo não é baixado inteiro."""
    video, sent = _mp4(2832, moov_first=not ranges), []

    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/:v:/"):
                self.send_response(302)
                self.send_header("Set-Cookie", "FedAuth=ok; path=/")
                self.send_header("Location", "/arquivo")
                self.end_headers()
            elif "FedAuth=ok" not in (self.headers.get("Cookie") or ""):
                self.send_error(403)
            else:
                first, last = (int(n) for n in self.headers["Range"][6:].split("-"))
                body = video[first:last + 1] if ranges else video[:4096]
                sent.append(len(body))
                self.send_response(206 if ranges else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(dur, "_allowed", lambda url: True)
        monkeypatch.setattr(dur, "browser_video", lambda url: f"http://127.0.0.1:{server.server_port}/:v:/g/x?download=1")
        assert dur.seconds(SHARE) == 2832 and sum(sent) < 20_000
    finally:
        server.shutdown()
        server.server_close()


def test_na_ficha(app, monkeypatch):
    monkeypatch.setattr(dur, "seconds", lambda url: None)  # só quem é da empresa abre
    admin, lead_id, url = _scene(app)
    answer = admin.post(f"{url}/duracao", data={"link": STREAM}).get_json()
    assert answer["navegador"] is True and answer["video"] == dur.browser_video(STREAM) and "conta Microsoft" in answer["aviso"]
    admin.post(f"{url}/gravacao", data={"gravacao": STREAM, "gravacao_seg": "2832"})  # lida pelo navegador
    link, seconds, logs = _saved(app, lead_id)
    assert (link, seconds, len(logs)) == (dur.clean(STREAM), 2832, 1)
    admin.post(f"{url}/gravacao", data={"gravacao": STREAM, "gravacao_seg": "0"})  # o mesmo link, copiado de novo
    assert _saved(app, lead_id) == (link, seconds, logs)
