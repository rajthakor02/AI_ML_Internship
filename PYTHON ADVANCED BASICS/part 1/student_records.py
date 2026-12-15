# Concepts: File handling, csv, json, with statement
import csv
import json

students = [
 {"name": "Asha", "marks": 85, "roll number": 21},
 {"name": "Rohan", "marks": 92, "roll number": 25}
]

with open ("Student.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["name", "marks", "roll number"])
    writer.writeheader()
    writer.writerows(students)

with open ("Student.csv", "r", newline="") as f:
    for row in csv.DictReader(f):
        print(row)

with open("Student.json", "w") as f:
    json.dump(students, f, indent=4)

with open("Student.json", "r") as f:
    data = json.load(f)
    print(data)

