# Dot Product and Matrix Multiplication
# Concepts: np.dot, @ operator, matrix multiplication
# Task: Do matrices ka product calculate karo.
import numpy as np

a = np.array([[1, 2, 3],
              [4, 5, 6]])

b = np.array([[7,8],
              [9,10],
              [11,12]])

result = np.dot(a,b)
print(result)
print("shape:",result.shape)
print("same using @:", a @ b)