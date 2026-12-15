'''Practical 28: Merge Two DataFrames
Concepts: merge, join keys, left/inner join
Task: Employee table ko department table ke saath merge karo.'''
import pandas as pd

employees = pd.DataFrame({
 "name": ["Asha", "Ravi", "Neha"],
 "department_id": [10, 20, 30]
})

departments = pd.DataFrame({
    "department_id": [10, 20, 40],
    "department": ["IT", "HR", "Sales"]
})

inner = pd.merge(employees, departments, on='department_id', how='inner')
left = pd.merge(employees, departments, on='department_id', how='left')
print("inner")
print(inner)
print("left")
print(left)