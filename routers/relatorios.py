"""
Rotas de relatórios logísticos.

GET /api/relatorios/resumo    → JSON com KPIs e agregações
GET /api/relatorios/exportar  → download do arquivo Excel (.xlsx)
"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from database import get_db
from services.relatorios import exportar_excel, gerar_relatorio

router = APIRouter(prefix="/api/relatorios", tags=["relatorios"])


def _resolver_periodo(
    data_inicio: date | None,
    data_fim: date | None,
) -> tuple[date, date]:
    hoje = date.today()
    fim = data_fim or hoje
    inicio = data_inicio or (fim - timedelta(days=30))
    if inicio > fim:
        raise HTTPException(status_code=400, detail="data_inicio não pode ser posterior a data_fim.")
    return inicio, fim


@router.get("/resumo")
def resumo(
    data_inicio: date | None = Query(None, description="Data inicial (YYYY-MM-DD). Padrão: 30 dias atrás."),
    data_fim: date | None = Query(None, description="Data final (YYYY-MM-DD). Padrão: hoje."),
    db: Session = Depends(get_db),
):
    """Retorna KPIs e dados agregados para o período solicitado."""
    inicio, fim = _resolver_periodo(data_inicio, data_fim)
    return gerar_relatorio(db, inicio, fim)


@router.get("/exportar")
def exportar(
    data_inicio: date | None = Query(None, description="Data inicial (YYYY-MM-DD). Padrão: 30 dias atrás."),
    data_fim: date | None = Query(None, description="Data final (YYYY-MM-DD). Padrão: hoje."),
    db: Session = Depends(get_db),
):
    """Gera e retorna o relatório consolidado em formato Excel (.xlsx)."""
    inicio, fim = _resolver_periodo(data_inicio, data_fim)

    try:
        xlsx_bytes = exportar_excel(db, inicio, fim)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erro ao gerar Excel: {exc}") from exc

    nome_arquivo = f"relatorio_pimentinhas_{inicio}_{fim}.xlsx"

    return StreamingResponse(
        iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )
