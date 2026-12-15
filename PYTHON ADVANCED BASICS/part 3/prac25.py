'''Practical 25: GroupBy Department
Concepts: groupby, aggregation, sum, mean, count
Task: Department-wise employee count, average salary aur total salary nikalo.'''
import pandas as pd

df = pd.DataFrame({
 "name": ["Asha", "Ravi", "Neha", "Karan", "Mina"],
 "department": ["IT", "HR", "IT", "Sales", "HR"],
 "salary": [30000, 28000, 40000, 35000, 32000]
})

summary = df.groupby('department').agg(
    employee_count = ('name', 'count'),
    average_salary = ('salary', 'mean'),
    total_salary = ('salary', 'sum'),
    max_salary = ('salary', 'max'),
    min_salaary = ('salary', 'min')
)
print(summary)

'''Explanation: `groupby()` same category ke rows ko groups mein divide karta hai. `agg()` ek saath multiple summary
calculations deta hai.
'''