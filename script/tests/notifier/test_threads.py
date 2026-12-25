"""Unit tests for Threads notification publisher module."""

import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from notifier.threads import (
    ThreadsFatalError,
    create_threads_container,
    process_pending_queue,
    publish_coupon_to_threads,
    publish_threads_container,
)


class TestNotifierThreads(unittest.TestCase):
    """Test suite for Threads publisher functionality."""

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    def test_create_threads_container_success(self):
        mock_session = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'id': 'container_123'}
        mock_session.post.return_value = mock_resp

        container_id = create_threads_container(mock_session, 'Test text')
        self.assertEqual(container_id, 'container_123')
        mock_session.post.assert_called_once_with(
            'https://graph.threads.net/v1.0/user_1/threads',
            data={
                'media_type': 'TEXT',
                'text': 'Test text',
                'topic_tag': '肯德基優惠',
                'access_token': 'token_1',
            },
            timeout=30,
        )

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    def test_create_threads_container_failure(self):
        mock_session = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = 'Bad request'
        mock_session.post.return_value = mock_resp

        with self.assertRaises(RuntimeError):
            create_threads_container(mock_session, 'Test text')

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    def test_publish_threads_container_success(self):
        mock_session = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'id': 'post_456'}
        mock_session.post.return_value = mock_resp

        post_id = publish_threads_container(mock_session, 'container_123')
        self.assertEqual(post_id, 'post_456')

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    def test_publish_threads_container_failure(self):
        mock_session = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = 'Server error'
        mock_session.post.return_value = mock_resp

        with self.assertRaises(RuntimeError):
            publish_threads_container(mock_session, 'container_123')

    def test_publish_coupon_dry_run_does_not_call_api(self):
        mock_session = MagicMock()
        coupon = {'coupon_code': 24693, 'name': 'Test', 'price': 100}
        success = publish_coupon_to_threads(
            coupon, dry_run=True, session=mock_session
        )
        self.assertTrue(success)
        mock_session.post.assert_not_called()

    @patch('notifier.threads.THREADS_USER_ID', None)
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', None)
    def test_publish_coupon_missing_credentials(self):
        coupon = {'coupon_code': 24693, 'name': 'Test', 'price': 100}
        with self.assertRaises(ThreadsFatalError):
            publish_coupon_to_threads(coupon)

    def test_api_error_classification(self):
        cases = [
            (code, True) for code in (3, 4, 10, 17, 102, 190, 200, 299, 341, 368, 613)
        ] + [(code, False) for code in (1, 2, 199, 300, 506, 1609005)]
        for call in (create_threads_container, publish_threads_container):
            for code, is_fatal in cases:
                with self.subTest(call=call.__name__, code=code):
                    session = MagicMock()
                    session.post.return_value.status_code = 400
                    session.post.return_value.text = 'error body'
                    session.post.return_value.json.return_value = {'error': {'code': code}}
                    with self.assertLogs('kcouper', level='ERROR') as logs:
                        with self.assertRaises(RuntimeError) as ctx:
                            call(session, 'value')
                    self.assertIn('status=400, body=error body', logs.output[0])
                    self.assertEqual(isinstance(ctx.exception, ThreadsFatalError), is_fatal)

    def test_api_error_unparseable_body_is_not_fatal(self):
        session = MagicMock()
        resp = session.post.return_value
        resp.status_code = 502
        for body in ({}, [], {'error': None}, {'error': 'text'}, ValueError('not json')):
            with self.subTest(body=body):
                resp.json.side_effect = [body]
                with self.assertRaises(RuntimeError) as ctx:
                    create_threads_container(session, 'value')
                self.assertNotIsInstance(ctx.exception, ThreadsFatalError)

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    @patch('notifier.threads.create_threads_container', side_effect=ThreadsFatalError('expired'))
    def test_publish_coupon_propagates_fatal_error(self, _mock_create):
        with self.assertRaises(ThreadsFatalError):
            publish_coupon_to_threads({'coupon_code': 24693, 'name': 'Test', 'price': 100})

    @patch('notifier.threads.THREADS_USER_ID', 'user_1')
    @patch('notifier.threads.THREADS_ACCESS_TOKEN', 'token_1')
    @patch('notifier.threads.publish_threads_container')
    @patch('notifier.threads.create_threads_container')
    def test_publish_coupon_success_calls_api(self, mock_create, mock_publish):
        mock_create.return_value = 'container_999'
        mock_publish.return_value = 'post_888'

        coupon = {'coupon_code': 24693, 'name': 'Test', 'price': 100}
        success = publish_coupon_to_threads(coupon)
        self.assertTrue(success)
        mock_create.assert_called_once()
        mock_publish.assert_called_once()

    @patch('notifier.threads.load_pending_queue', return_value=[])
    def test_process_pending_queue_empty(self, _mock_load):
        result = process_pending_queue()
        self.assertEqual(result['total'], 0)
        self.assertEqual(result['success_count'], 0)

    @patch('notifier.threads.POST_INTERVAL', 0.0)
    @patch('notifier.threads.save_pending_queue')
    @patch('notifier.threads.save_notified_codes')
    @patch('notifier.threads.load_notified_codes', return_value=set())
    @patch('notifier.threads.load_pending_queue')
    @patch('notifier.threads.publish_coupon_to_threads')
    def test_process_pending_queue_updates_history_and_queue(
        self, mock_publish, mock_load_q, _mock_load_n, mock_save_n, mock_save_q
    ):
        mock_publish.return_value = True
        mock_load_q.return_value = [
            {'coupon_code': 24693, 'name': 'Coupon 1', 'price': 100},
            {'coupon_code': 24694, 'name': 'Coupon 2', 'price': 200},
        ]

        result = process_pending_queue(dry_run=False)
        self.assertEqual(result['success_count'], 2)
        self.assertEqual(result['failed_count'], 0)

        mock_save_n.assert_called_once_with({24693, 24694})
        mock_save_q.assert_called_once_with([])

    @patch('notifier.threads.POST_INTERVAL', 0.0)
    @patch('notifier.threads.save_pending_queue')
    @patch('notifier.threads.save_notified_codes')
    @patch('notifier.threads.load_notified_codes', return_value=set())
    @patch('notifier.threads.load_pending_queue')
    @patch('notifier.threads.publish_coupon_to_threads')
    def test_process_pending_queue_partial_failure(
        self, mock_publish, mock_load_q, _mock_load_n, mock_save_n, mock_save_q
    ):
        def side_effect(coupon, dry_run=False, session=None):
            return coupon.get('coupon_code') == 24693

        mock_publish.side_effect = side_effect
        mock_load_q.return_value = [
            {'coupon_code': 24693, 'name': 'Coupon 1', 'price': 100},
            {'coupon_code': 24694, 'name': 'Coupon 2', 'price': 200},
        ]

        result = process_pending_queue(dry_run=False)
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['success_count'], 1)
        self.assertEqual(result['failed_count'], 1)
        self.assertEqual(result['remaining_count'], 1)

        mock_save_n.assert_called_once_with({24693})
        mock_save_q.assert_called_once_with([{'coupon_code': 24694, 'name': 'Coupon 2', 'price': 200}])

    @patch('notifier.threads.save_pending_queue')
    @patch('notifier.threads.save_notified_codes')
    @patch('notifier.threads.load_notified_codes', return_value=set())
    @patch('notifier.threads.load_pending_queue')
    def test_process_pending_queue_dry_run_keeps_state(
        self, mock_load_q, _mock_load_n, mock_save_n, mock_save_q
    ):
        mock_load_q.return_value = [
            {'coupon_code': 24693, 'name': 'Coupon 1', 'price': 100},
            {'coupon_code': 24694, 'name': 'Coupon 2', 'price': 200},
        ]

        result = process_pending_queue(dry_run=True)
        self.assertEqual(result['success_count'], 2)
        self.assertEqual(result['remaining_count'], 2)

        mock_save_n.assert_not_called()
        mock_save_q.assert_not_called()

    @patch('notifier.threads.time.sleep')
    @patch('notifier.threads.save_pending_queue')
    @patch('notifier.threads.save_notified_codes')
    @patch('notifier.threads.load_notified_codes', return_value=set())
    @patch('notifier.threads.load_pending_queue')
    @patch('notifier.threads.publish_coupon_to_threads')
    def test_process_pending_queue_fatal_error_saves_state_and_raises(
        self, mock_publish, mock_load_q, _mock_load_n, mock_save_n, mock_save_q, mock_sleep
    ):
        queue = [{'coupon_code': code} for code in (1, 2, 3, 4)]
        mock_load_q.return_value = queue
        mock_publish.side_effect = [True, False, ThreadsFatalError('expired')]

        with self.assertRaises(ThreadsFatalError):
            process_pending_queue()

        self.assertEqual(mock_publish.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        mock_save_n.assert_called_once_with({1})
        mock_save_q.assert_called_once_with(queue[1:])


class TestProcessPendingQueueExpired(unittest.TestCase):
    """Test suite for skipping expired coupons."""

    # 2026-12-26 00:30 in Taiwan, still 2026-12-25 in UTC
    NOW = datetime(2026, 12, 25, 16, 30, tzinfo=timezone.utc)
    EXPIRED = {'coupon_code': 1, 'end_date': '2026-12-25'}
    ENDS_TODAY = {'coupon_code': 2, 'end_date': '2026-12-26'}
    NO_END_DATE = {'coupon_code': 3}

    def setUp(self):
        def start(name, **kwargs):
            patcher = patch(f'notifier.threads.{name}', **kwargs)
            self.addCleanup(patcher.stop)
            return patcher.start()

        start('datetime').now.side_effect = self.NOW.astimezone
        start('load_notified_codes', return_value={9})
        self.load_queue = start('load_pending_queue')
        self.save_notified = start('save_notified_codes')
        self.save_queue = start('save_pending_queue')
        self.publish = start('publish_coupon_to_threads', return_value=True)
        self.sleep = start('time.sleep')

    def test_expired_coupon_is_dropped_and_recorded(self):
        self.load_queue.return_value = [self.ENDS_TODAY, self.NO_END_DATE, self.EXPIRED]
        result = process_pending_queue()

        published = [call.args[0] for call in self.publish.call_args_list]
        self.assertEqual(published, [self.ENDS_TODAY, self.NO_END_DATE])
        self.assertEqual(self.sleep.call_count, 1)
        self.save_notified.assert_called_once_with({1, 2, 3, 9})
        self.save_queue.assert_called_once_with([])
        self.assertEqual(result['total'], 3)
        self.assertEqual(result['success_count'], 2)
        self.assertEqual(result['failed_count'], 0)

    def test_all_expired_clears_queue_without_publishing(self):
        self.load_queue.return_value = [self.EXPIRED]
        process_pending_queue()

        self.publish.assert_not_called()
        self.save_notified.assert_called_once_with({1, 9})
        self.save_queue.assert_called_once_with([])

    def test_fatal_error_still_records_expired_coupon(self):
        self.load_queue.return_value = [self.EXPIRED, self.ENDS_TODAY, self.NO_END_DATE]
        self.publish.side_effect = ThreadsFatalError('expired token')
        with self.assertRaises(ThreadsFatalError):
            process_pending_queue()

        self.save_notified.assert_called_once_with({1, 9})
        self.save_queue.assert_called_once_with([self.ENDS_TODAY, self.NO_END_DATE])

    def test_dry_run_skips_expired_coupon_without_saving(self):
        self.load_queue.return_value = [self.EXPIRED, self.ENDS_TODAY]
        result = process_pending_queue(dry_run=True)

        self.assertEqual(self.publish.call_count, 1)
        self.assertEqual(result['remaining_count'], 2)
        self.save_notified.assert_not_called()
        self.save_queue.assert_not_called()


if __name__ == '__main__':
    unittest.main()
