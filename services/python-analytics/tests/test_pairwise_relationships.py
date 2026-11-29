import unittest
from collections import Counter
import numpy as np
import pandas as pd
from analytics_service.models import AnalysisData
from analytics_service.models.request import Source
from scripts.statistics import calculate_correlation
from scripts import dataset_diagnosis as dd
from scripts.pairwise import _holm


def data_for(frame, source_id='table', target='income'):
    records = [{'id': f'{source_id}-{i}', 'timestamp': '2026-01-01T00:00:00Z', **row}
               for i, row in enumerate(frame.to_dict('records'))]
    return AnalysisData.model_validate({'sources': [{'id':source_id,
        'description': f'dataset:{source_id};target={target};timestamp=synthetic', 'records':records}]})


class PairwiseRelationshipsTest(unittest.TestCase):
    def frame(self):
        rng = np.random.default_rng(321)
        age, height = rng.normal(size=400), rng.normal(size=400)
        return pd.DataFrame({'age': age, 'income': 10 * age + rng.normal(0, .5, 400),
                             'height': height, 'weight': 5 * height + rng.normal(0, .4, 400),
                             'colour': rng.choice(['red', 'green', 'blue'], 400)})

    def test_finds_relationships_outside_the_selected_outcome(self):
        data = data_for(self.frame())
        result = calculate_correlation(data)
        pairs = {frozenset(item.metric.split('~')) for item in result}
        self.assertIn(frozenset(['age', 'income']), pairs)
        self.assertIn(frozenset(['height', 'weight']), pairs)
        self.assertFalse(any('colour' in pair for pair in pairs))
        known = {r.id for r in data.sources[0].records}
        for item in result:
            self.assertIn('not evidence', item.description)
            self.assertIn('Holm-adjusted', item.description)
            self.assertTrue(set(item.evidence_ids) <= known)
            self.assertLess(len(item.evidence_ids), len(known))

    def test_switching_selected_outcome_does_not_change_pair_search(self):
        frame = self.frame()
        first = calculate_correlation(data_for(frame, target='income'))
        second = calculate_correlation(data_for(frame, target='weight'))
        self.assertEqual(first, second)

    def test_unrelated_colour_and_many_noise_columns_do_not_get_confirmed(self):
        for seed in range(5):
            rng = np.random.default_rng(seed)
            frame = pd.DataFrame({f'noise{i}': rng.normal(size=300) for i in range(12)})
            frame['income'] = rng.normal(size=300)
            frame['colour'] = rng.choice(['red','blue','green'],300)
            self.assertEqual([], calculate_correlation(data_for(frame)))

    def test_sources_are_not_joined_by_position(self):
        frame = self.frame()
        a = data_for(frame[['age']], 'a').sources[0]
        b = data_for(frame[['income']], 'b').sources[0]
        self.assertEqual([], calculate_correlation(AnalysisData(sources=[a,b])))

    def test_duplicated_rows_do_not_fabricate_a_confirmation_sample(self):
        small = self.frame().iloc[:20]
        result = calculate_correlation(data_for(pd.concat([small]*20, ignore_index=True)))
        self.assertTrue(all(item.id.startswith('E') for item in result))
        self.assertTrue(all(len(item.evidence_ids) <= 20 for item in result))
        self.assertTrue(all('no independent confirmation' in item.description for item in result))

    def test_record_order_does_not_change_results(self):
        frame = self.frame()
        data = data_for(frame)
        reverse = data.model_copy(deep=True)
        reverse.sources[0].records.reverse()
        first, second = calculate_correlation(data), calculate_correlation(reverse)
        self.assertEqual([(i.metric,i.value,i.description,sorted(i.evidence_ids)) for i in first],
                         [(i.metric,i.value,i.description,sorted(i.evidence_ids)) for i in second])

    def test_outlier_cannot_hide_a_secondary_numeric_relationship(self):
        frame = self.frame()
        frame.loc[:5,'weight'] = [1e8,-1e8,3e8,-2e8,9e8,-8e8]
        pairs = {frozenset(i.metric.split('~')) for i in calculate_correlation(data_for(frame))}
        self.assertIn(frozenset(['height','weight']),pairs)

    def test_holm_reference_values_and_input_order(self):
        np.testing.assert_allclose([.2,.003,.04],_holm([.2,.001,.02]))

    def test_duplicate_category_encodings_do_not_fill_visible_hypotheses(self):
        rng=np.random.default_rng(18)
        group=np.tile(['a','b','c'],100)
        frame=pd.DataFrame({'group':group,'group_code':[{'a':'Z','b':'X','c':'Y'}[g] for g in group],
                            'target':np.tile([1.,5.,9.],100)+rng.normal(0,.2,300),
                            'other':rng.normal(size=300)})
        findings=dd._findings(frame,{int(i):str(i) for i in frame.index},'target')
        self.assertEqual(1,sum(f.feature in {'group','group_code'} for f in findings))

    def test_proxy_cluster_does_not_hide_an_independent_pair(self):
        rng = np.random.default_rng(84)
        hub, separate = rng.normal(size=400), rng.normal(size=400)
        frame = pd.DataFrame({f'proxy{i}': hub + rng.normal(0,.01,400) for i in range(20)})
        frame['height'],frame['weight'] = separate,separate+rng.normal(0,.2,400)
        result = calculate_correlation(data_for(frame))
        self.assertIn(frozenset(['height','weight']),{frozenset(i.metric.split('~')) for i in result})
        degrees = Counter(c for i in result for c in i.metric.split('~'))
        self.assertLessEqual(max(degrees.values()),3)
        self.assertLessEqual(len(result),20)
