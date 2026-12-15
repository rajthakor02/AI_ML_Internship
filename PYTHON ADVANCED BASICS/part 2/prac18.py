# Practical 18: Filter Data With Boolean Masking
# Concepts: Boolean indexing, conditions, np.where
# Task: Array mein se passing marks aur 80+ marks select karo
import numpy as np

marks = np.array([32, 45, 78, 91, 38, 84])

passed = marks[marks>=40]
label = np.where(marks>=40,"pass", "fail")
toppers = marks[marks>=80]
under40to80 = marks[(marks >= 40) & (marks <= 80)]

print("passed:",passed)
print("labels:",label)
print("toppers:",toppers)
print("between 40 to 80:", under40to80)