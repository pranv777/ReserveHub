from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def paginate(
    db: Session,
    stmt: Select,
    page: int,
    page_size: int,
    *,
    count_stmt: Select | None = None,
):
    if count_stmt is None:
        count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())

    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    return rows, total
