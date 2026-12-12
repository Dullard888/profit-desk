from decimal import Decimal
import random
import unittest

from app.calculator import calculate


class CalculatorTests(unittest.TestCase):
    def test_target_profit_includes_both_fees(self):
        result = calculate(purchase_amount='1000', extra_amount='100', fee_fixed='20',
                           fee_rate='5', target_profit='500')
        self.assertEqual(result['sale_amount'], '1705.27')
        self.assertEqual(result['profit'], '500.01')
        self.assertEqual(result['commission_amount'], '105.26')

    def test_known_price_can_make_a_loss(self):
        result = calculate(mode='known_price', purchase_amount='1000', sale_amount='900', fee_rate='10')
        self.assertEqual(result['profit'], '-190.00')
        self.assertEqual(result['margin'], '-21.11')

    def test_margin_is_not_markup(self):
        result = calculate(mode='target_margin', purchase_amount='1000', target_margin='20')
        self.assertEqual(result['sale_amount'], '1250.00')
        self.assertEqual(result['margin'], '20.00')

    def test_commission_rounds_half_up(self):
        result = calculate(mode='known_price', sale_amount='0.10', fee_rate='5')
        self.assertEqual(result['commission_amount'], '0.01')
        self.assertEqual(result['profit'], '0.09')

    def test_target_margin_accounts_for_rounded_commission(self):
        result = calculate(mode='target_margin', purchase_amount='0.07',
                           fee_rate='5', target_margin='25')
        self.assertEqual(result['sale_amount'], '0.11')
        self.assertGreaterEqual(Decimal(result['margin']), 25)

    def test_zero_sale_has_no_margin(self):
        result = calculate(mode='known_price', sale_amount=0, purchase_amount=5)
        self.assertIsNone(result['margin'])
        self.assertEqual(result['profit'], '-5.00')

    def test_invalid_inputs(self):
        cases = [dict(purchase_amount=-1), dict(purchase_amount='0.001'),
                 dict(purchase_amount='NaN'), dict(fee_rate='Infinity'),
                 dict(fee_rate=100), dict(fee_rate='0.001'),
                 dict(mode='target_margin', fee_rate=20, target_margin=80),
                 dict(mode='target_margin', target_margin=50),
                 dict(mode='unknown'), dict(purchase_amount=999999999, fee_rate='99.99')]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                calculate(**case)

    def test_target_profit_never_undershoots_after_rounding(self):
        rng = random.Random(42)
        for _ in range(300):
            purchase, extra, fixed, target = [Decimal(rng.randrange(100000)) / 100 for _ in range(4)]
            rate = Decimal(rng.randrange(9500)) / 100
            result = calculate(purchase_amount=purchase, extra_amount=extra,
                               fee_fixed=fixed, target_profit=target, fee_rate=rate)
            self.assertGreaterEqual(Decimal(result['profit']), target)
            break_even = calculate(mode='known_price', purchase_amount=purchase,
                                   extra_amount=extra, fee_fixed=fixed, fee_rate=rate,
                                   sale_amount=result['break_even'])
            self.assertGreaterEqual(Decimal(break_even['profit']), 0)


if __name__ == '__main__':
    unittest.main()
