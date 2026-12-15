def calculate_marks(math, science, english, hindi, gujrati):
    total = math + science + english + hindi + gujrati
    average = total / 5
    return total, average


def calculate_grade(average):
    if average >= 90:
        return "A+"
    elif average >= 75:
        return "A"
    elif average >= 60:
        return "B"
    elif average >= 40:
        return "C"
    else:
        return "Fail"


def main():
    while True:
        math = int(input("Enter the maths marks: "))
        science = int(input("Enter the science marks: "))
        english = int(input("Enter the English marks: "))
        gujrati = int(input("Enter the gujrati marks: "))
        hindi = int(input("Enter the hindi marks: "))

        total, average = calculate_marks(math, science, english, hindi, gujrati)
        grade = calculate_grade(average)

        print(f"Total: {total}")
        print(f"percentage: {average:.2f}")
        print(f"Grade: {grade}")


main()