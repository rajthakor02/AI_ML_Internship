# Practical 21: Create a DataFrame and Explore It
# Concepts: DataFrame, Series, head, tail, shape, columns, info
# # Task: Employee data ka DataFrame banao aur uska structure inspect karo
import pandas as pd

data = {
 "name": ["Asha", "Ravi", "Neha", "Karan"],
 "age": [24, 29, 26, 31],
 "salary": [25000, 32000, 28000, 40000]
}

df = pd.DataFrame(data)
print(df.head())
print("shape:",df.shape)
print("columns:",df.columns.tolist())
print(df.info())