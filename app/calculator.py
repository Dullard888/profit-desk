"""Money arithmetic shared by the calculator and saved deals."""
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, InvalidOperation

CENT = Decimal('0.01')
HUNDRED = Decimal(100)
LIMIT = Decimal('999999999.99')


def amount(value, label='Сумма') -> Decimal:
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f'{label}: введите число') from None
    if not value.is_finite() or value < 0 or value > LIMIT:
        raise ValueError(f'{label}: допустимо число от 0 до {LIMIT}')
    if value != value.quantize(CENT):
        raise ValueError(f'{label}: укажите не больше двух знаков после запятой')
    return value.quantize(CENT)


def percent(value) -> Decimal:
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('Процент должен быть числом') from None
    if not value.is_finite() or not 0 <= value < 100:
        raise ValueError('Процент должен быть от 0 до 99,99')
    if value != value.quantize(Decimal('0.01')):
        raise ValueError('Процент: не больше двух знаков после запятой')
    return value


def calculate(*, mode='target_profit', purchase_amount=0, extra_amount=0,
              fee_rate=0, fee_fixed=0, target_profit=0, target_margin=0,
              sale_amount=0) -> dict:
    purchase = amount(purchase_amount, 'Себестоимость')
    extra = amount(extra_amount, 'Дополнительные расходы')
    fixed = amount(fee_fixed, 'Фиксированная комиссия')
    rate = percent(fee_rate) / HUNDRED
    base = purchase + extra + fixed
    if mode == 'target_profit':
        target = amount(target_profit, 'Желаемая прибыль')
        sale = ((base + target) / (1 - rate)).quantize(CENT, rounding=ROUND_CEILING)
    elif mode == 'target_margin':
        margin = percent(target_margin) / HUNDRED
        if rate + margin >= 1:
            raise ValueError('Сумма комиссии и желаемой маржи должна быть меньше 100%')
        if base == 0 and margin > 0:
            raise ValueError('Для расчёта цены по марже укажите себестоимость или расходы')
        sale = (base / (1 - rate - margin)).quantize(CENT, rounding=ROUND_CEILING)
        # A rounded fee can leave the actual margin slightly below the target.
        while sale <= LIMIT:
            rounded_fee = (sale * rate).quantize(CENT, rounding=ROUND_HALF_UP)
            if sale - base - rounded_fee >= sale * margin:
                break
            sale += CENT
    elif mode == 'known_price':
        sale = amount(sale_amount, 'Цена продажи')
    else:
        raise ValueError('Неизвестный режим расчёта')
    if sale > LIMIT:
        raise ValueError('Цена выходит за допустимый диапазон. Уменьшите суммы или процент')
    commission = (sale * rate).quantize(CENT, rounding=ROUND_HALF_UP) + fixed
    cost = purchase + extra + commission
    profit = sale - cost
    margin = (profit / sale * HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP) if sale else None
    break_even = (base / (1 - rate)).quantize(CENT, rounding=ROUND_CEILING)
    values = dict(purchase_amount=purchase, extra_amount=extra, fee_fixed=fixed,
                  fee_rate=rate * HUNDRED, sale_amount=sale,
                  commission_amount=commission, total_cost=cost, profit=profit,
                  break_even=break_even)
    return {**{k: f'{v:.2f}' for k, v in values.items()},
            'margin': f'{margin:.2f}' if margin is not None else None}


def cents(value) -> int:
    return int(Decimal(str(value)) * 100)


def money(value: int) -> str:
    return f'{Decimal(value) / 100:.2f}'
