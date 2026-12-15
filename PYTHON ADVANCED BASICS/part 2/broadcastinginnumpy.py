import numpy as np
# Concepts: Broadcasting, element-wise operations
# Task: Har student ke marks mein subject-wise bonus add karo.

marks = np.array([[70,80,90],
                  [60,65,75],
                  [88,92,78]])

bonus = np.array([1, 0, 2])

updated = marks - bonus

print(updated)