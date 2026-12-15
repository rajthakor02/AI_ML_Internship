'''Practical 27: Remove Duplicates and Clean Text
Concepts: duplicated, drop_duplicates, str.strip, str.title
Task: Duplicate records remove karo aur names/departments ke text ko standardize karo.
'''
import pandas as pd

df = pd.DataFrame({
 "employee_id": [1, 2, 2, 3],
 "name": [" Asha ", "RAVI", "RAVI", " neha"],
 "department": [" it ", "HR", "HR", "sales"]
})

df['name'] = df['name'].str.strip().str.title()
df['department'] = df['department'].str.strip().str.upper()
df = df.drop_duplicates(subset=['employee_id'])

print(df)

'''Explanation: String `.str` accessor text columns par operations apply karta hai. `drop_duplicates()` repeated records
remove karta hai.
'''