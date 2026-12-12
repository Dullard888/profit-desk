'use strict';
const $ = id => document.getElementById(id);
const rub = new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 2 });
const dates = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short', year: 'numeric' });
const money = value => rub.format(Number(value));
const escape = value => String(value ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
const signed = value => `${Number(value) > 0 ? '+' : ''}${money(value)}`;
const state = { result: null, calculation: null, pendingDeal: null, operationType: 'deal', items: [], deleteId: null };
let calcController, journalController, calcTimer, searchTimer, toastTimer;
let calculationVersion = 0;
const goals = { target_profit: '500', target_margin: '25', known_price: '1500' };
let currentMode = 'target_profit';

async function api(url, options = {}) {
  let response;
  try { response = await fetch(url, { ...options, headers: { 'Content-Type': 'application/json', ...options.headers } }); }
  catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Нет связи с приложением. Проверьте, что окно запуска остаётся открытым.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Проверьте значения полей и попробуйте ещё раз.');
  }
  return response.json();
}

function showError(id, message) {
  $(id).textContent = message || '';
  $(id).hidden = !message;
}

function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4500);
}

function localDateTime() {
  const now = new Date();
  const pad = x => String(x).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

function readCalculation() {
  const fields = $('calculator-form').elements;
  const payload = { mode: currentMode };
  for (const name of ['purchase_amount', 'extra_amount', 'fee_rate', 'fee_fixed']) payload[name] = fields[name].value;
  payload[{ target_profit: 'target_profit', target_margin: 'target_margin', known_price: 'sale_amount' }[currentMode]] = $('goal-value').value;
  return payload;
}

function renderCalculation(result) {
  $('result-price').textContent = money(result.sale_amount);
  for (const [id, key] of Object.entries({ 'result-purchase': 'purchase_amount', 'result-extra': 'extra_amount', 'result-fee': 'commission_amount', 'result-profit': 'profit', 'result-break-even': 'break_even' })) $(id).textContent = money(result[key]);
  $('result-profit').className = Number(result.profit) < 0 ? 'negative' : 'positive';
  $('result-margin').textContent = result.margin === null ? '—' : `${Number(result.margin).toLocaleString('ru-RU')}%`;
  $('result-caption').textContent = Number(result.profit) < 0 ? 'При этой цене сделка убыточна' : currentMode === 'known_price' ? 'Прибыль рассчитана по вашей цене продажи' : 'С учётом комиссии и желаемой прибыли';
}

function invalidateCalculation() {
  state.result = null;
  state.calculation = null;
  $('record-deal').disabled = true;
  document.querySelector('.receipt').setAttribute('aria-busy', 'true');
  $('result-caption').textContent = 'Пересчитываем…';
}

async function calculate(version) {
  calcController?.abort();
  calcController = new AbortController();
  const receipt = document.querySelector('.receipt');
  try {
    if (!$('calculator-form').checkValidity()) throw new Error('Заполните все суммы. Для денег и процентов допустимо до двух знаков после запятой.');
    const calculation = readCalculation();
    const result = await api('/api/calculate', { method: 'POST', body: JSON.stringify(calculation), signal: calcController.signal });
    if (version !== calculationVersion) return;
    state.result = result;
    state.calculation = calculation;
    renderCalculation(result);
    showError('calc-error', '');
    $('record-deal').disabled = false;
  } catch (error) {
    if (error.name === 'AbortError' || version !== calculationVersion) return;
    state.result = null;
    state.calculation = null;
    for (const id of ['result-price', 'result-purchase', 'result-extra', 'result-fee', 'result-profit', 'result-margin', 'result-break-even']) $(id).textContent = '—';
    $('result-caption').textContent = 'Исправьте параметры расчёта';
    showError('calc-error', error.message);
  } finally {
    if (version === calculationVersion) receipt.setAttribute('aria-busy', 'false');
  }
}

function scheduleCalculation(delay = 220) {
  clearTimeout(calcTimer);
  const version = ++calculationVersion;
  invalidateCalculation();
  calcTimer = setTimeout(() => calculate(version), delay);
}

$('calc-mode').addEventListener('change', () => {
  goals[currentMode] = $('goal-value').value;
  currentMode = $('calc-mode').value;
  const margin = currentMode === 'target_margin';
  $('goal-label').textContent = margin ? 'Желаемая маржа, %' : currentMode === 'known_price' ? 'Цена продажи, ₽' : 'Хочу заработать, ₽';
  $('goal-help').textContent = margin ? 'Маржа — доля чистой прибыли в цене продажи, а не наценка на себестоимость.' : currentMode === 'known_price' ? 'Посчитаем, сколько останется после всех указанных затрат и комиссий.' : 'Чистая прибыль после всех указанных затрат и комиссий.';
  $('goal-value').max = margin ? '99.99' : '999999999.99';
  $('goal-value').value = goals[currentMode];
  scheduleCalculation(0);
});
$('calculator-form').addEventListener('input', event => { if (event.target.id !== 'calc-mode') scheduleCalculation(); });
$('calculator-form').addEventListener('submit', event => { event.preventDefault(); if ($('calculator-form').reportValidity()) scheduleCalculation(0); });

function openOperation(type) {
  if (type === 'deal' && !state.result) return;
  state.operationType = type;
  const form = $('operation-form');
  form.reset();
  const deal = type === 'deal';
  state.pendingDeal = deal ? { ...state.calculation, mode: 'known_price', sale_amount: state.result.sale_amount } : null;
  $('dialog-title').textContent = deal ? 'Записать сделку' : 'Добавить расход';
  $('dialog-intro').textContent = deal ? 'Добавляйте в журнал уже совершённую продажу.' : 'Отдельные расходы уменьшат итоговую прибыль.';
  $('save-operation').textContent = deal ? 'Сохранить сделку' : 'Сохранить расход';
  $('actual-sale-fields').hidden = !deal;
  $('expense-amount-fields').hidden = deal;
  form.elements.actual_sale.required = deal;
  form.elements.expense_amount.required = !deal;
  form.elements.actual_sale.disabled = !deal;
  form.elements.expense_amount.disabled = deal;
  if (deal) form.elements.actual_sale.value = state.result.sale_amount;
  form.elements.occurred_at.value = localDateTime();
  form.elements.title.placeholder = deal ? 'Например, разработка лендинга' : 'Например, реклама проекта';
  showError('save-error', '');
  $('operation-dialog').showModal();
  form.elements.title.focus();
}

$('record-deal').addEventListener('click', () => openOperation('deal'));
$('record-expense').addEventListener('click', () => openOperation('expense'));
for (const id of ['close-dialog', 'cancel-dialog']) $(id).addEventListener('click', () => $('operation-dialog').close());
$('operation-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const fields = new FormData(form);
  const payload = { operation_type: state.operationType };
  for (const name of ['title', 'category', 'platform', 'comment', 'occurred_at']) payload[name] = fields.get(name);
  if (state.operationType === 'deal') payload.calculation = { ...state.pendingDeal, sale_amount: fields.get('actual_sale') };
  else payload.expense_amount = fields.get('expense_amount');
  $('save-operation').disabled = true;
  showError('save-error', '');
  try {
    await api('/api/operations', { method: 'POST', body: JSON.stringify(payload) });
    $('operation-dialog').close();
    toast(state.operationType === 'deal' ? 'Сделка сохранена' : 'Расход сохранён');
    await loadJournal();
  } catch (error) { showError('save-error', error.message); }
  finally { $('save-operation').disabled = false; }
});

function journalQuery() {
  return new URLSearchParams({ search: $('search').value, period: $('period').value, kind: $('kind').value });
}

function renderOperation(row) {
  const expense = row.operation_type === 'expense';
  const subtitle = [dates.format(new Date(row.occurred_at)), row.category, row.platform].filter(Boolean).map(escape).join(' / ');
  const fields = expense ? [['Сумма расхода', row.expense_amount]] : [['Выручка', row.sale_amount], ['Себестоимость', row.purchase_amount], ['Комиссия', row.commission_amount], ['Доп. расходы', row.extra_amount]];
  return `<details class="operation ${expense ? 'expense' : ''}"><summary><span class="operation-icon" aria-hidden="true">${expense ? '−' : '↗'}</span><div class="operation-main"><div class="operation-title">${escape(row.title)}</div><div class="operation-subtitle">${subtitle}</div></div><div class="operation-amount ${Number(row.profit) < 0 ? 'negative' : 'positive'}">${escape(signed(row.profit))}<small>${expense ? 'расход' : 'прибыль'}</small></div><span class="operation-caret" aria-hidden="true">⌄</span></summary><div class="operation-details"><dl>${fields.map(([name, value]) => `<div><dt>${name}</dt><dd>${escape(money(value))}</dd></div>`).join('')}</dl>${row.comment ? `<p class="operation-comment">${escape(row.comment)}</p>` : ''}<button type="button" class="text-button delete-operation" data-delete="${row.id}" aria-label="Удалить операцию ${escape(row.title)}">Удалить операцию</button></div></details>`;
}

function renderGraph(points) {
  $('balance-section').hidden = points.length < 1;
  if (!points.length) return;
  const width = 1000, height = 190, pad = 22;
  const values = points.map(p => Number(p.balance));
  const min = Math.min(0, ...values), max = Math.max(0, ...values);
  const range = max - min || 1;
  const x = i => points.length === 1 ? width / 2 : pad + i / (points.length - 1) * (width - 2 * pad);
  const y = value => height - pad - (value - min) / range * (height - 2 * pad);
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(2)},${y(Number(p.balance)).toFixed(2)}`).join(' ');
  const last = points.at(-1);
  const chartDescription = `Накопленная прибыль: ${money(values[0])} на ${points[0].date}, ${money(last.balance)} на ${last.date}.`;
  $('balance-chart').innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escape(chartDescription)}"><line x1="${pad}" x2="${width - pad}" y1="${y(0)}" y2="${y(0)}" stroke="#c5d1df" stroke-dasharray="5 5"/><path d="${path}" fill="none" stroke="#2868c8" stroke-width="3" stroke-linejoin="round"/>${points.map((p, i) => `<circle cx="${x(i)}" cy="${y(Number(p.balance))}" r="4" fill="#2868c8"><title>${p.date}: ${escape(money(p.balance))}</title></circle>`).join('')}</svg><div class="chart-labels"><span>${escape(dates.format(new Date(points[0].date + 'T12:00:00')))}</span><span>${escape(money(last.balance))}</span><span>${escape(dates.format(new Date(last.date + 'T12:00:00')))}</span></div>`;
}

async function loadJournal() {
  journalController?.abort();
  const controller = new AbortController();
  journalController = controller;
  const query = journalQuery();
  $('export-csv').href = `/api/export.csv?${query}`;
  $('journal').setAttribute('aria-busy', 'true');
  try {
    const data = await api(`/api/operations?${query}`, { signal: controller.signal });
    state.items = data.items;
    for (const key of ['revenue', 'cost', 'profit']) $(`total-${key}`).textContent = money(data.summary[key]);
    $('total-profit').className = Number(data.summary.profit) < 0 ? 'negative' : 'positive';
    $('total-deals').textContent = data.summary.deals;
    $('journal-list').innerHTML = data.items.map(renderOperation).join('');
    $('empty-journal').hidden = data.items.length > 0;
    const filtered = $('search').value.trim() || $('period').value !== 'all' || $('kind').value !== 'all';
    $('empty-title').textContent = filtered ? 'Нет подходящих операций' : 'Здесь будут ваши сделки';
    $('empty-description').textContent = filtered ? 'Измените поиск или выберите другой период.' : 'Посчитайте цену выше и запишите первую продажу. Отдельные затраты можно добавить кнопкой «+ Расход».';
    for (const [list, key] of [['categories', 'category'], ['platforms', 'platform']]) $(list).innerHTML = [...new Set(data.items.map(row => row[key]).filter(Boolean))].map(value => `<option value="${escape(value)}"></option>`).join('');
    renderGraph(data.graph);
    showError('journal-error', '');
  } catch (error) {
    if (error.name === 'AbortError') return;
    showError('journal-error', error.message);
    for (const id of ['total-revenue', 'total-cost', 'total-profit', 'total-deals']) $(id).textContent = '—';
    $('journal-list').replaceChildren();
    $('balance-section').hidden = true;
    $('empty-journal').hidden = true;
  } finally {
    if (!controller.signal.aborted) { $('journal-loading').hidden = true; $('journal').setAttribute('aria-busy', 'false'); }
  }
}

$('search').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadJournal, 220); });
for (const id of ['period', 'kind']) $(id).addEventListener('change', loadJournal);
$('journal-list').addEventListener('click', event => {
  const button = event.target.closest('[data-delete]');
  if (!button) return;
  const row = state.items.find(row => row.id === Number(button.dataset.delete));
  if (!row) return;
  state.deleteId = row.id;
  $('delete-description').textContent = row.title;
  $('delete-dialog').returnValue = 'cancel';
  $('delete-dialog').showModal();
});
$('delete-dialog').addEventListener('close', async () => {
  const id = state.deleteId;
  state.deleteId = null;
  if ($('delete-dialog').returnValue !== 'delete' || id === null) return;
  try { await api(`/api/operations/${id}`, { method: 'DELETE' }); toast('Операция удалена'); await loadJournal(); }
  catch (error) { toast(error.message); }
});

scheduleCalculation(0);
loadJournal();
