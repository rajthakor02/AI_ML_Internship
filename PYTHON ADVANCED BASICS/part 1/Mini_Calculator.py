# Mini Calculator Using Lambda

square = lambda x:x ** 2
cube = lambda x: x**3

numbers = (10,15,20,25,30,35,40,45,50)
squares = list(map(square, numbers))
even = list(filter(lambda x:x %2 == 0, numbers))

print("Square: ",squares)
print("Cube of 20: ", cube(20))
print("Even numbers: ",even)