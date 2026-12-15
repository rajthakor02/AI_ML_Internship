# Practical 22: Read a CSV File and Generate Summary
# Concepts: read_csv, describe, value_counts, to_csv
# Task: CSV file read karke summary nikalo aur cleaned copy save karo.
import pandas as pd

df = pd.read_csv("employees.csv")

print(df.head())
print(df.describe())
print(df["name"].value_counts())

df.to_csv("employees_copy.csv", index=False)


'''Explanation: `read_csv()` CSV ko DataFrame mein load karta hai. `describe()` numeric columns ka count, mean,
std, min aur quartiles deta hai. `index=False` extra index column save hone se rokta hai.
'''