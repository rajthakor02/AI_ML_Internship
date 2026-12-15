'''Practical 24: Sort Data and Create New Columns
Concepts: sort_values, calculated columns, apply
Task: Salary ke basis par sort karo aur annual salary column banao.'''

import pandas as pd

df = pd.DataFrame({
    "name": ["Asha", "Ravi", "Neha"],
    "monthly_salary": [25000, 32000, 28000]
})

df["annual salary"] = df["monthly_salary"] * 12
result = df.sort_values("annual salary", ascending=False)
result["bonus"] = result["annual salary"] * 0.10
print(result)

'''Explanation: Pandas column arithmetic vectorized hoti hai. `sort_values()` selected column ke basis par rows sort
karta hai.
'''