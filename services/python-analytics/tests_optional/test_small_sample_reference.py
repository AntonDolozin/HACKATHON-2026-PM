import unittest
import numpy as np
from scipy.stats import fisher_exact, permutation_test
from scripts.small_samples import fisher_exact_2x2, analyze
import pandas as pd

class SmallSampleReferenceTest(unittest.TestCase):
    def test_fisher_matches_scipy_for_sparse_and_balanced_tables(self):
        for table in ([[6,2],[1,4]],[[3,0],[0,3]],[[4,0],[0,4]],[[5,0],[1,6]],[[2,3],[4,1]]):
            self.assertAlmostEqual(fisher_exact(table).pvalue,fisher_exact_2x2(table),places=12)

    def test_exact_numeric_pairings_match_scipy(self):
        x=np.arange(5,dtype=float); y=np.array([0.,1.,3.,2.,4.])
        reference=permutation_test((y,),lambda b:abs(np.corrcoef(x,b)[0,1]),
                                   permutation_type='pairings',n_resamples=np.inf,alternative='greater').pvalue
        frame=pd.DataFrame({'signal':x,'price':y})
        result=analyze(frame,{i:str(i) for i in frame.index},'price','numeric')[0]
        self.assertAlmostEqual(reference,result.pvalue,places=12)
