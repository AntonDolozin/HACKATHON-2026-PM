"""Signals must survive outliers; background noise must not become a verdict."""
import unittest
import numpy as np
import pandas as pd
from scripts import dataset_diagnosis as dd


class NoisyConclusionTest(unittest.TestCase):
    def findings(self, frame, target='target', kind=None):
        return dd._findings(frame, {int(i): str(i) for i in frame.index}, target, kind)

    def test_partition_is_invariant_to_label_sort_order(self):
        a = pd.Series(['Austria', 'Belgium', 'Austria', 'Belgium'])
        b = pd.Series(['ZZ', 'AA', 'ZZ', 'AA'])
        self.assertEqual(dd._partition_fingerprint(a), dd._partition_fingerprint(b))
        self.assertNotEqual(dd._partition_fingerprint(a.iloc[:2]), dd._partition_fingerprint(a.iloc[2:]))

    def test_binary_signal_survives_extreme_numeric_outliers(self):
        rng = np.random.default_rng(84)
        target = np.tile([0, 1], 150)
        signal = target * 4 + rng.normal(0, .3, 300)
        signal[:6] = rng.normal(0, 1e7, 6)
        frame = pd.DataFrame({'signal': signal, 'noise': rng.normal(size=300), 'target': target})
        self.assertLess(abs(dd._effect(signal, target, 'pearson')), .2)
        best = self.findings(frame)[0]
        self.assertEqual('signal', best.feature)
        self.assertEqual('rho', best.symbol)
        self.assertLessEqual(best.adjusted_p, dd.ALPHA)
        self.assertGreaterEqual(best.leader_stability, .6)

    def test_categorical_signal_survives_numeric_target_outliers(self):
        rng = np.random.default_rng(22)
        group = np.tile(['south', 'north', 'east'], 100)
        target = np.tile([0., 5., 10.], 100) + rng.normal(0, .2, 300)
        target[:6] = rng.normal(0, 1e7, 6)
        frame = pd.DataFrame({'group': group, 'group_code': [{'south':'Z', 'north':'A', 'east':'M'}[v] for v in group],
                              'noise': rng.normal(size=300), 'target': target})
        findings = self.findings(frame)
        self.assertIn(findings[0].feature, {'group', 'group_code'})
        self.assertEqual('eta(rank)', findings[0].symbol)
        self.assertLessEqual(findings[0].adjusted_p, dd.ALPHA)
        self.assertEqual(1., findings[0].leader_stability)

    def test_continuous_features_are_not_collapsed_as_identical_partitions(self):
        rng = np.random.default_rng(117)
        target = rng.normal(size=300)
        frame = pd.DataFrame({'a': target + rng.normal(0, .2, 300),
                              'b': target + rng.normal(0, .2, 300), 'target': target})
        findings = self.findings(frame)
        self.assertNotEqual(findings[0].fingerprint, findings[1].fingerprint)
        self.assertLess(findings[0].leader_stability, 1.)

    def test_background_noise_does_not_get_confirmed(self):
        confirmed = 0
        for seed in range(10):
            rng = np.random.default_rng(seed)
            frame = pd.DataFrame({'a': rng.normal(size=300), 'b': rng.normal(size=300),
                                  'group': rng.choice(['a','b','c'],300), 'target': rng.normal(size=300)})
            found = self.findings(frame)
            confirmed += bool(found and found[0].strength >= dd.CONFIRM_EFFECT
                              and found[0].adjusted_p <= dd.ALPHA and (found[0].leader_stability or 0) >= .6)
        self.assertEqual(0, confirmed)

    def test_mixed_unit_fixture_has_an_explicit_scale_explanation(self):
        import json
        from pathlib import Path
        from analytics_service.models import AnalysisRequest
        data = AnalysisRequest.model_validate(json.loads((Path(__file__).parent/'fixtures/mixed-units.json').read_text(encoding='utf-8'))).data
        result = dd.run(data, data.sources, [], 'value')
        self.assertEqual('completed', result.status)
        self.assertIsNotNone(result.root_cause)
        self.assertTrue(any(text.startswith('Mixed measurement scales:') for text in result.uncertainty))
        self.assertIn('same measurement scale', result.explanation)
