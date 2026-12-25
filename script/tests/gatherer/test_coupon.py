"""Integration tests for gatherer and notification queue."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ['COUPON_RANGES'] = '1-2'
os.environ['SHOP_CODE'] = 'TEST'

# gatherer.coupon reads env vars at import time, so it must be imported after the lines above
# pylint: disable=wrong-import-position
from gatherer import coupon as gatherer_coupon
from notifier.storage import enqueue_new_coupons, load_pending_queue, save_notified_codes


class TestGathererIntegration(unittest.TestCase):
    """Test gatherer integration with notification queue."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.notified_path = os.path.join(self.test_dir, 'notified.json')
        self.queue_path = os.path.join(self.test_dir, 'queue.json')

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_enqueue_from_scraped_coupons(self):
        save_notified_codes([24691], self.notified_path)
        coupons = [
            {'coupon_code': 24691, 'name': 'Old Coupon', 'price': 100},
            {'coupon_code': 24692, 'name': 'New Coupon', 'price': 150},
        ]
        added = enqueue_new_coupons(
            coupons, notified_file=self.notified_path, queue_file=self.queue_path
        )
        self.assertEqual(added, 1)
        queue = load_pending_queue(self.queue_path)
        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]['coupon_code'], 24692)


class TestProbeOrderTypePeriods(unittest.TestCase):
    """Test single order_type period probing and inactive early exit."""

    PERIOD_OK = {'Success': True, 'Message': 'OK'}
    INVALID_TIME = {'Success': False, 'Message': '非兌換時段'}
    INACTIVE = {'Success': False, 'Message': '您輸入的代碼非活動期間，謝謝!'}

    def test_probe_collects_valid_periods_and_fail_messages(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = [
            self.INVALID_TIME,
            self.PERIOD_OK,
            self.PERIOD_OK,
            self.INVALID_TIME,
            self.INVALID_TIME,
        ]

        valid_periods, fail_messages, is_inactive = (
            gatherer_coupon._probe_order_type_periods(  # pylint: disable=protected-access
                mock_session, '16070', '2026/12/16', 2
            )
        )

        self.assertEqual(valid_periods, [2, 3])
        self.assertEqual(fail_messages, {'非兌換時段'})
        self.assertFalse(is_inactive)
        self.assertEqual(mock_session.post.call_count, 5)

    def test_probe_stops_immediately_on_inactive_period_message(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = [
            self.INACTIVE,
            self.PERIOD_OK,
        ]

        valid_periods, fail_messages, is_inactive = (
            gatherer_coupon._probe_order_type_periods(  # pylint: disable=protected-access
                mock_session, '50549', '2026/12/16', 2
            )
        )

        self.assertEqual(valid_periods, [])
        self.assertEqual(fail_messages, {'您輸入的代碼非活動期間，謝謝!'})
        self.assertTrue(is_inactive)
        self.assertEqual(mock_session.post.call_count, 1)


class TestGetCouponDataOrderTypes(unittest.TestCase):
    """Test order type detection and early-exit optimization in get_coupon_data."""

    FOOD_DATA = {'FoodDetail': []}
    VOUCHER_OK = {'Success': True, 'Message': 'OK', 'Data': {'productCode': 'TA9926'}}
    PERIOD_OK = {'Success': True, 'Message': 'OK'}
    PERIOD_FAIL = {'Success': False, 'Message': 'invalid'}
    INVALID_TIME = {'Success': False, 'Message': '非兌換時段'}
    PICKUP_ONLY = {'Success': False, 'Message': '您輸入的代碼限預訂快取使用，謝謝!'}
    INACTIVE = {'Success': False, 'Message': '您輸入的代碼非活動期間，謝謝!'}
    FOOD_OK = {'Success': True, 'Message': 'OK', 'Data': FOOD_DATA}
    FOOD_NULL = {'Success': True, 'Message': 'OK', 'Data': None}
    FOOD_ERROR = {'Success': False, 'Message': 'error'}

    def test_get_coupon_data_pickup_only_returns_order_type_2(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [self.INVALID_TIME, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK]
            + [self.PICKUP_ONLY]
            + [self.FOOD_OK]
        )

        food_data, meal_periods, order_types = gatherer_coupon.get_coupon_data(
            mock_session, '16070'
        )

        self.assertEqual(food_data, self.FOOD_DATA)
        self.assertEqual(meal_periods, [2, 3, 4, 5])
        self.assertEqual(order_types, [2])
        self.assertEqual(mock_session.post.call_count, 8)
        delivery_probe = mock_session.post.call_args_list[6].kwargs['json']
        self.assertEqual((delivery_probe['orderType'], delivery_probe['mealPeriod']), ('1', '2'))
        food_body = mock_session.post.call_args.kwargs['json']
        self.assertEqual((food_body['ordertype'], food_body['mealperiod']), ('2', '2'))

    def test_get_coupon_data_delivery_and_pickup_returns_order_types_1_and_2(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [self.INVALID_TIME, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK]
            + [self.PERIOD_OK]
            + [self.FOOD_OK]
        )

        food_data, meal_periods, order_types = gatherer_coupon.get_coupon_data(
            mock_session, '50552'
        )

        self.assertEqual(food_data, self.FOOD_DATA)
        self.assertEqual(meal_periods, [2, 3, 4, 5])
        self.assertEqual(order_types, [1, 2])
        self.assertEqual(mock_session.post.call_count, 8)
        delivery_probe = mock_session.post.call_args_list[6].kwargs['json']
        self.assertEqual((delivery_probe['orderType'], delivery_probe['mealPeriod']), ('1', '2'))
        food_body = mock_session.post.call_args.kwargs['json']
        self.assertEqual((food_body['ordertype'], food_body['mealperiod']), ('2', '2'))

    def test_get_coupon_data_inactive_period_early_returns_on_first_check(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = [
            self.VOUCHER_OK,
            self.INACTIVE,
        ]

        result = gatherer_coupon.get_coupon_data(mock_session, '50549')

        self.assertEqual(result, (None, [], []))
        self.assertEqual(mock_session.post.call_count, 2)

    def test_get_coupon_data_all_invalid_time_skips_delivery_fallback(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK] + [self.INVALID_TIME] * 5
        )

        result = gatherer_coupon.get_coupon_data(mock_session, '16070')

        self.assertEqual(result, (None, [], []))
        self.assertEqual(mock_session.post.call_count, 6)

    def test_get_coupon_data_delivery_only_fallback_succeeds(self):
        delivery_only_msg = {'Success': False, 'Message': '限外送使用'}
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [delivery_only_msg] * 5
            + [self.INVALID_TIME, self.PERIOD_OK, self.PERIOD_OK, self.INVALID_TIME,
               self.INVALID_TIME]
            + [self.FOOD_OK]
        )

        food_data, meal_periods, order_types = gatherer_coupon.get_coupon_data(
            mock_session, '99999'
        )

        self.assertEqual(food_data, self.FOOD_DATA)
        self.assertEqual(meal_periods, [2, 3])
        self.assertEqual(order_types, [1])
        self.assertEqual(mock_session.post.call_count, 12)
        food_body = mock_session.post.call_args.kwargs['json']
        self.assertEqual((food_body['ordertype'], food_body['mealperiod']), ('1', '2'))

    def test_get_coupon_data_delivery_fallback_inactive_merges_messages(self):
        delivery_only_msg = {'Success': False, 'Message': '限外送使用'}
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [delivery_only_msg] * 5
            + [self.INACTIVE]
        )

        with self.assertLogs('kcouper', level='DEBUG') as logs:
            result = gatherer_coupon.get_coupon_data(mock_session, '99998')

        self.assertEqual(result, (None, [], []))
        self.assertEqual(mock_session.post.call_count, 7)
        self.assertTrue(
            any(
                'coupon code(99998) is invalid in all periods' in line
                and 'product_code=TA9926' in line
                and "messages=['您輸入的代碼非活動期間，謝謝!', '限外送使用']" in line
                for line in logs.output
            )
        )

    def test_get_coupon_data_invalid_in_all_combinations_returns_none(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK] + [self.PERIOD_FAIL] * 10
        )

        result = gatherer_coupon.get_coupon_data(mock_session, '16070')

        self.assertEqual(result, (None, [], []))
        self.assertEqual(mock_session.post.call_count, 11)

    def test_get_coupon_data_null_food_combination_returns_remaining_periods(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [self.PERIOD_FAIL, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_FAIL, self.PERIOD_FAIL]
            + [self.PICKUP_ONLY]
            + [self.FOOD_NULL, self.FOOD_OK]
        )

        _, meal_periods, order_types = gatherer_coupon.get_coupon_data(mock_session, '16070')

        self.assertEqual(meal_periods, [3])
        self.assertEqual(order_types, [2])

    def test_get_coupon_data_food_detail_error_raises_exception(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [self.PERIOD_FAIL, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK, self.PERIOD_OK]
            + [self.PICKUP_ONLY]
            + [self.FOOD_ERROR]
        )

        with self.assertRaisesRegex(Exception, 'get voucher food response error'):
            gatherer_coupon.get_coupon_data(mock_session, '16070')

    def test_get_coupon_data_logs_invalid_voucher_message(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.return_value = {
            'Success': False,
            'Message': '無效的票劵',
        }

        with self.assertLogs('kcouper', level='DEBUG') as logs:
            result = gatherer_coupon.get_coupon_data(mock_session, '16070')

        self.assertEqual(result, (None, [], []))
        self.assertTrue(
            any('coupon code(16070) is invalid, message: 無效的票劵' in line for line in logs.output)
        )

    def test_get_coupon_data_logs_invalid_periods_messages(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = [
            self.VOUCHER_OK,
            self.INVALID_TIME,
            self.INACTIVE,
        ]

        with self.assertLogs('kcouper', level='DEBUG') as logs:
            result = gatherer_coupon.get_coupon_data(mock_session, '50550')

        self.assertEqual(result, (None, [], []))
        self.assertEqual(mock_session.post.call_count, 3)
        self.assertTrue(
            any(
                'coupon code(50550) is invalid in all periods' in line
                and 'product_code=TA9926' in line
                and "messages=['您輸入的代碼非活動期間，謝謝!', '非兌換時段']" in line
                for line in logs.output
            )
        )

    def test_get_coupon_data_logs_null_food_detail(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.side_effect = (
            [self.VOUCHER_OK]
            + [self.PERIOD_FAIL] * 4
            + [self.PERIOD_OK]
            + [self.PICKUP_ONLY]
            + [self.FOOD_NULL]
        )

        with self.assertLogs('kcouper', level='DEBUG') as logs:
            result = gatherer_coupon.get_coupon_data(mock_session, '16070')

        self.assertEqual(result, (None, [], []))
        self.assertTrue(
            any(
                'food detail is null for all periods, product_code=TA9926' in line
                for line in logs.output
            )
        )


class TestConvertCouponData(unittest.TestCase):
    """Test convert_coupon_data output."""

    def test_convert_coupon_data_with_order_types_returns_order_types(self):
        data = {
            'FoodDetail': [{
                'Name': 'test coupon',
                'Fcode': 'TA9926',
                'Original_Price': 0,
                'StartDate': '2026/01/01 00:00:00',
                'EndDate': '2026/12/31 23:59:59',
                'Details': [{
                    'MinCount': 1,
                    'MList': [{'Name': '原味蛋撻', 'AddPrice': 0, 'MListPrice': 49}],
                }],
            }],
        }
        result = gatherer_coupon.convert_coupon_data(data, 16070, [2], [2])
        self.assertEqual(result['order_types'], [2])
        self.assertEqual(result['meal_periods'], [2])


class TestWriteCouponOutputs(unittest.TestCase):
    """Test coupon.json and coupon.js output format and ordering."""

    def setUp(self):
        test_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, test_dir)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(test_dir)

    @staticmethod
    def _build_coupon(coupon_code: int, price: int) -> dict:
        return {
            'name': f'券{coupon_code}',
            'coupon_code': coupon_code,
            'price': price,
            'end_date': '9999-12-31',
        }

    def test_outputs_are_multiline_and_consistent(self):
        for coupon_by_code in ({}, {24691: self._build_coupon(24691, 100)}):
            with self.subTest(count=len(coupon_by_code)):
                gatherer_coupon.write_coupon_outputs(coupon_by_code, '2026-12-16 02:00:00')

                json_text = Path('coupon.json').read_text(encoding='utf-8')
                js_text = Path('coupon.js').read_text(encoding='utf-8')
                self.assertEqual(js_text, f'window.COUPON_DICT={json_text}')
                self.assertTrue(json_text.startswith('{\n  "coupon_by_code": {'))
                self.assertTrue(json_text.endswith('}\n'))
                parsed = json.loads(json_text)
                self.assertEqual(parsed['count'], len(coupon_by_code))
                self.assertEqual(parsed['last_update'], '2026-12-16 02:00:00')

    def test_outputs_are_sorted_with_mixed_key_types(self):
        coupon_by_code = {
            '30000': self._build_coupon(30000, 200),
            '20000': self._build_coupon(20000, 200),
            25000: self._build_coupon(25000, 200),
            26000: self._build_coupon(26000, 100),
        }

        coupon_list = gatherer_coupon.write_coupon_outputs(coupon_by_code, '')

        parsed = json.loads(Path('coupon.json').read_text(encoding='utf-8'))
        self.assertEqual(list(parsed['coupon_by_code']), ['20000', '25000', '26000', '30000'])
        self.assertEqual(
            [coupon['coupon_code'] for coupon in parsed['coupon_list']],
            [26000, 20000, 25000, 30000],
        )
        self.assertEqual(coupon_list, parsed['coupon_list'])
        self.assertEqual(
            list(parsed['coupon_by_code']['20000']),
            ['name', 'coupon_code', 'price', 'end_date'],
        )

    @patch.object(gatherer_coupon, 'enqueue_new_coupons', return_value=0)
    @patch.object(gatherer_coupon, 'convert_coupon_data')
    @patch.object(gatherer_coupon, 'get_coupon_data', return_value=({'raw': 1}, [2], [2]))
    @patch.object(gatherer_coupon, 'COUPON_RANGES', [['24691', '24693']])
    @patch.object(gatherer_coupon, 'init_delivery_info', MagicMock())
    @patch.object(gatherer_coupon, 'init_session', MagicMock())
    @patch.object(gatherer_coupon.time, 'sleep', MagicMock())
    def test_quick_mode_reads_back_multiline_coupon_js(
        self, mock_get_coupon_data, mock_convert, mock_enqueue
    ):
        existing = self._build_coupon(24692, 100)
        gatherer_coupon.write_coupon_outputs({24692: existing}, '')
        os.mkdir('public')
        shutil.move('coupon.js', 'public/coupon.js')
        new_coupon = self._build_coupon(24691, 100)
        mock_convert.return_value = new_coupon

        gatherer_coupon.query_coupon(quick=True)

        self.assertEqual([call.args[1] for call in mock_get_coupon_data.call_args_list], [24691])
        parsed = json.loads(Path('coupon.json').read_text(encoding='utf-8'))
        self.assertEqual(
            list(parsed['coupon_by_code'].items()),
            [('24691', new_coupon), ('24692', existing)],
        )
        mock_enqueue.assert_called_once_with([new_coupon, existing])


if __name__ == '__main__':
    unittest.main()
