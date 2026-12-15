# Practical 20: Mini Sales Analysis With NumPy
# Concepts: 2D arrays, axis, sum, argmax, vectorization
# Task: 4 products ki 3 months sales ka analysis karo.
import numpy as np

sales = np.array([
 [120, 150, 170],
 [90, 110, 130],
 [200, 180, 220],
 [75, 95, 105]
])

product_total = sales.sum(axis=1)
month_sum = sales.sum(axis=0)
best_product_index = np.argmax(product_total)
print(best_product_index)
print(month_sum)
print(product_total)

'''`axis=1` har row ka total deta hai; `axis=0` har column ka total deta hai. `argmax()` maximum value ka
index deta hai.'''