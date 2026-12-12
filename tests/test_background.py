import io
import unittest
from unittest.mock import patch

from clipmac import background


class BackgroundStartTests(unittest.TestCase):
    def test_waits_until_local_model_server_is_ready(self):
        with patch.object(background, 'urlopen', side_effect=[OSError('starting'), io.StringIO('{"models": []}')]) as request, \
                patch.object(background.time, 'sleep') as sleep:
            background.wait_for_models()
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_unreachable_or_invalid_response_does_not_launch_worker(self):
        for response in (OSError('offline'), io.StringIO('{"error": "starting"}')):
            with self.subTest(response=type(response).__name__), \
                    patch.object(background, 'urlopen', side_effect=[response] if isinstance(response, Exception) else None,
                                 return_value=response), \
                    patch.object(background.time, 'monotonic', side_effect=[0, 61]), \
                    patch.object(background.os, 'execv') as execute, \
                    patch.object(background, 'require_live'):
                with self.assertRaises(RuntimeError):
                    background.main()
                execute.assert_not_called()

    def test_development_guard_precedes_all_runtime_actions(self):
        with patch.object(background, 'require_live', side_effect=RuntimeError('development')), \
                patch.object(background, 'wait_for_models') as models, \
                patch.object(background.os, 'execv') as execute:
            with self.assertRaises(RuntimeError):
                background.main()
            models.assert_not_called()
            execute.assert_not_called()
