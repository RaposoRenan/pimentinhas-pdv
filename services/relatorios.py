"""
Serviço de relatórios logísticos para o Pimentinhas PDV.
Usa apenas openpyxl (pure-Python) — sem pandas — para evitar
problemas de política de execução de DLL no Windows.

Funções públicas:
  gerar_relatorio(db, data_inicio, data_fim) -> dict   # dados JSON para exibição
  exportar_excel(db, data_inicio, data_fim) -> bytes   # arquivo .xlsx em memória
"""

import io
from collections import defaultdict
from datetime import date, datetime, time

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from models import Categoria, ItemCardapio, ItemPedido, Mesa, Pagamento, Pedido


# ── Extração ──────────────────────────────────────────────────────────────────

def _extrair_raw(db: Session, data_inicio: date, data_fim: date) -> tuple[list[dict], list[dict]]:
    """
    Retorna duas listas de dicts:
      rows_itens     — um registro por item-pedido
      rows_pagamentos — um registro por pagamento
    """
    inicio_dt = datetime.combine(data_inicio, time.min)
    fim_dt = datetime.combine(data_fim, time.max)

    raw_itens = (
        db.query(
            Pedido.id.label("pedido_id"),
            Pedido.criado_em.label("criado_em"),
            Pedido.status.label("status_pedido"),
            ItemPedido.quantidade.label("quantidade"),
            ItemPedido.preco_unitario.label("preco_unitario"),
            ItemCardapio.nome.label("item_nome"),
            Categoria.nome.label("categoria_nome"),
            Mesa.numero.label("mesa_numero"),
        )
        .join(ItemPedido, ItemPedido.pedido_id == Pedido.id)
        .join(ItemCardapio, ItemCardapio.id == ItemPedido.item_id)
        .join(Categoria, Categoria.id == ItemCardapio.categoria_id)
        .join(Mesa, Mesa.id == Pedido.mesa_id)
        .filter(Pedido.criado_em >= inicio_dt, Pedido.criado_em <= fim_dt)
        .filter(Pedido.status != "cancelado")
        .all()
    )

    raw_pag = (
        db.query(
            Pagamento.id.label("pagamento_id"),
            Pagamento.valor_total.label("valor_total"),
            Pagamento.forma.label("forma"),
            Pagamento.troco.label("troco"),
            Pagamento.pago_em.label("pago_em"),
            Mesa.numero.label("mesa_numero"),
        )
        .join(Mesa, Mesa.id == Pagamento.mesa_id)
        .filter(Pagamento.pago_em >= inicio_dt, Pagamento.pago_em <= fim_dt)
        .all()
    )

    itens = [
        {
            "pedido_id": r.pedido_id,
            "criado_em": r.criado_em,
            "status_pedido": r.status_pedido,
            "quantidade": r.quantidade,
            "preco_unitario": float(r.preco_unitario),
            "item_nome": r.item_nome,
            "categoria_nome": r.categoria_nome,
            "mesa_numero": r.mesa_numero,
            "subtotal": r.quantidade * float(r.preco_unitario),
            "hora": r.criado_em.hour if r.criado_em else 0,
        }
        for r in raw_itens
    ]

    pagamentos = [
        {
            "pagamento_id": r.pagamento_id,
            "valor_total": float(r.valor_total),
            "forma": r.forma,
            "troco": float(r.troco or 0),
            "pago_em": r.pago_em,
            "mesa_numero": r.mesa_numero,
        }
        for r in raw_pag
    ]

    return itens, pagamentos


# ── Agregações ────────────────────────────────────────────────────────────────

def _agregar_dados(itens: list[dict], pagamentos: list[dict]) -> dict:
    """Compila todos os dados agregados."""

    # ── KPIs ─────────────────────────────────────────────────────────────────
    pedidos_ids = {r["pedido_id"] for r in itens}
    receita_total = sum(p["valor_total"] for p in pagamentos)
    total_pedidos = len(pedidos_ids)
    ticket_medio = receita_total / total_pedidos if total_pedidos else 0.0
    itens_vendidos = sum(r["quantidade"] for r in itens)

    kpis = {
        "total_pedidos": total_pedidos,
        "receita_total": round(receita_total, 2),
        "ticket_medio": round(ticket_medio, 2),
        "itens_vendidos": itens_vendidos,
    }

    # ── Consumo por categoria ─────────────────────────────────────────────────
    cat_qtd: dict[str, int] = defaultdict(int)
    cat_rec: dict[str, float] = defaultdict(float)
    for r in itens:
        cat_qtd[r["categoria_nome"]] += r["quantidade"]
        cat_rec[r["categoria_nome"]] += r["subtotal"]

    por_categoria = sorted(
        [
            {"categoria": cat, "quantidade": cat_qtd[cat], "receita": round(cat_rec[cat], 2)}
            for cat in cat_qtd
        ],
        key=lambda x: x["receita"],
        reverse=True,
    )

    # ── Ranking de itens ──────────────────────────────────────────────────────
    item_qtd: dict[tuple, int] = defaultdict(int)
    item_rec: dict[tuple, float] = defaultdict(float)
    for r in itens:
        key = (r["item_nome"], r["categoria_nome"])
        item_qtd[key] += r["quantidade"]
        item_rec[key] += r["subtotal"]

    ranking_itens = sorted(
        [
            {
                "item_nome": k[0],
                "categoria_nome": k[1],
                "quantidade": item_qtd[k],
                "receita": round(item_rec[k], 2),
            }
            for k in item_qtd
        ],
        key=lambda x: x["quantidade"],
        reverse=True,
    )[:50]

    # ── Horários de pico ──────────────────────────────────────────────────────
    hora_pedidos: dict[int, set] = defaultdict(set)
    hora_itens: dict[int, int] = defaultdict(int)
    for r in itens:
        hora_pedidos[r["hora"]].add(r["pedido_id"])
        hora_itens[r["hora"]] += r["quantidade"]

    horarios_pico = sorted(
        [
            {"hora": h, "pedidos": len(hora_pedidos[h]), "itens": hora_itens[h]}
            for h in hora_pedidos
        ],
        key=lambda x: x["hora"],
    )

    # ── Consumo por mesa ──────────────────────────────────────────────────────
    mesa_pedidos: dict[int, set] = defaultdict(set)
    mesa_itens: dict[int, int] = defaultdict(int)
    mesa_rec: dict[int, float] = defaultdict(float)
    for r in itens:
        mesa_pedidos[r["mesa_numero"]].add(r["pedido_id"])
        mesa_itens[r["mesa_numero"]] += r["quantidade"]
        mesa_rec[r["mesa_numero"]] += r["subtotal"]

    por_mesa = sorted(
        [
            {
                "mesa": m,
                "pedidos": len(mesa_pedidos[m]),
                "itens": mesa_itens[m],
                "receita": round(mesa_rec[m], 2),
            }
            for m in mesa_pedidos
        ],
        key=lambda x: x["receita"],
        reverse=True,
    )

    # ── Formas de pagamento ───────────────────────────────────────────────────
    forma_qtd: dict[str, int] = defaultdict(int)
    forma_total: dict[str, float] = defaultdict(float)
    for p in pagamentos:
        forma_qtd[p["forma"]] += 1
        forma_total[p["forma"]] += p["valor_total"]

    formas_pagamento = sorted(
        [
            {"forma": f, "quantidade": forma_qtd[f], "total": round(forma_total[f], 2)}
            for f in forma_qtd
        ],
        key=lambda x: x["total"],
        reverse=True,
    )

    # ── Detalhamento completo ─────────────────────────────────────────────────
    detalhamento = [
        {
            "pedido_id": r["pedido_id"],
            "criado_em": r["criado_em"].strftime("%d/%m/%Y %H:%M") if r["criado_em"] else "",
            "mesa_numero": r["mesa_numero"],
            "categoria_nome": r["categoria_nome"],
            "item_nome": r["item_nome"],
            "quantidade": r["quantidade"],
            "preco_unitario": round(r["preco_unitario"], 2),
            "subtotal": round(r["subtotal"], 2),
            "status_pedido": r["status_pedido"],
        }
        for r in itens
    ]

    return {
        "kpis": kpis,
        "por_categoria": por_categoria,
        "ranking_itens": ranking_itens,
        "horarios_pico": horarios_pico,
        "por_mesa": por_mesa,
        "formas_pagamento": formas_pagamento,
        "detalhamento": detalhamento,
    }


# ── Excel ─────────────────────────────────────────────────────────────────────

_VERMELHO = "C0392B"
_BRANCO = "FFFFFF"
_CINZA_CLARO = "FDECEA"


def _cab_style(ws, row: int, n_cols: int):
    fill = PatternFill("solid", fgColor=_VERMELHO)
    font = Font(bold=True, color=_BRANCO, size=11)
    borda = Side(style="thin", color=_BRANCO)
    border = Border(left=borda, right=borda, top=borda, bottom=borda)
    for col in range(1, n_cols + 1):
        c = ws.cell(row=row, column=col)
        c.fill = fill
        c.font = font
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border


def _auto_largura(ws):
    for col in ws.columns:
        letra = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=8)
        ws.column_dimensions[letra].width = min(max_len + 4, 50)


def _escrever_tabela(ws, cabecalhos: list[str], linhas: list[list], start_row: int = 1) -> int:
    """Escreve cabeçalho + linhas numa planilha. Retorna próxima linha livre."""
    for col_idx, cab in enumerate(cabecalhos, start=1):
        ws.cell(row=start_row, column=col_idx, value=cab)
    _cab_style(ws, start_row, len(cabecalhos))

    alt_fill = PatternFill("solid", fgColor=_CINZA_CLARO)
    for row_idx, linha in enumerate(linhas, start=start_row + 1):
        fill = alt_fill if row_idx % 2 == 0 else None
        for col_idx, val in enumerate(linha, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            if fill:
                c.fill = fill
            c.alignment = Alignment(vertical="center")

    return start_row + len(linhas) + 2


def _gerar_excel(dados: dict, data_inicio: date, data_fim: date) -> bytes:
    wb = Workbook()

    titulo_font = Font(bold=True, size=14, color=_VERMELHO)
    sub_font = Font(italic=True, color="555555")
    label_font = Font(bold=True, size=11)

    # ── Aba 1: Resumo Geral ───────────────────────────────────────────────────
    ws = wb.active
    ws.title = "Resumo Geral"
    ws["A1"] = "Relatório Logístico — Pimentinhas Lanches"
    ws["A1"].font = titulo_font
    ws["A2"] = f"Período: {data_inicio.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}"
    ws["A2"].font = sub_font

    kpis = dados["kpis"]
    kpi_linhas = [
        ("Total de Pedidos", kpis["total_pedidos"]),
        ("Receita Total (R$)", kpis["receita_total"]),
        ("Ticket Médio (R$)", kpis["ticket_medio"]),
        ("Itens Vendidos", kpis["itens_vendidos"]),
    ]
    for i, (lab, val) in enumerate(kpi_linhas, start=4):
        ws.cell(row=i, column=1, value=lab).font = label_font
        ws.cell(row=i, column=2, value=val)

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 22

    if dados["formas_pagamento"]:
        ws.cell(row=9, column=1, value="Formas de Pagamento").font = label_font
        linhas = [[f["forma"], f["quantidade"], f["total"]] for f in dados["formas_pagamento"]]
        _escrever_tabela(ws, ["Forma", "Quantidade", "Total (R$)"], linhas, start_row=10)

    # ── Aba 2: Por Categoria ──────────────────────────────────────────────────
    ws2 = wb.create_sheet("Por Categoria")
    if dados["por_categoria"]:
        linhas = [[c["categoria"], c["quantidade"], c["receita"]] for c in dados["por_categoria"]]
        _escrever_tabela(ws2, ["Categoria", "Qtd Vendida", "Receita (R$)"], linhas)
        _auto_largura(ws2)

    # ── Aba 3: Ranking de Itens ───────────────────────────────────────────────
    ws3 = wb.create_sheet("Ranking de Itens")
    if dados["ranking_itens"]:
        linhas = [
            [i + 1, r["item_nome"], r["categoria_nome"], r["quantidade"], r["receita"]]
            for i, r in enumerate(dados["ranking_itens"])
        ]
        _escrever_tabela(ws3, ["Posição", "Item", "Categoria", "Qtd Vendida", "Receita (R$)"], linhas)
        _auto_largura(ws3)

    # ── Aba 4: Horários de Pico ───────────────────────────────────────────────
    ws4 = wb.create_sheet("Horários de Pico")
    if dados["horarios_pico"]:
        linhas = [[f"{h['hora']:02d}:00", h["pedidos"], h["itens"]] for h in dados["horarios_pico"]]
        _escrever_tabela(ws4, ["Hora", "Pedidos", "Itens Servidos"], linhas)
        _auto_largura(ws4)

    # ── Aba 5: Por Mesa ───────────────────────────────────────────────────────
    ws5 = wb.create_sheet("Por Mesa")
    if dados["por_mesa"]:
        linhas = [[m["mesa"], m["pedidos"], m["itens"], m["receita"]] for m in dados["por_mesa"]]
        _escrever_tabela(ws5, ["Mesa", "Pedidos", "Itens", "Receita (R$)"], linhas)
        _auto_largura(ws5)

    # ── Aba 6: Detalhamento ───────────────────────────────────────────────────
    ws6 = wb.create_sheet("Detalhamento")
    if dados["detalhamento"]:
        cabs = ["Pedido ID", "Criado em", "Mesa", "Categoria", "Item", "Qtd", "Preço Unit. (R$)", "Subtotal (R$)", "Status"]
        linhas = [
            [
                d["pedido_id"], d["criado_em"], d["mesa_numero"], d["categoria_nome"],
                d["item_nome"], d["quantidade"], d["preco_unitario"], d["subtotal"], d["status_pedido"],
            ]
            for d in dados["detalhamento"]
        ]
        _escrever_tabela(ws6, cabs, linhas)
        _auto_largura(ws6)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output.read()


# ── API pública ───────────────────────────────────────────────────────────────

def gerar_relatorio(db: Session, data_inicio: date, data_fim: date) -> dict:
    """Retorna os dados agregados como dicionário (para a API JSON)."""
    itens, pagamentos = _extrair_raw(db, data_inicio, data_fim)
    dados = _agregar_dados(itens, pagamentos)
    dados["periodo"] = {"inicio": data_inicio.isoformat(), "fim": data_fim.isoformat()}
    return dados


def exportar_excel(db: Session, data_inicio: date, data_fim: date) -> bytes:
    """Gera e retorna o arquivo .xlsx em memória como bytes."""
    itens, pagamentos = _extrair_raw(db, data_inicio, data_fim)
    dados = _agregar_dados(itens, pagamentos)
    return _gerar_excel(dados, data_inicio, data_fim)
