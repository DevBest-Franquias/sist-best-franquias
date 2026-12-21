"""Gerador do PDF da COF (app/v2/cof_pdf.py): confere o modelo e preenche como o envio-cof fazia."""

import io

import pytest
from pypdf import PdfReader
from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.v2 import cof_pdf

DADOS = cof_pdf.DadosCof(
    nome_completo="Maria Aparecida dos Santos Ferreira Gonçalves", cpf="529.982.247-25",
    email="maria.aparecida.goncalves@exemplo.com.br", data="21 de dezembro de 2026", id_cof="ABCD2345EFGH")


def modelo(campos=True, nome="candidato_cof") -> bytes:
    """Duas páginas: os campos do candidato, um campo que o sistema não preenche, uma caixa marcada e uma cópia
    estreita do nome na segunda página."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    for pagina in range(2):
        c.setFont("Helvetica", 10)
        c.drawString(60, h - 120, f"Texto fixo do modelo, página {pagina + 1}.")
        f = c.acroForm
        if campos and pagina == 0:
            f.textfield(name=nome, x=130, y=h - 160, width=300, height=20, fontName="Helvetica-Bold", fontSize=11,
                        borderWidth=0, fillColor=None, textColor=black)
            f.textfield(name="cpf_cof", x=130, y=h - 196, width=120, height=18, fontName="Helvetica", fontSize=10,
                        borderWidth=0, fillColor=None, textColor=black)
            f.textfield(name="email_cof", x=130, y=h - 232, width=160, height=18, fontName="Helvetica", fontSize=0,
                        borderWidth=0, fillColor=None, textColor=black)
            f.textfield(name="data_cof", x=130, y=h - 268, width=200, height=18, fontName="Helvetica", fontSize=10,
                        borderWidth=1, borderColor=Color(0.4, 0, 0.6), fillColor=Color(0.95, 0.93, 1),
                        textColor=Color(0.3, 0, 0.55))
            f.textfield(name="outro_campo", x=60, y=h - 330, width=200, height=18, fontName="Helvetica", fontSize=10,
                        value="Valor que vem no modelo", borderWidth=0, fillColor=None)
            f.checkbox(name="aceite", x=60, y=h - 370, size=14, checked=True, buttonStyle="check")
        elif campos:
            f.textfield(name=f"{nome}#1", x=130, y=h - 160, width=80, height=20, fontName="Helvetica-Bold",
                        fontSize=11, borderWidth=0, fillColor=None)
            f.textfield(name="id_cof", x=w - 200, y=40, width=140, height=14, fontName="Helvetica", fontSize=8,
                        borderWidth=0, fillColor=None)
        c.showPage()
    c.save()
    return buf.getvalue()


def test_validar_modelo():
    assert cof_pdf.validar_modelo(modelo()) == (2, ["candidato_cof", "cpf_cof", "email_cof", "data_cof", "id_cof"])
    assert cof_pdf.validar_modelo(modelo(nome="nome_completo"))[1][0] == "nome_completo"  # nome antigo do campo

    with pytest.raises(cof_pdf.ModeloInvalido, match="nenhum campo"):
        cof_pdf.validar_modelo(modelo(campos=False))
    with pytest.raises(cof_pdf.ModeloInvalido, match="não é um PDF"):
        cof_pdf.validar_modelo(b"texto qualquer")
    with pytest.raises(cof_pdf.ModeloInvalido, match="vazio"):
        cof_pdf.validar_modelo(b"")
    with pytest.raises(cof_pdf.ModeloInvalido, match="corrompido"):
        cof_pdf.validar_modelo(b"%PDF-1.7\nlixo")


def test_gerar_cof_preenche_e_achata():
    pdf = cof_pdf.gerar_cof(modelo(), DADOS)
    leitor = PdfReader(io.BytesIO(pdf))
    assert "/AcroForm" not in leitor.trailer["/Root"]
    assert all(not p.get("/Annots") for p in leitor.pages)

    p1, p2 = (p.extract_text() for p in leitor.pages)
    for valor in (DADOS.nome_completo, DADOS.cpf, DADOS.email, DADOS.data):
        assert valor in p1
    assert "Valor que vem no modelo" in p1  # campo que o sistema não preenche continua visível
    assert "Texto fixo do modelo, página 1." in p1
    # ID no rodapé de todas as páginas e no campo id_cof
    assert "ID da COF: ABCD2345EFGH" in p1
    assert p2.count("ABCD2345EFGH") == 2
    assert "Maria Aparecida" in p2  # cópia do campo (candidato_cof#1) recebe o mesmo valor


def test_texto_que_nao_cabe_diminui():
    pdf = cof_pdf.gerar_cof(modelo(), DADOS)
    tamanhos = []
    for pagina in PdfReader(io.BytesIO(pdf)).pages:
        vistos = {}
        pagina.extract_text(visitor_text=lambda texto, cm, tm, fonte, tamanho: texto.strip() and vistos.setdefault(
            texto.strip(), tamanho * tm[0]))
        tamanhos.append(vistos)
    assert tamanhos[0][DADOS.nome_completo] == 11
    assert tamanhos[0][DADOS.cpf] == 10
    assert tamanhos[0][DADOS.email] == 7  # tamanho automático: o maior que cabe
    assert tamanhos[1][DADOS.nome_completo] == 6  # campo estreito da página 2: diminui até o mínimo


def test_id_e_texto_compativel():
    ids = {cof_pdf.gerar_id_cof() for _ in range(50)}
    assert len(ids) == 50
    assert all(len(i) == 12 and set(i) <= set(cof_pdf.ALFABETO_ID) for i in ids)
    assert cof_pdf.nome_base(" CPF_cof.1 ") == "cpf_cof"
    assert cof_pdf.nome_base("candidato_cof#0") == "candidato_cof"
    assert cof_pdf.texto_compativel("Gonçalves ă日") == "Gonçalves a"
