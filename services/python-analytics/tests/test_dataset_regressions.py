"""Counterexamples from the dataset audit, including negative controls."""
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analytics_service.api import create_application
from analytics_service.dataset_catalog import build_request, discover, DatasetError, _sample
from analytics_service.models import AnalysisRequest
from analytics_service.service import ScriptService, Operation
from analytics_service.settings import Settings
from scripts import dataset_diagnosis as dd


class DatasetRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.service = ScriptService(Settings(_env_file=None, mode='live', llm_provider='stub', ml_enabled=False))

    def tearDown(self):
        self.temp.cleanup()

    def request(self, frame, target='price', **kwargs):
        frame.to_csv(self.root / 'table.csv', index=False)
        return AnalysisRequest.model_validate(build_request('table', target=target, root=self.root, **kwargs)).data

    def diagnosis(self, frame, target='price', **kwargs):
        return self.service.run(Operation.PREDICTION, self.request(frame, target, **kwargs))

    def test_formatted_prices_units_and_one_invalid_target_keep_usable_pairs(self):
        rng = np.random.default_rng(7)
        x = rng.normal(size=300)
        price = 20000 + x * 1000 + rng.normal(0, 70, 300)
        frame = pd.DataFrame({'signal': x, 'price': [f'${v:,.2f}' for v in price],
                              'mileage': [f'{10000+i:,} mi' for i in range(300)]})
        frame.loc[0, 'price'] = 'unknown'
        data = self.request(frame)
        self.assertIsInstance(data.sources[0].records[1].model_extra['price'], float)
        self.assertEqual(10001, data.sources[0].records[1].model_extra['mileage'])
        result = self.service.run(Operation.PREDICTION, data)
        self.assertEqual('completed', result.status)
        self.assertIn('signal', result.root_cause)
        self.assertIn('n=299', result.explanation)
        self.assertIsNone(result.confidence)

    def test_corrupt_target_rows_do_not_hide_a_real_association(self):
        rng = np.random.default_rng(11)
        signal = rng.normal(size=200)
        price = 5 * signal + rng.normal(0, .3, 200)
        price[:4] = rng.normal(0, 1e4, 4)
        frame = pd.DataFrame({'signal': signal, 'price': price})
        # Raw Pearson is destroyed by these four rows, so the rank coefficient
        # is what keeps the measured association visible.
        self.assertLess(abs(dd._effect(signal, price, 'pearson')), .2)
        findings = dd._findings(frame, {i: str(i) for i in frame.index}, 'price')
        self.assertGreaterEqual(findings[0].strength, dd.CONFIRM_EFFECT)
        self.assertEqual('rho', findings[0].symbol)
        self.assertLessEqual(findings[0].adjusted_p, dd.ALPHA)

    def test_identical_partitions_of_one_grouping_are_not_ambiguous(self):
        rng = np.random.default_rng(5)
        countries = np.repeat([f'c{i}' for i in range(10)], 30)
        value = np.array([i * 3 for i in range(10)]).repeat(30) + rng.normal(0, .2, 300)
        frame = pd.DataFrame({'country': countries, 'country_code': [c.upper() for c in countries],
                              'country_iso2': [c[1:] for c in countries],
                              'noise': rng.normal(size=300), 'value': value})
        findings = dd._findings(frame, {i: str(i) for i in frame.index}, 'value')
        # Three spellings of one grouping are one candidate, not three rivals.
        self.assertEqual(1., findings[0].leader_stability)
        self.assertEqual('completed', self.diagnosis(frame, 'value').status)

    def test_padded_outcome_header_resolves_as_a_target(self):
        frame = pd.DataFrame({'  Sales ': np.arange(300) * 1., 'cost': np.arange(300) % 7})
        for requested in ('Sales', '  Sales ', 'sales'):
            result = self.diagnosis(frame, requested)
            self.assertEqual('insufficient_data', result.status)
            self.assertIn('Outcome sales is present', result.explanation)
            self.assertNotIn('Unknown outcome column', result.explanation)

    def test_lakh_and_crore_grouping_parses_as_currency(self):
        from analytics_service.tabular import numeric_values
        values = pd.Series(['$5,29,550.00', '$12,34,567', '29,550', '(1,234.00)'])
        self.assertEqual([529550.0, 1234567.0, 29550.0, -1234.0],
                         list(numeric_values(values).round(2)))
        # An ambiguous "1,5" is not a thousands separator and must stay missing.
        self.assertTrue(pd.isna(numeric_values(pd.Series(['1,5'])).iloc[0]))

    def test_continuous_target_does_not_turn_categorical_at_50(self):
        for n in (30, 50, 51, 300):
            rng = np.random.default_rng(39)
            frame = pd.DataFrame({'signal': rng.normal(size=n), 'price': rng.normal(size=n)})
            result = self.diagnosis(frame, limit=n)
            self.assertNotIn('eta=+1.000', result.explanation)
            self.assertEqual('insufficient_data', result.status)

    def test_both_perfect_encodings_are_retained_with_leakage_warning(self):
        rng = np.random.default_rng(9)
        target = np.tile([0, 1], 100)
        for signal in (target, np.where(target, 'yes', 'no')):
            frame = pd.DataFrame({'signal': signal, 'noise': rng.normal(size=200), 'target': target})
            result = self.diagnosis(frame, 'target')
            self.assertEqual('completed', result.status)
            self.assertIn('signal', result.root_cause)
            self.assertIn('target leakage', result.hypotheses[0].rationale)

    def test_repeated_three_rows_do_not_become_thirty_independent_cases(self):
        frame = pd.DataFrame({'signal': [0, 1, 2] * 10, 'target': [0, 0, 1] * 10})
        result = self.diagnosis(frame, 'target')
        self.assertEqual('insufficient_data', result.status)
        self.assertIn('3 unique', result.explanation)
        self.assertNotIn('No outcome', result.explanation)

    def test_constant_target_has_specific_reason(self):
        result = self.diagnosis(pd.DataFrame({'signal': range(60), 'price': [1] * 60}))
        self.assertIn('fewer than two', result.explanation)
        self.assertNotIn('No outcome', result.explanation)

    def test_numeric_id_and_reserved_columns_are_preserved_without_overwriting_contract(self):
        frame = pd.DataFrame({'id': [9007199254740993 + i for i in range(60)],
                              'timestamp': range(60), 'entityId': range(60), 'price': range(60)})
        record = self.request(frame).sources[0].records[0]
        self.assertEqual('S-0001', record.id)
        self.assertEqual(9007199254740993, record.model_extra['column__id'])
        self.assertEqual(0, record.model_extra['column__timestamp'])
        self.assertEqual(0, record.model_extra['column__entityId'])

    def test_numeric_calendar_dates_are_not_parsed_as_nanoseconds(self):
        frame = pd.DataFrame({'date': [20240101 + (i % 28) for i in range(60)], 'price': range(60)})
        data = self.request(frame)
        self.assertTrue(all(record.timestamp.year == 2024 for record in data.sources[0].records))

    def test_synthetic_and_partial_dates_do_not_create_fake_timeline(self):
        for dates in (None, ['2024-01-01'] * 54 + ['bad'] * 6):
            frame = pd.DataFrame({'signal': range(60), 'price': np.arange(60) * 5})
            if dates:
                frame['date'] = dates
            statistics = self.service.run(Operation.STATISTICS, self.request(frame))
            self.assertFalse(statistics.timeline)
            self.assertFalse(any(o.kind == 'temporal_order' for o in statistics.observations))
            self.assertTrue(any('placeholders' in issue.description for issue in statistics.data_quality.issues))
            self.assertIsNone(statistics.sources[0].time_range.from_)

    def test_unicode_limit_measures_bytes_and_does_not_truncate_cells(self):
        text = 'Україна' * 100
        frame = pd.DataFrame({'note': [text] * 60, 'price': range(60)})
        frame.to_csv(self.root / 'table.csv', index=False)
        payload = build_request('table', root=self.root, target='price', max_body_bytes=12000, incident_id='saved')
        self.assertLessEqual(len(json.dumps(payload, ensure_ascii=False).encode('utf-8')), 12000)
        self.assertEqual(text, payload['data']['sources'][0]['records'][0]['note'])
        self.assertEqual('saved', payload['data']['incidentId'])
        with self.assertRaises(DatasetError):
            build_request('table', root=self.root, max_body_bytes=500)

    def test_stratified_sample_covers_rare_class_and_ignores_row_order(self):
        frame = pd.DataFrame({'signal': range(10000), 'is_fraud': [1] * 151 + [0] * 9849})
        first = _sample(frame, 300, 'is_fraud')
        second = _sample(frame.sample(frac=1, random_state=3).reset_index(drop=True), 300, 'is_fraud')
        self.assertEqual(300, len(first))
        # A stratified sample reserves a floor per class so a rare outcome stays testable.
        self.assertGreaterEqual(first.is_fraud.sum(), 5)
        self.assertEqual(set(first.signal), set(second.signal))

    def test_type_override_survives_http_request_and_body_limit_is_enforced(self):
        frame = pd.DataFrame({'factor': range(60), 'code': np.tile([0, 1, 2], 20)})
        frame.to_csv(self.root / 'table.csv', index=False)
        body = json.dumps({'dataset': 'table', 'target': 'code', 'targetKind': 'categorical'}).encode()
        status = []
        app = create_application(None, Settings(_env_file=None, mode='live', datasets_dir=self.root, max_body_bytes=3000))
        response = b''.join(app({'PATH_INFO': '/v1/datasets/request', 'REQUEST_METHOD': 'POST',
            'CONTENT_LENGTH': str(len(body)), 'CONTENT_TYPE': 'application/json', 'wsgi.input': io.BytesIO(body)},
            lambda code, headers: status.append(code)))
        self.assertTrue(status[0].startswith('200'))
        self.assertIn('target_kind=categorical', json.loads(response)['data']['sources'][0]['description'])
        self.assertLessEqual(len(response), 3000)

    def test_familywise_null_controls_do_not_confirm_high_cardinality_noise(self):
        confirmed = 0
        for seed in range(20):
            rng = np.random.default_rng(seed)
            frame = pd.DataFrame({'category': rng.integers(0, 50, 300).astype(str),
                                  'noise': rng.normal(size=300), 'target': rng.integers(0, 2, 300)})
            # Use alphabetic levels to ensure this tests Cramer's V, not numeric codes.
            frame['category'] = 'level-' + frame.category
            result = self.diagnosis(frame, 'target')
            confirmed += result.status == 'completed'
        self.assertLessEqual(confirmed, 2)


class GroupedMlRegressionTests(unittest.TestCase):
    def test_hypotheses_from_same_case_never_cross_validation_boundary(self):
        try:
            from sklearn.model_selection import GroupKFold
        except ImportError:
            self.skipTest('Optional ML extra is not installed')
        from scripts.ml_model import build_dataset
        rows, labels, groups = build_dataset(samples=80, seed=42, with_groups=True)
        self.assertGreater(len(rows), len(set(groups)))
        for train, test in GroupKFold(5).split(rows, labels, groups):
            self.assertFalse(set(groups[i] for i in train) & set(groups[i] for i in test))


class CatalogDataRegressionTests(unittest.TestCase):
    root = Path(__file__).resolve().parents[1] / 'analytics_service' / 'datasets'

    @unittest.skipUnless(root.is_dir(), 'Repository CSV catalog is not present in this test checkout')
    def test_repository_csv_files_produce_valid_profiles_and_no_fabricated_timeline(self):
        service = ScriptService(Settings(_env_file=None, mode='live', llm_provider='stub', ml_enabled=False))
        count = 0
        for entry in discover(self.root):
            if not entry.supported:
                continue
            count += 1
            with self.subTest(file=entry.file):
                data = AnalysisRequest.model_validate(build_request(entry.id, root=self.root)).data
                stats = service.run(Operation.STATISTICS, data)
                result = service.run(Operation.PREDICTION, data)
                self.assertIsNone(result.confidence)
                self.assertIn('no predictor was fitted', result.uncertainty[0])
                if 'timestamp=synthetic;' in data.sources[0].description:
                    self.assertFalse(stats.timeline)
                    self.assertFalse(any(o.kind == 'temporal_order' for o in stats.observations))
                if entry.id == 'used_cars_prediction_dataset':
                    self.assertIn('target=price;', data.sources[0].description)
                    self.assertIn('target_kind=numeric', data.sources[0].description)
                    self.assertTrue(any('milage' in h.title for h in result.hypotheses))
                if entry.id == 'bank_marketing_dataset':
                    self.assertTrue(any('Prediction timing:' in text and 'unavailable before a call' in text
                                        for text in result.uncertainty))
                if entry.id in {'bank_turnover_dataset', 'travel_insurance_prediction'}:
                    self.assertNotIn('target=none;', data.sources[0].description)
        self.assertGreater(count, 0)

    @unittest.skipUnless((root / 'used_cars_prediction_dataset.csv').is_file(), 'Repository car data is not present')
    def test_real_car_price_permutations_do_not_confirm_spurious_drivers(self):
        frame = pd.read_csv(self.root / 'used_cars_prediction_dataset.csv', low_memory=False)
        frame = _sample(frame, 300, 'price')
        confirmed = 0
        for seed in range(10):
            shuffled = frame.copy()
            shuffled['price'] = np.random.default_rng(seed).permutation(shuffled.price.to_numpy())
            findings = dd._findings(shuffled, {int(i): str(i) for i in shuffled.index}, 'price')
            confirmed += bool(findings and findings[0].strength >= dd.CONFIRM_EFFECT
                              and findings[0].adjusted_p <= dd.ALPHA
                              and (findings[0].leader_stability or 0) >= .6)
        self.assertLessEqual(confirmed, 1)


if __name__ == '__main__':
    unittest.main()
