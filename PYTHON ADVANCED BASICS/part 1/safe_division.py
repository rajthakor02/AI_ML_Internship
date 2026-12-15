# Concepts: try, except, else, finally, ValueError, ZeroDivisionError
# Task: User input se division karo aur invalid input ya zero division handle karo.

try:
    a = float(input("Enter numerator: "))
    b = float(input("Enter denominator: "))
    result = a / b
except ValueError:
    print("Enter valid numbers.")

except ZeroDivisionError:
    print("Can't devide with zero.")

else:
    print("Result: ", result)
finally:
    print("Program ended.")