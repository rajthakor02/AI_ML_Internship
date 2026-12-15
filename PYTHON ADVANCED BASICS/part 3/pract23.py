'''Practical 23: Filter Rows and Select Columns
Concepts: Boolean filtering, loc, iloc
Task: Salary, age aur department conditions ke basis par employees filter karo'''

import pandas as pd

df = pd.DataFrame({
    "name": ["raj","dishant", "dipak","shaniya"],
    "age": [22,24,21,23],
    'department': ['CSE','CSE','IT','IT'],
    'salary':[30000,28000,25000,26000]
})

high_salary = df[df['salary']>=28000]
it_staff = df[df["department"]=='IT']
agerange = df[(df["age"] >= 20) & (df["age"] <= 25)]
print(agerange)
print(high_salary)
print(it_staff)