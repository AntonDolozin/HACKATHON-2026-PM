"""Statistics entry point with shared contracts; CSV preparation is work in progress."""
import pandas as pd
import numpy as np

from analytics_service.models import AnalysisData, StatisticsResult


def read_dataset(path: str) -> dict:
    data = pd.read_csv(path)
    data = data.dropna(how=all)
    return data.to_dict()


# def calculate_correlation(data:)


def run(data: AnalysisData) -> StatisticsResult:
    raise NotImplementedError("Statistics calculation is not implemented.")
