import unittest
import numpy as np
import pandas as pd
import json
from pathlib import Path
from analytics_service.models import AnalysisRequest
from analytics_service.tabular import is_calendar_context, outcome_linked_fields
from scripts import dataset_diagnosis as dd


class FeatureRolesTest(unittest.TestCase):
    def test_calendar_role_keeps_model_year_experience_and_age(self):
        for field in ['year','month','date','incident_year','event_date','fiscal_year']:
            self.assertTrue(is_calendar_context(field),field)
        for field in ['model_year','years_of_experience','age','salary','yearly_income']:
            self.assertFalse(is_calendar_context(field),field)

    def test_true_driver_survives_after_calendar_and_label_definition_are_removed(self):
        rng=np.random.default_rng(93)
        weather=rng.normal(size=300)
        flag=(weather>0).astype(int)
        frame=pd.DataFrame({'weather_index':weather,'year':2010+flag*10+rng.integers(0,3,300),
                            'fatalities':flag*rng.integers(1,100,300),'is_fatal':flag,
                            'noise':rng.normal(size=300)})
        findings=dd._findings(frame,{i:str(i) for i in frame.index},'is_fatal')
        self.assertEqual('weather_index',findings[0].feature)
        self.assertFalse(any(f.feature in {'year','fatalities'} for f in findings))
        self.assertLessEqual(findings[0].adjusted_p,dd.ALPHA)

    def test_model_year_is_not_removed_from_car_price_analysis(self):
        rng=np.random.default_rng(38)
        year=rng.integers(2000,2026,300)
        frame=pd.DataFrame({'model_year':year,'price':year*1000+rng.normal(0,10,300)})
        findings=dd._findings(frame,{i:str(i) for i in frame.index},'price')
        self.assertEqual('model_year',findings[0].feature)

    def test_an_arbitrary_perfect_binary_proxy_is_not_blacklisted_by_name(self):
        rng=np.random.default_rng(14)
        flag=rng.integers(0,2,300)
        frame=pd.DataFrame({'signal':flag,'noise':rng.normal(size=300),'target':flag})
        self.assertEqual({},outcome_linked_fields(frame,'target'))
        self.assertEqual('signal',dd._findings(frame,{i:str(i) for i in frame.index},'target')[0].feature)

    def test_expected_or_historical_counts_are_not_treated_as_the_current_outcome(self):
        frame=pd.DataFrame({'expected_fatalities':[0,1]*30,'historical_fatalities':[0,2]*30,'is_fatal':[0,1]*30})
        self.assertEqual({},outcome_linked_fields(frame,'is_fatal'))

    def test_noisy_fatality_labels_do_not_turn_outcome_counts_into_a_driver(self):
        frame=pd.DataFrame({'fatalities':[0,5]*30,'is_fatal':[0,1]*30})
        self.assertIn('fatalities',outcome_linked_fields(frame,'is_fatal'))
        frame.loc[0,'is_fatal']=1
        linked=outcome_linked_fields(frame,'is_fatal')
        self.assertIn('fatalities',linked)
        self.assertIn('disagree on 1',linked['fatalities'])

    def test_real_aviation_incidents_have_a_factual_summary_not_circular_hypotheses(self):
        data=AnalysisRequest.model_validate(json.loads((Path(__file__).parent/'fixtures/aviation-incidents.json').read_text(encoding='utf-8'))).data
        result=dd.run(data,data.sources,[],'is_fatal')
        self.assertEqual('insufficient_data',result.status)
        self.assertIsNone(result.root_cause)
        self.assertFalse(result.hypotheses)
        self.assertIn('29 of 40 recorded incidents',result.explanation)
        self.assertIn('11 were non-fatal',result.explanation)
        self.assertIn('not fatality risk per flight',result.explanation)
        self.assertTrue(any(s.startswith('Calendar context:') and 'year' in s for s in result.uncertainty))
        self.assertTrue(any(s.startswith('Outcome-linked field:') and 'fatalities' in s for s in result.uncertainty))
