def employee_profile(**details):
    for key, value in details.items():
        print(f"{key}: {value}")

employee_profile(
    Name="Raj",
    Department="CSE",
    Sarary=30000,
    City="vadodara"
)