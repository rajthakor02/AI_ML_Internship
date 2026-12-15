# Concepts: np.array, 1D/2D arrays, dtype
# Task: Python lists ko NumPy arrays mein convert karo aur data type inspect karo.

import numpy as np

marks = np.array([45,89,56,78,23,45])
matrix = np.matrix([[1,2,3],[4,5,6]])

print(marks)
print("shape: ",matrix.shape)
print("data type: ", marks.dtype)
print("marks + 5: ", marks + 5)