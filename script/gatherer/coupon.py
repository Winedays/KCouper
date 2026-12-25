import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

from notifier.storage import enqueue_new_coupons
from utils import LOG, api_caller, get_date, init_delivery_info, init_session


SHOP_CODE = os.getenv('SHOP_CODE')
COUPON_RANGES = (
    _cs.strip().split('-')
    for _cs in os.getenv('COUPON_RANGES').split(',')
)
EXCLUDE_NAMES = frozenset(
    _name.strip()
    for _name in os.getenv('EXCLUDE_NAMES', '').split(',')
)
INACTIVE_PERIOD_MSG = '您輸入的代碼非活動期間，謝謝!'
INVALID_TIME_MSG = '非兌換時段'


def normalize_name(name: str) -> str:
    if name.startswith('(') and name.endswith(')'):
        name = name[1:-1].strip()
    return name


def convert_coupon_data(data: dict, coupon_code: str, meal_periods: list, order_types: list):
    try:
        detail = data['FoodDetail']
    except KeyError:
        LOG.error('food detail not found in data=%r', data)
        raise
    if len(detail) != 1:
        LOG.error('unknown food detail format, detail=%r', detail)
        raise ValueError(f'unknown food detail format, {detail=}')
    detail = detail[0]

    # food details
    items = []
    price = detail['Original_Price']
    for food in detail['Details']:
        main_item = food['MList'][0]
        main_name = normalize_name(main_item['Name'])
        if main_name in EXCLUDE_NAMES:
            continue
        item = {
            'name': main_name,
            'count': food['MinCount'],
            'addition_price': main_item['AddPrice'],
            'flavors': [],
        }
        price += main_item['MListPrice'] * food['MinCount']
        for flavor in food['MList'][1:]:
            flavor_name = normalize_name(flavor['Name'])
            if flavor_name in EXCLUDE_NAMES:
                continue
            item['flavors'].append({
                'name': flavor_name,
                'addition_price': flavor['AddPrice'],
            })
        items.append(item)

    return {
        'name': detail['Name'],
        'product_code': detail['Fcode'],
        'coupon_code': coupon_code,
        'price': price,
        'items': items,
        'start_date': get_date(detail['StartDate']),
        'end_date': get_date(detail['EndDate']),
        'meal_periods': meal_periods or [],
        'order_types': order_types,
    }


def _check_coupon_product(
    session: requests.Session,
    coupon_code: str,
    date: str,
    order_type: int,
    period: int,
) -> tuple[bool, str]:
    resp = api_caller(
        session,
        'https://olo-api.kfcclub.com.tw/customer/v1/checkCouponProduct',
        {
            'orderDate': date,
            'orderType': f'{order_type}',
            'mealPeriod': f'{period}',
            'shopCode': SHOP_CODE,
            'couponCode': coupon_code,
            'memberId': '',
        },
        'check voucher valid',
    )
    if resp.get('Message') == 'OK' and resp.get('Success') is True:
        return True, ''
    return False, resp.get('Message') or ''


def _probe_order_type_periods(
    session: requests.Session,
    coupon_code: str,
    date: str,
    order_type: int,
) -> tuple[list[int], set[str], bool]:
    valid_periods = []
    fail_messages = set()
    for period in range(1, 6):
        is_valid, msg = _check_coupon_product(session, coupon_code, date, order_type, period)
        if is_valid:
            valid_periods.append(period)
        else:
            fail_messages.add(msg)
            if msg == INACTIVE_PERIOD_MSG:
                return [], fail_messages, True
    return valid_periods, fail_messages, False


def _resolve_periods_and_order_types(
    session: requests.Session,
    coupon_code: str,
    date: str,
) -> tuple[list[int], list[int], set[str]]:
    valid_periods, fail_messages, is_inactive = _probe_order_type_periods(
        session, coupon_code, date, 2
    )
    if is_inactive:
        return [], [], fail_messages

    if valid_periods:
        delivery_ok, _ = _check_coupon_product(session, coupon_code, date, 1, valid_periods[0])
        return valid_periods, [1, 2] if delivery_ok else [2], fail_messages

    if fail_messages == {INVALID_TIME_MSG}:
        return [], [], fail_messages

    delivery_periods, delivery_fails, delivery_inactive = _probe_order_type_periods(
        session, coupon_code, date, 1
    )
    fail_messages |= delivery_fails
    if delivery_inactive or not delivery_periods:
        return [], [], fail_messages
    return delivery_periods, [1], fail_messages


def get_coupon_data(session: requests.Session, coupon_code: str):
    resp = api_caller(
        session,
        'https://olo-api.kfcclub.com.tw/customer/v1/getEVoucherAPI',
        {
            'voucherNo': coupon_code,
            'phone': '',
            'memberId': '',
            'orderType': '2',
            'mealPeriod': '3',
            'shopCode': SHOP_CODE,
        },
        'get voucher info',
    )
    # { "Success": true, "Message": "OK", "Data": { "itemType": "I", "amount": null, "productCode": "TA5484", "balance": null, "discountAmount": null, "voucherType": "C", "voucherId": "5575", "version": "6", "voucherCode": "24693", "productName": "24693-中華電信歡迎" } }
    msg = resp.get('Message', '')
    if msg == '無效的票劵' or msg.startswith('此優惠代碼目前無法使用'):
        LOG.debug('coupon code(%s) is invalid, message: %s', coupon_code, msg)
        return None, [], []
    if msg != 'OK' or not resp.get('Success'):
        msg = f'get voucher info response error, coupon code {coupon_code}, json: {resp}'
        LOG.error(msg)
        raise Exception(msg)

    try:
        product_code = resp['Data']['productCode']
    except KeyError:
        LOG.error('get product code error: coupon code: %s, json: %s', coupon_code, resp)
        return None, [], []

    date = datetime.now(timezone(timedelta(hours=8))).strftime('%Y/%m/%d')
    valid_periods, order_types, fail_messages = _resolve_periods_and_order_types(
        session, coupon_code, date
    )
    if not valid_periods:
        LOG.debug(
            'coupon code(%s) is invalid in all periods '
            '(product_code=%s, date=%s, messages=%s)',
            coupon_code, product_code, date, sorted(fail_messages),
        )
        return None, [], []

    food_data = None
    query_order_type = 2 if 2 in order_types else 1

    for period in list(valid_periods):
        resp = api_caller(
            session,
            'https://olo-api.kfcclub.com.tw/menu/v1/GetQueryFoodDetail',
            {
                'shopcode': SHOP_CODE,
                'fcode': product_code,
                'menuid': '',
                'mealperiod': f'{period}',
                'ordertype': f'{query_order_type}',
                'orderdate': date,
            },
            'get voucher food',
        )
        if resp.get('Message') != 'OK' or not resp.get('Success'):
            msg = f'get voucher food response error, json: {resp}'
            LOG.error(msg)
            raise Exception(msg)

        data = resp.get('Data')
        if data is not None:
            food_data = data
            break

        valid_periods.remove(period)

    if not food_data or not valid_periods:
        LOG.debug(
            'coupon code(%s) is invalid '
            '(food detail is null for all periods, product_code=%s, date=%s)',
            coupon_code, product_code, date,
        )
        return None, [], []

    return food_data, sorted(valid_periods), order_types


def write_coupon_outputs(coupon_by_code: dict, last_update: str) -> list[dict]:
    """Write sorted, multi-line coupon.json and coupon.js, and return the sorted coupon list."""
    # Quick mode mixes str keys (loaded from coupon.js) with int keys (newly scraped)
    sorted_coupon_by_code = dict(sorted(coupon_by_code.items(), key=lambda x: int(x[0])))
    coupon_list = sorted(
        sorted_coupon_by_code.values(),
        key=lambda x: (x['price'], x['coupon_code']),
    )
    coupon_dict = {
        'coupon_by_code': sorted_coupon_by_code,
        'coupon_list': coupon_list,
        'count': len(coupon_list),
        'last_update': last_update,
    }
    j_str = json.dumps(coupon_dict, ensure_ascii=False, indent=2)

    with open('coupon.json', 'w', encoding='utf-8') as fp:
        fp.write(f'{j_str}\n')

    with open('coupon.js', 'w', encoding='utf-8') as fp:
        fp.write(f'window.COUPON_DICT={j_str}\n')

    return coupon_list


def query_coupon(quick=False):
    session = init_session()
    init_delivery_info(session)
    coupon_by_code = {}
    if quick:
        with open('public/coupon.js', 'r', encoding='utf-8') as fp:
            content = fp.read()
        json_str = content[len('window.COUPON_DICT='):].strip()
        old_dict = json.loads(json_str)
        coupon_by_code = old_dict.get('coupon_by_code', {})

    today = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
    for r in COUPON_RANGES:
        start = int(r[0])
        end = int(r[1])
        for coupon_code in range(start, end):
            coupon_code_str = str(coupon_code)
            if coupon_code_str in coupon_by_code:
                end_date = coupon_by_code[coupon_code_str]['end_date']
                if end_date < today:
                    coupon_by_code.pop(coupon_code_str)
                    LOG.info('removing expired coupon %d', coupon_code)
                else:
                    LOG.info('skipping existing coupon %d', coupon_code)
                continue

            LOG.info('getting coupon %d...', coupon_code)
            try:
                data, meal_periods, order_types = get_coupon_data(session, coupon_code)
            except (KeyError, ValueError) as e:
                LOG.error(str(e))
                continue
            if not data:
                continue

            try:
                food_data = convert_coupon_data(data, coupon_code, meal_periods, order_types)
            except (KeyError, ValueError) as e:
                LOG.error(str(e))
                continue
            if food_data:
                coupon_by_code[coupon_code] = food_data
                LOG.info(
                    'got coupon %d: %s (price=%d)',
                    coupon_code, food_data['name'], food_data['price'],
                )
            time.sleep(0.3)
        time.sleep(30)

    utc_plus_eight_time = datetime.now(timezone.utc) + timedelta(hours=8)
    coupon_list = write_coupon_outputs(
        coupon_by_code,
        utc_plus_eight_time.strftime('%Y-%m-%d %H:%M:%S'),
    )

    added = enqueue_new_coupons(coupon_list)
    LOG.info('Enqueued %d new coupon(s) for notification.', added)

