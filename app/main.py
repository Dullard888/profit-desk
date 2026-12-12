from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal
import csv
import io
import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .calculator import amount, calculate, cents, money

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')
DB_PATH = (ROOT / (os.getenv('PROFIT_DB') or 'data/profit.sqlite3')).resolve()


class Base(DeclarativeBase):
    pass


class Operation(Base):
    __tablename__ = 'operations'
    id: Mapped[int] = mapped_column(primary_key=True)
    operation_type: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100), default='')
    platform: Mapped[str] = mapped_column(String(100), default='')
    comment: Mapped[str] = mapped_column(String(2000), default='')
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    purchase: Mapped[int] = mapped_column(Integer, default=0)
    extra: Mapped[int] = mapped_column(Integer, default=0)
    fee: Mapped[int] = mapped_column(Integer, default=0)
    revenue: Mapped[int] = mapped_column(Integer, default=0)
    expense: Mapped[int] = mapped_column(Integer, default=0)
    profit: Mapped[int] = mapped_column(Integer)


class Calculation(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    mode: Literal['target_profit', 'target_margin', 'known_price'] = 'target_profit'
    purchase_amount: Decimal = Decimal(0)
    extra_amount: Decimal = Decimal(0)
    fee_rate: Decimal = Decimal(0)
    fee_fixed: Decimal = Decimal(0)
    target_profit: Decimal = Decimal(0)
    target_margin: Decimal = Decimal(0)
    sale_amount: Decimal = Decimal(0)


class OperationInput(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    operation_type: Literal['deal', 'expense'] = 'deal'
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default='', max_length=100)
    platform: str = Field(default='', max_length=100)
    comment: str = Field(default='', max_length=2000)
    occurred_at: datetime
    calculation: Calculation | None = None
    expense_amount: Decimal = Decimal(0)


@asynccontextmanager
async def lifespan(app):
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f'sqlite:///{DB_PATH.as_posix()}', connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    app.state.sessions = sessionmaker(bind=engine, expire_on_commit=False)
    yield
    engine.dispose()


app = FastAPI(title='Профит', version='1.0.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
templates = Jinja2Templates(directory=ROOT / 'templates')


def get_db(request: Request):
    with request.app.state.sessions() as session:
        yield session


def checked_calculation(payload: Calculation):
    try:
        return calculate(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def serialize(row):
    return dict(id=row.id, operation_type=row.operation_type, title=row.title,
                category=row.category, platform=row.platform, comment=row.comment,
                occurred_at=row.occurred_at.isoformat(),
                purchase_amount=money(row.purchase), extra_amount=money(row.extra),
                commission_amount=money(row.fee), sale_amount=money(row.revenue),
                expense_amount=money(row.expense), profit=money(row.profit),
                total_cost=money(row.purchase + row.extra + row.fee + row.expense))


@app.get('/', response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(request=request, name='index.html')


@app.post('/api/calculate')
def preview(payload: Calculation):
    return checked_calculation(payload)


def save(payload: OperationInput, row: Operation):
    if not payload.title.strip():
        raise HTTPException(422, 'Введите название операции')
    if payload.occurred_at.tzinfo is not None:
        raise HTTPException(422, 'Укажите местное время без часового пояса')
    row.title = payload.title.strip()
    row.category = payload.category.strip()
    row.platform = payload.platform.strip()
    row.comment = payload.comment.strip()
    row.occurred_at = payload.occurred_at
    row.operation_type = payload.operation_type
    row.purchase = row.extra = row.fee = row.revenue = row.expense = row.profit = 0
    if payload.operation_type == 'deal':
        if payload.calculation is None:
            raise HTTPException(422, 'Для сделки нужен расчёт')
        # A saved deal always records its actual sale price, never an implicit target.
        if payload.calculation.mode != 'known_price':
            raise HTTPException(422, 'Укажите фактическую цену продажи')
        result = checked_calculation(payload.calculation)
        row.purchase = cents(result['purchase_amount'])
        row.extra = cents(result['extra_amount'])
        row.fee = cents(result['commission_amount'])
        row.revenue = cents(result['sale_amount'])
        row.profit = cents(result['profit'])
    else:
        try:
            row.expense = cents(amount(payload.expense_amount))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if row.expense <= 0:
            raise HTTPException(422, 'Сумма расхода должна быть больше нуля')
        row.profit = -row.expense


@app.post('/api/operations', status_code=201)
def create_operation(payload: OperationInput, db: Session = Depends(get_db)):
    row = Operation()
    save(payload, row)
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize(row)


@app.delete('/api/operations/{operation_id}')
def delete_operation(operation_id: int, db: Session = Depends(get_db)):
    row = db.get(Operation, operation_id)
    if row is None:
        raise HTTPException(404, 'Операция не найдена')
    db.delete(row)
    db.commit()
    return {'ok': True}


def filtered_rows(db, search, period, kind):
    stmt = select(Operation).order_by(Operation.occurred_at.desc(), Operation.id.desc())
    now = datetime.now()
    if period == 'today':
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == 'month':
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif period == 'year':
        start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:
        start = None
    if start:
        end = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        stmt = stmt.where(Operation.occurred_at >= start, Operation.occurred_at < end)
    if kind != 'all':
        stmt = stmt.where(Operation.operation_type == kind)
    rows = db.scalars(stmt).all()
    # Literal case-insensitive search: '%' and '_' are not SQL wildcards.
    term = search.strip().casefold()
    return [r for r in rows if not term or term in ' '.join((r.title, r.category, r.platform, r.comment)).casefold()]


Period = Literal['all', 'today', 'month', 'year']
Kind = Literal['all', 'deal', 'expense']


@app.get('/api/operations')
def journal(search: str = Query('', max_length=200), period: Period = 'all',
            kind: Kind = 'all', db: Session = Depends(get_db)):
    rows = filtered_rows(db, search, period, kind)
    revenue = sum(r.revenue for r in rows)
    costs = sum(r.purchase + r.extra + r.fee + r.expense for r in rows)
    profit = revenue - costs
    days = {}
    for row in reversed(rows):
        day = row.occurred_at.date().isoformat()
        days[day] = days.get(day, 0) + row.profit
    balance = 0
    graph = []
    for day, value in sorted(days.items()):
        balance += value
        graph.append({'date': day, 'profit': money(value), 'balance': money(balance)})
    return dict(items=[serialize(r) for r in rows],
                summary=dict(count=len(rows), deals=sum(r.operation_type == 'deal' for r in rows),
                             revenue=money(revenue), cost=money(costs), profit=money(profit)),
                graph=graph)


def csv_safe(value):
    # Avoid spreadsheet formula execution when opening exported user text.
    value = str(value)
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value


@app.get('/api/export.csv')
def export(search: str = Query('', max_length=200), period: Period = 'all',
           kind: Kind = 'all', db: Session = Depends(get_db)):
    rows = filtered_rows(db, search, period, kind)
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer, delimiter=';')
    writer.writerow(['Дата', 'Тип', 'Название', 'Категория', 'Источник', 'Выручка',
                     'Себестоимость', 'Комиссия', 'Доп. расходы', 'Отдельный расход', 'Прибыль', 'Комментарий'])
    for r in rows:
        writer.writerow([r.occurred_at.isoformat(' '), 'Сделка' if r.operation_type == 'deal' else 'Расход',
                         csv_safe(r.title), csv_safe(r.category), csv_safe(r.platform),
                         money(r.revenue), money(r.purchase), money(r.fee), money(r.extra),
                         money(r.expense), money(r.profit), csv_safe(r.comment)])
    return Response(buffer.getvalue().encode('utf-8-sig'), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="profit.csv"'})
