import unittest
import numpy as np
import pandas as pd
from analytics_service.models import AnalysisData
from scripts.dataset_diagnosis import run as diagnose
from scripts.statistics import calculate_correlation, run as statistics
from scripts.small_samples import analyze, fisher_exact_2x2, _null_effects
from scripts.dataset_diagnosis import _effect


def data_for(frame,target='price',kind='numeric'):
    rows=frame.astype(object).where(frame.notna(),None).to_dict('records')
    return AnalysisData.model_validate({'sources':[{'id':'small',
        'description':f'dataset:small;target={target};target_kind={kind};timestamp=synthetic',
        'records':[{'id':f'R{i}','timestamp':'2026-01-01T00:00:00Z',**row} for i,row in enumerate(rows)]}]})


class SmallSamplesTest(unittest.TestCase):
    def test_five_numeric_rows_use_exact_pairings_and_remain_preliminary(self):
        frame=pd.DataFrame({'signal':[1,2,3,4,5],'price':[2,4,6,8,10]})
        item=analyze(frame,{i:str(i) for i in frame.index},'price','numeric')[0]
        self.assertAlmostEqual(1/60,item.pvalue)
        self.assertAlmostEqual(1/60,item.adjusted_p)
        self.assertIn('exact permutation',item.method)
        data=data_for(frame); result=diagnose(data,data.sources,[],'price')
        self.assertEqual('insufficient_data',result.status)
        self.assertIsNone(result.root_cause)
        self.assertEqual('open',result.hypotheses[0].verdict)
        self.assertIn('Preliminary finding',result.explanation)
        self.assertTrue(any(s.startswith('Small sample:') for s in result.uncertainty))
        pairs=calculate_correlation(data)
        self.assertTrue(pairs and all(p.id.startswith('E') for p in pairs))
        self.assertIn('no independent confirmation',pairs[0].description)

    def test_one_to_four_rows_return_counts_and_descriptive_results(self):
        for n in range(1,5):
            data=data_for(pd.DataFrame({'signal':range(n),'price':np.arange(n)*2+3}))
            result=diagnose(data,data.sources,[],'price')
            self.assertFalse(result.hypotheses)
            self.assertIsNone(result.root_cause)
            self.assertEqual(n,statistics(data).data_quality.input_count)
            self.assertEqual([],calculate_correlation(data))

    def test_small_categorical_table_uses_fisher_exact(self):
        frame=pd.DataFrame({'group':['a']*5+['b']*7,'label':[0]*6+[1]*6,
                            'memo':[f'observation {i}' for i in range(12)]})
        item=analyze(frame,{i:str(i) for i in frame.index},'label','categorical')[0]
        self.assertIn('Fisher exact',item.method)
        self.assertAlmostEqual(fisher_exact_2x2([[5,0],[1,6]]),item.pvalue)
        self.assertLess(item.adjusted_p,.05)
        data=data_for(frame,'label','categorical')
        result=diagnose(data,data.sources,[],'label')
        self.assertTrue(result.hypotheses)
        self.assertIn('Fisher exact',result.hypotheses[0].rationale)
        self.assertEqual('insufficient_data',result.status)

    def test_fisher_small_perfect_table_does_not_invent_significance(self):
        self.assertAlmostEqual(.1,fisher_exact_2x2([[3,0],[0,3]]))
        self.assertAlmostEqual(2/70,fisher_exact_2x2([[4,0],[0,4]]))
        self.assertEqual(1.,fisher_exact_2x2([[0,0],[0,0]]))

    def test_small_groups_and_missing_cells_need_usable_support(self):
        frame=pd.DataFrame({'signal':[1,2,None,None,None,None],'price':[1,2,3,4,5,6]})
        self.assertEqual([],analyze(frame,{i:str(i) for i in frame.index},'price','numeric'))
        frame=pd.DataFrame({'signal':np.arange(8)*.17,'label':[0]*7+[1]})
        self.assertEqual([],analyze(frame,{i:str(i) for i in frame.index},'label','categorical'))

    def test_constant_outcome_is_reported_without_a_candidate(self):
        data=data_for(pd.DataFrame({'signal':range(10),'price':[2]*10}))
        result=diagnose(data,data.sources,[],'price')
        self.assertFalse(result.hypotheses)
        self.assertIn('fewer than two',result.explanation)

    def test_repeated_rows_do_not_increase_support(self):
        data=data_for(pd.DataFrame({'signal':[1,2,3]*30,'price':[2,4,6]*30}))
        self.assertEqual([],calculate_correlation(data))
        result=diagnose(data,data.sources,[],'price')
        self.assertFalse(result.hypotheses)
        self.assertIn('3 unique',result.explanation)

    def test_full_sample_pairs_work_below_previous_sixty_row_limit(self):
        rng=np.random.default_rng(9); x=rng.normal(size=40)
        data=data_for(pd.DataFrame({'signal':x,'price':x*3+rng.normal(0,.05,40)}))
        pairs=calculate_correlation(data)
        self.assertTrue(pairs)
        self.assertTrue(all(p.id.startswith('E') for p in pairs))
        self.assertTrue(all('n=40' in p.description for p in pairs))
        self.assertTrue(all('full sample' in p.description for p in pairs))

    def test_calendar_and_outcome_linked_fields_remain_excluded_in_small_mode(self):
        frame=pd.DataFrame({'year':range(2010,2022),'fatalities':[0,0,0,0,0,0,2,4,6,8,10,12],
                            'is_fatal':[0]*6+[1]*6})
        data=data_for(frame,'is_fatal','categorical')
        result=diagnose(data,data.sources,[],'is_fatal')
        self.assertFalse(result.hypotheses)
        self.assertTrue(any(s.startswith('Outcome-linked field:') for s in result.uncertainty))
        self.assertEqual([],calculate_correlation(data))

    def test_random_colour_and_income_control_false_findings(self):
        detected=0
        for seed in range(20):
            rng=np.random.default_rng(seed)
            frame=pd.DataFrame({'colour':rng.choice(['red','blue'],20),
                                'income':rng.normal(size=20),'noise':rng.normal(size=20)})
            detected+=bool(calculate_correlation(data_for(frame,'income')))
        self.assertLessEqual(detected,3)

    def test_vectorized_null_statistics_match_scalar_kernels(self):
        rng=np.random.default_rng(3); indices=np.array([rng.permutation(8) for _ in range(20)])
        cases=[(np.arange(8)*1.,np.array([2.,1.,7.,3.,6.,0.,5.,4.]),'pearson'),
               (np.arange(8)*1.,np.array([0,0,0,0,1,1,1,1]),'eta'),
               (np.array([0,0,0,0,1,1,1,1]),np.array([0,0,1,1,0,0,1,1]),'cramer')]
        for a,b,metric in cases:
            expected=np.array([_effect(a,b[index],metric) for index in indices])
            np.testing.assert_allclose(expected,_null_effects(a,b,metric,indices),atol=1e-12)

    def test_changing_record_order_does_not_change_small_results(self):
        rng=np.random.default_rng(7); x=rng.normal(size=18)
        data=data_for(pd.DataFrame({'signal':x,'price':x*2+rng.normal(0,.1,18)}))
        reversed_data=data.model_copy(deep=True);reversed_data.sources[0].records.reverse()
        a,b=calculate_correlation(data),calculate_correlation(reversed_data)
        self.assertEqual([(i.metric,i.value,i.description,sorted(i.evidence_ids)) for i in a],
                         [(i.metric,i.value,i.description,sorted(i.evidence_ids)) for i in b])

    def test_two_member_categories_in_a_small_table_use_exact_preliminary_analysis(self):
        frame=pd.DataFrame({'signal':[0]*38+[1]*2,'label':[0]*38+[1]*2,
                            'memo':[f'observation {i}' for i in range(40)]})
        data=data_for(frame,'label','categorical')
        result=diagnose(data,data.sources,[],'label')
        self.assertTrue(result.hypotheses)
        self.assertIn('Fisher exact',result.hypotheses[0].rationale)
        self.assertIn('target leakage',result.hypotheses[0].rationale)
        self.assertEqual('insufficient_data',result.status)

    def test_csv_loader_accepts_tiny_tables_and_preserves_constants(self):
        import tempfile
        from pathlib import Path
        from scripts.statistics import read_dataset
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'tiny.csv'
            path.write_text('signal,price,tag\n1,2,sample\n2,4,sample\n3,6,sample\n4,8,sample\n5,10,sample\n',encoding='utf-8')
            frame,report=read_dataset(path,return_report=True)
            self.assertEqual(5,len(frame))
            self.assertIn('tag',frame)
            self.assertEqual('small_sample',report['analysis_mode'])
            path.write_text('value,tag\n7,sample\n',encoding='utf-8')
            frame,report=read_dataset(path,return_report=True)
            self.assertEqual(1,len(frame))
            self.assertEqual('descriptive',report['analysis_mode'])

    def test_csv_loader_can_still_enforce_an_explicit_minimum(self):
        import tempfile
        from pathlib import Path
        from scripts.statistics import read_dataset,DataQualityError
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'tiny.csv';path.write_text('x,y\n1,2\n2,3\n',encoding='utf-8')
            with self.assertRaises(DataQualityError):read_dataset(path,min_rows=30)
            with self.assertRaises(ValueError):read_dataset(path,min_rows=0)
