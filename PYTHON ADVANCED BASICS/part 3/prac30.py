'''Practical 30: End-to-End Data Cleaning Mini Project
Concepts: read_csv, cleaning, filtering, groupby, missing values, export
Task: Sales dataset clean karo, summary report banao aur cleaned CSV export karo.
'''
import pandas as pd

df = pd.read_csv("sales.csv")

date_column = "Month of Order Date"

df = df.drop_duplicates(subset=[date_column, "Category"])
df["Category"] = df["Category"].fillna("Unknown")
df["Target"] = pd.to_numeric(df["Target"], errors="coerce")
df = df.dropna(subset=["Target"])
df = df[df["Target"] >= 0]

summary = df.groupby("Category")["Target"].sum().sort_values(ascending=False)

print("Category-wise target:")
print(summary)

df.to_csv("sales_cleaned.csv", index=False)
summary.to_csv("category_target_summary.csv")