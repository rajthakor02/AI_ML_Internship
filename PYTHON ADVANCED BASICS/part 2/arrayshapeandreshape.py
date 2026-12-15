# Concepts: shape, ndim, size, reshape
# Task: 1 se 12 tak values ko 3x4 matrix aur phir 2x6 matrix mein reshape karo.


import numpy as np

a = np.arange(1, 25)

print("Original:", a)
print("Shape:", a.shape, "Dimensions:", a.ndim, "Size:", a.size)

matrix = a.reshape(2, 3, 4)

print("2x3x4 Matrix:")
print(matrix)

