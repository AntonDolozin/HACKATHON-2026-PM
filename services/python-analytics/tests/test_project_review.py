import csv
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen

from analytics_service.__main__ import make_analytics_server
from analytics_service.dataset_catalog import build_request, discover
from analytics_service.llm import StubLlmClient, get_llm_client
from analytics_service.models import AnalysisRequest
from analytics_service.settings import Settings
from analytics_service.tabular import dataset_metadata
from scripts import prediction


class ProjectReviewTest(unittest.TestCase):
    def test_catalog_ids_are_unique_and_preserve_csv_name(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('table.csv', 'table.parquet', 'table__parquet.csv'):
                (root / name).write_text('x,target\n1,0\n2,1\n', encoding='utf-8')
            items = discover(root)
            self.assertEqual(3, len({item.id for item in items}))
            self.assertEqual('table.csv', next(item.file for item in items if item.id == 'table'))
            self.assertTrue(next(item.supported for item in items if item.id == 'table__parquet'))

    def test_reserved_column_characters_survive_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = 'profit;net=income%'
            with (root / 'table.csv').open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['signal', target, 'note'])
                for i in range(40):
                    signal = (i % 7) ** 2 + i * .013
                    writer.writerow([signal, signal * 2 + .1, 'first\nsecond'])
            self.assertEqual(40, discover(root)[0].rows)
            payload = build_request('table', target=target, root=root)
            data = AnalysisRequest.model_validate(payload).data
            self.assertEqual(target, dataset_metadata(data.sources[0])['target'])
            self.assertEqual(target, prediction._dataset_target(data.sources))
            result = prediction.run(data, use_llm=False, use_ml=False)
            self.assertEqual('completed', result.status)

    def test_legacy_percent_metadata_is_not_decoded(self):
        source = SimpleNamespace(description='dataset:table;target=margin%20;timestamp=synthetic')
        self.assertEqual('margin%20', dataset_metadata(source)['target'])

    def test_blank_groq_keys_use_stub(self):
        for key in ('', '   '):
            config = Settings(_env_file=None, llm_provider='groq', groq_api_key=key)
            self.assertIsInstance(get_llm_client(config), StubLlmClient)

    def test_slow_request_does_not_block_health_and_reports_threading(self):
        entered, release = threading.Event(), threading.Event()
        def app(environ, start_response):
            if environ['PATH_INFO'] == '/slow':
                entered.set()
                release.wait(5)
            start_response('200 OK', [('Content-Type', 'text/plain')])
            return [str(environ['wsgi.multithread']).encode()]
        with make_analytics_server('127.0.0.1', 0, app) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            def fetch(path):
                with urlopen(base + path, timeout=2) as response:
                    return response.read()
            try:
                with ThreadPoolExecutor() as pool:
                    pending = pool.submit(fetch, '/slow')
                    self.assertTrue(entered.wait(1))
                    try:
                        self.assertEqual(b'True', fetch('/health'))
                    finally:
                        release.set()
                    self.assertEqual(b'True', pending.result())
            finally:
                release.set()
                server.shutdown()
                thread.join(2)
