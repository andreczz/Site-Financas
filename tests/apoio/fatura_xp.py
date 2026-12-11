"""Fabrica um PDF no mesmo formato da fatura do cartão XP, com dados inventados.

Imita o desenho real: colunas desenhadas separadamente (data, descrição, R$, US$),
cabeçalho e subtotal repetidos em cada página e o arquivo protegido por senha.
"""

import io

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

LINHAS_PADRAO = [
    ("01/06/26", "MP *MERCADOLIVRE - Parcela 5/10", "669,90"),
    ("22/07/26", "PETLOVE SAUD*PETL - Parcela 4/12", "86,37"),
    ("23/09/26", "99*", "17,10"),
    ("25/09/26", "GRUPO MADERO", "85,35"),
    ("30/09/26", "MERCADOLIVRE*MERCADOLIVRE - Parcela 1/3", "933,00"),
    ("06/10/26", "UBER * PENDING", "19,16"),
    ("10/10/26", "PAGAMENTO RECEBIDO", "-1.200,00"),
    ("22/10/26", "APPLE.COM/BILL", "1.042,90"),
]


def fatura_xp(linhas=LINHAS_PADRAO, vencimento="01/11/2026", total="2.853,78", senha="12345",
              por_pagina=5) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    largura, altura = A4

    def cabecalho(primeira):
        y = altura - 50
        if primeira:
            c.setFont("Helvetica-Bold", 11)
            c.drawString(40, y, "Resumo da sua fatura Cartão XP Visa Infinite R$")
            y -= 20
            c.setFont("Helvetica", 9)
            for rotulo, valor in [("Total da fatura anterior", "5.139,09"), ("Valor total devido", total)]:
                c.drawString(40, y, rotulo)
                c.drawRightString(largura - 40, y, valor)
                y -= 14
            c.drawString(40, y, "Fatura fechada em"); c.drawString(200, y, "26/10/2026")
            y -= 20
        c.setFont("Helvetica", 8)
        c.drawString(40, y, "Titular"); c.drawString(150, y, "PESSOA DE TESTE")
        c.drawString(330, y, "Vencimento"); c.drawString(400, y, vencimento)
        y -= 20
        c.setFont("Helvetica-Bold", 8)
        c.drawString(40, y, "Data"); c.drawString(100, y, "Descrição")
        c.drawRightString(largura - 90, y, "R$"); c.drawRightString(largura - 40, y, "US$")
        return y - 14

    y = cabecalho(True)
    c.setFont("Helvetica", 8)
    for i, (data, desc, valor) in enumerate(linhas):
        if i and i % por_pagina == 0:
            c.drawString(40, y, "Subtotal"); c.drawRightString(largura - 90, y, total)
            c.showPage()
            y = cabecalho(False)
            c.setFont("Helvetica", 8)
        c.drawString(40, y, data)
        c.drawString(100, y, desc)
        c.drawRightString(largura - 90, y, valor)
        c.drawRightString(largura - 40, y, "0,00")
        y -= 13
    c.drawString(40, y, "Subtotal"); c.drawRightString(largura - 90, y, total)
    c.drawString(40, y - 40, "+ 55 11 4003-3710 (Capitais e regiões metropolitanas)")
    # Parte do boleto, como no PDF real: a data de vencimento e, logo depois, valores de resumo.
    c.showPage()
    c.setFont("Helvetica", 8)
    c.drawString(40, altura - 50, "Vencimento"); c.drawString(200, altura - 50, vencimento)
    c.drawString(40, altura - 64, "Pagamento total"); c.drawRightString(largura - 40, altura - 64, total)
    c.drawString(40, altura - 78, "Resumo da sua fatura Cartão XP Visa Infinite R$")
    c.drawString(40, altura - 92, "Total da fatura anterior"); c.drawRightString(largura - 40, altura - 92, "5.139,09")
    c.drawString(40, altura - 106, "Pagamento mínimo"); c.drawRightString(largura - 40, altura - 106, "563,42")
    c.save()

    if not senha:
        return buf.getvalue()
    escritor = PdfWriter(clone_from=PdfReader(io.BytesIO(buf.getvalue())))
    escritor.encrypt(senha, algorithm="AES-256")
    saida = io.BytesIO()
    escritor.write(saida)
    return saida.getvalue()
