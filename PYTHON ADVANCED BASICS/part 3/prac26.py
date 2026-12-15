'''Practical 26: Find and Handle Missing Values
Concepts: isna, notna, fillna, dropna
Task: Missing salary aur age values identify karke sensible method se fill karo.'''

import pandas as pd

df = pd.DataFrame({
 "name": ["Asha", "Ravi", "Neha", "Karan"],
 "age": [24, None, 26, 31],
 "salary": [25000, 32000, None, 40000]
})

print(df.isna().sum())
df['salary'] = df['salary'].fillna(df['salary'].median())
df = df.dropna(subset=['age'])
print(df)

'''Explanation: `isna()` missing cells detect karta hai. Median skewed numeric data ke liye useful ho sakta hai.
`dropna(subset=...)` specified column missing ho to row remove karta hai.
'''