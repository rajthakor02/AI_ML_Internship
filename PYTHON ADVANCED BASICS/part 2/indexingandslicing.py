# Concepts: Indexing, slicing, rows, columns
# Task: 2D array se specific element, row, column aur submatrix extract karo.

import numpy as np

a = np.array([[10,20,30],
              [40,50,60],
              [70,80,90]])

print("Element: ",a[1,2])
print("second row: ",a[1,:])
print("third column: ",a[:,2])
print("submatrix:")
print(a[:2,:2])