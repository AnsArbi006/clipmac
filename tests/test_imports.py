import io
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from clipmac import imports
from clipmac.content_policy import facecam_reason, rejection_reason
from clipmac.state import Store


CHANNEL = 'UC' + 'a' * 22
OTHER = 'UC' + 'b' * 22
VALID = {'streams': [{'codec_type': 'video', 'width': 1080, 'height': 1920},
                     {'codec_type': 'audio'}],
         'format': {'duration': '42.5', 'format_name': 'mov,mp4,m4a,3gp,3g2,mj2'}}


class ImportsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = Store(self.root / 'queue.sqlite')
        for target, value in [('RUNTIME', self.root), ('_channel_config', None)]:
            if target == 'RUNTIME':
                p = patch.object(imports, target, value)
            else:
                p = patch.object(imports, target, return_value={'made_for_kids': True})
            p.start();self.addCleanup(p.stop)
        p = patch.object(imports.accounts, 'snapshot', return_value={'items': [
            {'id': CHANNEL, 'connected': True}, {'id': OTHER, 'connected': True}]})
        p.start();self.addCleanup(p.stop)
        p = patch.object(imports, 'probe_import', return_value=VALID)
        self.probe = p.start();self.addCleanup(p.stop)

    def receive(self, data=b'synthetic-video', channel=CHANNEL, **kw):
        return imports.receive(self.store, io.BytesIO(data), len(data), channel,
                               kw.pop('title', 'Finished video'), **kw)

    def assert_clean(self):
        self.assertEqual(list((self.root / 'imports').glob('*.part')), [])
        self.assertEqual(list((self.root / 'clips').glob('*/final.mp4')), [])
        self.assertEqual(self.store.rows(), [])

    def test_atomic_ready_job_and_bound_target_preserve_finished_video(self):
        reply = self.receive(description='#story')
        job = self.store.get(reply['id'])
        self.assertEqual(job['status'], 'ready')
        self.assertEqual(job['target_channel_id'], CHANNEL)
        self.assertEqual(job['clip']['source_kind'], 'manual_import')
        self.assertEqual(job['result']['metadata']['description'], '#story')
        self.assertTrue(job['result']['metadata']['made_for_kids'])
        self.assertTrue(job['result']['imported_final'])
        self.assertEqual(Path(job['result']['file']).read_bytes(), b'synthetic-video')
        self.assertEqual(Path(job['result']['file']).stat().st_mode & 0o777, 0o600)
        self.assertEqual(list((self.root / 'imports').glob('*.part')), [])
        self.assertEqual(rejection_reason(job['clip'], {}), '')
        # Import flag alone never weakens the shared Facecam rule.
        self.assertTrue(facecam_reason(job['result']['render'], {'require_split_facecam': True}))

    def test_duplicate_same_channel_returns_existing_job(self):
        first = self.receive();second = self.receive(title='Changed title')
        self.assertEqual(first['id'], second['id'])
        self.assertTrue(second['duplicate'])
        self.assertEqual(len(self.store.rows()), 1)
        self.assertEqual(len(list((self.root / 'clips').glob('*/final.mp4'))), 1)

    def test_same_file_can_be_deliberately_imported_to_other_channel(self):
        first = self.receive();second = self.receive(channel=OTHER)
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(len(self.store.rows()), 2)

    def test_concurrent_duplicates_insert_only_once(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(lambda _: self.receive(), range(2)))
        self.assertEqual(len(self.store.rows()), 1)
        self.assertEqual(sum(r['duplicate'] for r in replies), 1)
        self.assertEqual(list((self.root / 'imports').glob('*.part')), [])

    def test_invalid_length_does_not_read_stream(self):
        class NeverRead:
            def read(self, n):raise AssertionError('must not read')
        for length in (0, -1, imports.MAX_BYTES + 1, True, '10'):
            with self.subTest(length=length), self.assertRaises(ValueError):
                imports.receive(self.store, NeverRead(), length, CHANNEL, 'Title')
        self.assert_clean()

    def test_no_connected_channel_does_not_accept_file(self):
        with self.assertRaises(ValueError):self.receive(channel='unknown')
        self.assert_clean()

    def test_short_stream_and_probe_failure_cleanup(self):
        with self.assertRaises(ValueError):
            imports.receive(self.store, io.BytesIO(b'x'), 2, CHANNEL, 'Title')
        self.assert_clean()
        self.probe.side_effect = RuntimeError('ffprobe rejected malformed bytes')
        with self.assertRaises(ValueError):self.receive()
        self.assert_clean()

    def test_read_size_is_bounded_and_stops_at_declared_length(self):
        class TrackedStream(io.BytesIO):
            def read(self, n):
                self.last_size = n
                assert n <= imports.CHUNK_BYTES
                return super().read(n)
        stream = TrackedStream(b'videoNEXT-REQUEST')
        imports.receive(self.store, stream, 5, CHANNEL, 'Title')
        self.assertEqual(stream.read(12), b'NEXT-REQUEST')

    def test_video_duration_orientation_and_format_validation(self):
        invalid = [
            {'streams': [{'codec_type': 'audio'}], 'format': VALID['format']},
            {**VALID, 'streams': [{'codec_type': 'video', 'width': 1920, 'height': 1080}]},
            {**VALID, 'streams': [{'codec_type': 'video', 'width': 0, 'height': 1920}]},
            *[{**VALID, 'format': {**VALID['format'], 'duration': value}}
              for value in ('nan', 'inf', '0', '-1', '181')],
            {**VALID, 'format': {**VALID['format'], 'format_name': 'matroska,webm'}},
        ]
        for metadata in invalid:
            with self.subTest(metadata=metadata):
                self.probe.return_value = metadata
                with self.assertRaises(ValueError):self.receive()
                self.assert_clean()

    def test_audio_is_optional_and_reported(self):
        self.probe.return_value = {**VALID, 'streams': VALID['streams'][:1]}
        reply = self.receive()
        self.assertFalse(reply['has_audio'])
        self.assertFalse(self.store.get(reply['id'])['result']['render']['has_audio'])

    def test_metadata_limits(self):
        for title in ('', '  ', 'x' * 101, None, 'bad\0title'):
            with self.subTest(title=title), self.assertRaises(ValueError):self.receive(title=title)
        with self.assertRaises(ValueError):self.receive(description='x' * 4901)
        self.assert_clean()

    def test_failed_transaction_leaves_no_job_or_video(self):
        original = self.store.db
        @contextmanager
        def fails_on_commit():
            with original() as db:
                yield db
                raise sqlite3.OperationalError('synthetic commit failure')
        with patch.object(self.store, 'db', fails_on_commit), self.assertRaises(sqlite3.OperationalError):
            self.receive()
        self.assert_clean()

    def test_missing_failed_import_is_restored_with_same_identity_and_metadata(self):
        first = self.receive(description='#original')
        job = self.store.get(first['id'])
        Path(job['result']['file']).unlink()
        self.store.update(first['id'], 'failed', error='Importdatei fehlt')
        restored = self.receive(title='Do not silently replace', description='#changed')
        self.assertEqual(restored['id'], first['id'])
        self.assertTrue(restored['restored'])
        recovered = self.store.get(first['id'])
        self.assertEqual(recovered['status'], 'ready')
        self.assertEqual(recovered['result']['metadata']['description'], '#original')
        self.assertEqual(Path(recovered['result']['file']).read_bytes(), b'synthetic-video')
        self.assertEqual(len(self.store.rows()), 1)

    def test_missing_final_never_requeues_published_or_ambiguous_import(self):
        first = self.receive()
        Path(self.store.get(first['id'])['result']['file']).unlink()
        for status in ['published', 'uploaded_private', 'uploading', 'upload_unknown', 'skipped', 'policy_blocked']:
            with self.subTest(status=status):
                self.store.update(first['id'], status)
                reply = self.receive()
                self.assertEqual(reply['status'], status)
                self.assertNotIn('restored', reply)
                self.assertFalse(Path(self.store.get(first['id'])['result']['file']).exists())

    def test_reported_missing_failed_import_stays_blocked(self):
        first = self.receive()
        Path(self.store.get(first['id'])['result']['file']).unlink()
        self.store.update(first['id'], 'failed')
        self.store.add_report(first['id'], 'Wrong edit', None, {})
        reply = self.receive()
        self.assertEqual(reply['status'], 'failed')
        self.assertNotIn('restored', reply)


class ImportProbeTests(unittest.TestCase):
    def test_probe_forces_local_mp4_demuxer_and_bounds_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'synthetic.part'
            file.write_bytes(b'\x00\x00\x00\x18ftypisom')
            with patch.object(imports.media, 'binary', return_value='ffprobe'), patch.object(imports.media, 'run') as run:
                run.return_value.stdout = json.dumps(VALID)
                self.assertEqual(imports.probe_import(file), VALID)
            command = run.call_args.args[0]
            self.assertEqual(command[command.index('-protocol_whitelist') + 1], 'file,pipe')
            self.assertEqual(command[command.index('-f') + 1], 'mov')
            self.assertEqual(run.call_args.kwargs['timeout'], 30)

    def test_playlist_rejected_before_ffprobe(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'playlist.part'
            file.write_bytes(b'#EXTM3U\nhttps://example.com/video.ts')
            with patch.object(imports.media, 'run') as run, self.assertRaises(ValueError):
                imports.probe_import(file)
            run.assert_not_called()
