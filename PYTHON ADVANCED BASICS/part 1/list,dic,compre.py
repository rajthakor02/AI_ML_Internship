# List, Dictionary and Set Comprehension
numbers = range(1,51)

squares = [x ** 2 for x in numbers]
squares_map = {x:x ** 2 for x in numbers}
even_square = {x **2 for x in numbers if x % 2 == 0}

print(squares)
print(squares_map)
print(even_square)