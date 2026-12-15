# Practical 19: Handle Missing or Invalid Numeric Values
# Concepts: np.nan, isnan, nanmean, replace
# Task: Array ke missing values detect karo aur average se replace karo.

import numpy as np

values = np.array([10.0, 20.0, np.nan, 40.0, np.nan])
missing = np.isnan(values)
average = np.average(values)

values[missing] = average
print("missing:",missing)
print("mean:",average)
print('clean array:',values)