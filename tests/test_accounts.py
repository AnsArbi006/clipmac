import json
import stat
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from clipmac import accounts, publisher, state

A = 'UC' + 'a' * 22
B = 'UC' + 'b' * 22
C = 'UC' + 'c' * 22


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for target, value in [('clipmac.state.RUNTIME', self.root), ('clipmac.accounts.RUNTIME', self.root),
                              ('clipmac.accounts.DEVELOPMENT', False)]:
            p = patch(target, value); p.start(); self.addCleanup(p.stop)
        state.atomic_json(self.root / 'settings.json', {'channel_id': '', 'channel_title': ''})

    def token(self, marker):
        return {'refresh_token': 'synthetic-' + marker, 'token': 'synthetic-access-' + marker}

    def legacy(self):
        state.atomic_json(self.root / 'settings.json', {'channel_id': A, 'channel_title': 'Original'})
        state.atomic_json(self.root / 'credentials/youtube_token.json', self.token('legacy'), private=True)

    def test_additional_account_does_not_retarget_active_channel(self):
        accounts.register(A, 'First', self.token('a'))
        accounts.register(B, 'Second', self.token('b'))
        self.assertEqual(state.settings()['channel_id'], A)
        self.assertNotEqual(accounts.token_path(A).read_text(), accounts.token_path(B).read_text())
        accounts.activate(B)
        self.assertEqual(state.settings()['channel_id'], B)
        self.assertEqual(accounts.snapshot()['active_id'], B)

    def test_legacy_migration_is_idempotent_and_never_overwrites_new_credentials(self):
        self.legacy(); accounts.ensure_legacy()
        before = accounts.token_path(A).read_text()
        accounts.ensure_legacy()
        self.assertEqual(accounts.token_path(A).read_text(), before)
        accounts.register(A, 'Renamed', self.token('renewed'))
        accounts.ensure_legacy()
        self.assertEqual(json.loads(accounts.token_path(A).read_text()), self.token('renewed'))
        self.assertEqual(stat.S_IMODE(accounts.token_path(A).stat().st_mode), 0o600)
        self.assertTrue((self.root / 'credentials/youtube_token.json').exists())

    def test_unknown_active_id_cannot_receive_the_old_token(self):
        self.legacy(); accounts.ensure_legacy()
        state.atomic_json(self.root / 'settings.json', {'channel_id': C})
        accounts.ensure_legacy()
        self.assertFalse(accounts.token_path(C).exists())

    def test_snapshot_contains_no_credentials_or_paths(self):
        accounts.register(A, 'First', self.token('private'))
        snapshot = accounts.snapshot()
        self.assertEqual(set(snapshot['items'][0]), {'id', 'title', 'active', 'connected', 'connected_at'})
        encoded = json.dumps(snapshot)
        self.assertNotIn('synthetic-private', encoded)
        self.assertNotIn('refresh_token', encoded)
        self.assertNotIn(str(self.root), encoded)

    def test_missing_token_does_not_activate(self):
        accounts.register(A, 'First', self.token('a'))
        accounts.register(B, 'Second', self.token('b'))
        accounts.token_path(B).unlink()
        with self.assertRaises(ValueError): accounts.activate(B)
        self.assertEqual(state.settings()['channel_id'], A)
        self.assertFalse(next(x for x in accounts.snapshot()['items'] if x['id'] == B)['connected'])

    def test_channel_path_validation_prevents_traversal(self):
        for invalid in ['../../outside', '', 'UC' + 'a'*23, None]:
            with self.assertRaises(ValueError): accounts.token_path(invalid)

    def test_development_snapshot_never_creates_credentials(self):
        with patch.object(accounts, 'DEVELOPMENT', True):
            self.assertEqual(accounts.snapshot()['items'], [])
        self.assertFalse((self.root / 'credentials').exists())

    def google_modules(self, channel):
        credential = MagicMock(expired=False, valid=True)
        credential.to_json.return_value = json.dumps(self.token('refreshed'))
        factory = MagicMock(); factory.from_authorized_user_file.return_value = credential
        service = MagicMock()
        service.channels.return_value.list.return_value.execute.return_value = {'items': [{'id': channel}]}
        build = MagicMock(return_value=service)
        http = MagicMock(); http.redirect_codes = frozenset({301, 308})
        authorized = MagicMock(return_value=MagicMock())
        modules = {
            'httplib2': types.SimpleNamespace(Http=MagicMock(return_value=http)),
            'google_auth_httplib2': types.SimpleNamespace(AuthorizedHttp=authorized, Request=MagicMock()),
            'google.oauth2.credentials': types.SimpleNamespace(Credentials=factory),
            'googleapiclient.discovery': types.SimpleNamespace(build=build),
            'google.auth.exceptions': types.SimpleNamespace(RefreshError=type('RefreshError', (Exception,), {})),
        }
        return modules, factory, credential, http, service

    def test_channel_service_uses_only_requested_account_and_preserves_upload_transport(self):
        accounts.register(A, 'First', self.token('a')); accounts.register(B, 'Second', self.token('b'))
        modules, factory, credential, http, service = self.google_modules(B)
        with patch.dict('sys.modules', modules):
            self.assertIs(publisher.service_for_channel(B), service)
        factory.from_authorized_user_file.assert_called_once_with(str(accounts.token_path(B)), publisher.SCOPES)
        self.assertNotIn(308, http.redirect_codes)
        modules['httplib2'].Http.assert_called_once_with(timeout=30)
        self.assertEqual(state.settings()['channel_id'], A)

    def test_remote_identity_mismatch_fails_closed(self):
        accounts.register(A, 'First', self.token('a'))
        modules, *_ = self.google_modules(B)
        with patch.dict('sys.modules', modules), self.assertRaisesRegex(RuntimeError, 'Zielkanal'):
            publisher.service_for_channel(A)

    def test_refresh_writes_only_requested_channel(self):
        accounts.register(A, 'First', self.token('a')); accounts.register(B, 'Second', self.token('b'))
        before = accounts.token_path(A).read_text()
        modules, _, credential, _, _ = self.google_modules(B)
        credential.expired = True
        with patch.dict('sys.modules', modules): publisher.service_for_channel(B)
        self.assertEqual(accounts.token_path(A).read_text(), before)
        self.assertEqual(json.loads(accounts.token_path(B).read_text()), self.token('refreshed'))

    def test_connect_adds_account_without_changing_active_target(self):
        accounts.register(A, 'First', self.token('a'))
        client = self.root / 'synthetic-client.json'; client.write_text('{}')
        modules, _, credentials, _, service = self.google_modules(B)
        credentials.to_json.return_value = json.dumps(self.token('oauth-b'))
        service.channels.return_value.list.return_value.execute.return_value = {'items': [{'id': B, 'snippet': {'title': 'Second'}}]}
        flow = MagicMock(); flow.run_local_server.return_value = credentials
        flow_type = MagicMock(); flow_type.from_client_secrets_file.return_value = flow
        modules['google_auth_oauthlib.flow'] = types.SimpleNamespace(InstalledAppFlow=flow_type)
        with patch.dict('sys.modules', modules), patch.object(publisher, 'CLIENT', client):
            self.assertEqual(publisher.connect(), 'Second')
        self.assertEqual(state.settings()['channel_id'], A)
        self.assertTrue(accounts.token_path(B).exists())
        args = flow.run_local_server.call_args.kwargs
        self.assertEqual(args['prompt'], 'select_account consent')
        self.assertEqual(args['timeout_seconds'], 180)

    def test_actions_are_blocked_in_development_before_any_dependency(self):
        with patch('clipmac.environment.DEVELOPMENT', True):
            for action in [publisher.connect, lambda: accounts.register(A, 'First', self.token('a')),
                           lambda: accounts.activate(A), lambda: publisher.service_for_channel(A),
                           lambda: publisher.upload(None, {}), lambda: publisher.save_client({})]:
                with self.assertRaisesRegex(RuntimeError, 'Entwicklungsmodus'): action()
        self.assertFalse((self.root / 'credentials').exists())
