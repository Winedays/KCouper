"""Unit tests for script/utils.py."""

import logging
import unittest

import utils


class TestGetLogger(unittest.TestCase):
    """Test logger levels and handler configuration."""

    def test_logger_levels_and_handlers(self):
        logger = utils.LOG
        self.assertEqual(logger.name, 'kcouper')
        self.assertEqual(logger.level, logging.DEBUG)
        self.assertFalse(logger.propagate)

        file_handlers = [
            h for h in logger.handlers if isinstance(h, logging.FileHandler)
        ]
        stream_handlers = [
            h for h in logger.handlers
            if type(h) is logging.StreamHandler  # pylint: disable=unidiomatic-typecheck
        ]

        self.assertEqual(len(file_handlers), 1)
        self.assertEqual(file_handlers[0].level, logging.DEBUG)
        self.assertEqual(len(stream_handlers), 1)
        self.assertEqual(stream_handlers[0].level, logging.INFO)


if __name__ == '__main__':
    unittest.main()
