'''Practical 29: Date Handling and Monthly Sales
Concepts: to_datetime, dt.month, groupby, resample concept
Task: Sales dates ko datetime mein convert karke month-wise sales total nikalo.
'''

import pandas as pd

df = pd.DataFrame({
 "date": ["2026-01-05", "2026-01-20", "2026-02-02", "2026-02-15"],
 "amount": [1200, 1800, 900, 2100]
})

df['date'] = pd.to_datetime(df['date'])
df['month'] = df['date'].dt.to_period('M')

monthly_sales = df.groupby('month')['amount'].sum()
print(monthly_sales)