"""Unit tests for gatherer.single."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from gatherer.single import get_single_produce_data, query_single_produce


class TestGetSingleProduceData(unittest.TestCase):
    """Test menu matching and food filtering in get_single_produce_data."""

    @staticmethod
    def _build_menu_response(fried_chicken_title: str) -> dict:
        return {
            'Success': True,
            'Message': 'OK',
            'Data': {
                'Menu': [
                    {'MenuID': 84, 'Title': '熱門優惠'},
                    {'MenuID': 1, 'Title': fried_chicken_title},
                    {'MenuID': 182, 'Title': '漢堡/飯'},
                    {'MenuID': 184, 'Title': '蛋撻'},
                    {'MenuID': 5, 'Title': '點心/飲料'},
                    {'MenuID': 39, 'Title': '早餐'},
                ],
            },
        }

    @staticmethod
    def _build_food_response(menu_id: int) -> dict:
        return {
            'Success': True,
            'Message': 'OK',
            'Data': {
                'Foods': [
                    {
                        'Title': '超值套餐',
                        'Details': [{'Fcode': f'COMBO_{menu_id}', 'Name': '套餐品項'}],
                    },
                    {
                        'Title': '單點',
                        'Details': [{'Fcode': f'SINGLE_{menu_id}', 'Name': f'單點_{menu_id}'}],
                    },
                ],
            },
        }

    def test_matches_menu_titles_with_and_without_whitespace(self):
        for title in ('炸雞/紙包雞', '炸雞/ 紙包雞'):
            with self.subTest(title=title):
                mock_session = MagicMock()
                mock_session.post.return_value.status_code = 200
                mock_session.post.return_value.json.side_effect = [
                    self._build_menu_response(title),
                    self._build_food_response(1),
                    self._build_food_response(182),
                    self._build_food_response(184),
                    self._build_food_response(5),
                    self._build_food_response(39),
                ]

                details = get_single_produce_data(mock_session)

                self.assertEqual(
                    [item['Fcode'] for item in details],
                    ['SINGLE_1', 'SINGLE_182', 'SINGLE_184', 'SINGLE_5', 'SINGLE_39'],
                )

    def test_missing_required_menu_raises_value_error(self):
        mock_session = MagicMock()
        mock_session.post.return_value.status_code = 200
        mock_session.post.return_value.json.return_value = {
            'Success': True,
            'Message': 'OK',
            'Data': {
                'Menu': [
                    {'MenuID': 182, 'Title': '漢堡/飯'},
                    {'MenuID': 184, 'Title': '蛋撻'},
                    {'MenuID': 5, 'Title': '點心/飲料'},
                    {'MenuID': 39, 'Title': '早餐'},
                ],
            },
        }

        with self.assertRaisesRegex(ValueError, 'menu not found'):
            get_single_produce_data(mock_session)


class TestQuerySingleProduce(unittest.TestCase):
    """Test single.json and single.js output format."""

    def setUp(self):
        test_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, test_dir)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(test_dir)

    @patch('gatherer.single.init_delivery_info', MagicMock())
    @patch('gatherer.single.init_session', MagicMock())
    @patch('gatherer.single.get_single_produce_data')
    def test_outputs_are_multiline_and_keep_menu_order(self, mock_get_data):
        mock_get_data.return_value = [
            {'Fcode': 'B', 'Name': '蛋撻', 'Upa_Group': 49, 'Nutrition': ''},
            {'Fcode': 'A', 'Name': '炸雞', 'Upa_Group': 69, 'Nutrition': ''},
        ]

        query_single_produce()

        json_text = Path('single.json').read_text(encoding='utf-8')
        js_text = Path('single.js').read_text(encoding='utf-8')
        self.assertEqual(js_text, f'window.SINGLE_DICT={json_text}')
        self.assertTrue(json_text.startswith('{\n  "蛋撻": {\n'))
        self.assertTrue(json_text.endswith('}\n'))
        self.assertEqual(list(json.loads(json_text)), ['蛋撻', '炸雞'])


if __name__ == '__main__':
    unittest.main()
