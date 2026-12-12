from datetime import datetime
from pathlib import Path
import csv
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='profit-tests-')
        cls.log = open(Path(cls.temp.name) / 'server.log', 'w+', encoding='utf-8')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            cls.port = sock.getsockname()[1]
        cls.base = f'http://127.0.0.1:{cls.port}'
        cls.start_server()

    @classmethod
    def start_server(cls):
        env = dict(os.environ, PROFIT_DB=str(Path(cls.temp.name) / 'test.sqlite3'))
        cls.server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app',
                                       '--host', '127.0.0.1', '--port', str(cls.port)],
                                      cwd=ROOT, env=env, stdout=cls.log, stderr=cls.log)
        for _ in range(150):
            try:
                with urlopen(cls.base + '/openapi.json', timeout=.3):
                    return
            except OSError:
                if cls.server.poll() is not None:
                    break
                time.sleep(.1)
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.log.seek(0)
        raise RuntimeError(cls.log.read())

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.log.close()
        cls.temp.cleanup()

    def call(self, path, body=None, method=None):
        req = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                      headers={'Content-Type': 'application/json'}, method=method)
        try:
            with urlopen(req, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    def tearDown(self):
        _, data = self.call('/api/operations')
        for row in data['items']:
            self.call(f"/api/operations/{row['id']}", method='DELETE')

    def deal(self, **overrides):
        payload = dict(title='Дизайн', operation_type='deal', category='Услуги',
                       platform='Напрямую', occurred_at=datetime.now().isoformat(),
                       calculation=dict(mode='known_price', purchase_amount='0.10',
                                        sale_amount='0.30', fee_rate=0))
        payload.update(overrides)
        return payload

    def test_page_and_static_assets(self):
        for path in ['/', '/static/app.js', '/static/styles.css']:
            with urlopen(self.base + path) as response:
                self.assertEqual(response.status, 200)
                self.assertGreater(len(response.read()), 100)

    def test_calculator_endpoint_and_validation(self):
        status, data = self.call('/api/calculate', {'purchase_amount': '1000', 'target_profit': '500', 'fee_rate': '5'})
        self.assertEqual(status, 200)
        self.assertEqual(data['sale_amount'], '1578.95')
        self.assertEqual(data['profit'], '500.00')
        for invalid in [{'fee_rate': 100}, {'mode': 'wrong'}, {'purchase_amount': '-1'}, {'purchase_amount': 'NaN'}]:
            with self.subTest(invalid=invalid):
                self.assertEqual(self.call('/api/calculate', invalid)[0], 422)

    def test_save_expense_totals_and_delete(self):
        status, deal = self.call('/api/operations', self.deal())
        self.assertEqual(status, 201)
        self.assertEqual(deal['profit'], '0.20')
        expense = dict(operation_type='expense', title='Реклама', expense_amount='0.10', occurred_at=datetime.now().isoformat())
        self.assertEqual(self.call('/api/operations', expense)[0], 201)
        _, data = self.call('/api/operations')
        self.assertEqual(data['summary'], {'count': 2, 'deals': 1, 'revenue': '0.30', 'cost': '0.20', 'profit': '0.10'})
        self.assertEqual(data['graph'][-1]['balance'], '0.10')
        self.assertEqual(self.call(f"/api/operations/{deal['id']}", method='DELETE')[0], 200)
        self.assertEqual(self.call(f"/api/operations/{deal['id']}", method='DELETE')[0], 404)

    def test_blank_titles_zero_expenses_and_unconfirmed_prices_rejected(self):
        invalid = [self.deal(title='   '), self.deal(calculation=None),
                   self.deal(calculation={'mode': 'target_profit', 'target_profit': 500}),
                   self.deal(occurred_at='2026-01-01T10:00:00+03:00'),
                   dict(operation_type='expense', title='Пустой расход', expense_amount=0, occurred_at=datetime.now().isoformat())]
        for payload in invalid:
            with self.subTest(payload=payload):
                self.assertEqual(self.call('/api/operations', payload)[0], 422)
        self.assertEqual(self.call('/api/operations')[1]['summary']['count'], 0)

    def test_case_insensitive_search_calendar_periods_and_literal_wildcards(self):
        self.call('/api/operations', self.deal(title='ЛЕНДИНГ 10%'))
        self.call('/api/operations', self.deal(title='Архив', occurred_at='2001-01-01T12:00:00'))
        for params in [{'search': 'лендинг'}, {'search': '%'}, {'period': 'month'}]:
            with self.subTest(params=params):
                _, data = self.call('/api/operations?' + urlencode(params))
                self.assertEqual(len(data['items']), 1)
                self.assertEqual(data['items'][0]['title'], 'ЛЕНДИНГ 10%')
        self.assertEqual(self.call('/api/operations?kind=expense')[1]['items'], [])
        self.assertEqual(self.call('/api/operations?period=wrong')[0], 422)

    def test_csv_quotes_user_text_and_matches_filters(self):
        self.call('/api/operations', self.deal(title='=1+1', comment='Строка; с разделителем\nи переносом'))
        self.call('/api/operations', self.deal(title='Другой'))
        with urlopen(self.base + '/api/export.csv?' + urlencode({'search': '=1'})) as response:
            rows = list(csv.reader(io.StringIO(response.read().decode('utf-8-sig')), delimiter=';'))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], "'=1+1")
        self.assertEqual(rows[1][-1], 'Строка; с разделителем\nи переносом')

    def test_data_survives_server_restart(self):
        self.call('/api/operations', self.deal(title='Сохранённая сделка'))
        self.server.terminate()
        self.server.wait(timeout=10)
        type(self).start_server()
        self.assertEqual(self.call('/api/operations')[1]['items'][0]['title'], 'Сохранённая сделка')


if __name__ == '__main__':
    unittest.main()
