"""Reserved statistics entry point; schema will follow the application domain."""
import pandas as pd
import numpy as np



def read_dataset(path: str) -> dict:
    data = pd.read_csv(path)
    data = data.dropna(how = all)



    return data.to_dict()


#def calculate_correlation(data:)




def run(data: dict) -> dict:



    raise NotImplementedError("Statistics calculation is not implemented.")

