# Concepts: Vectorization, performance, timeit
# Task: Large array ke squares loop aur vectorized operation se calculate karo

import numpy as np
import time
a = np.arange(10_00_000)
start = time.perf_counter() #• Starts a high-precision stopwatch.
loop_result = [x * 3 + 10 for x in a]
loop_time = time.perf_counter() - start

start = time.perf_counter()
vector_result = a * 3 + 10
vector_time = time.perf_counter() - start

print('loop seconds:', loop_time)
print('vectorized seconds:',vector_time)
print("results same:",np.array_equal(loop_result,vector_result) )