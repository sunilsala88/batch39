# list of 100 prices
prices = [
    100.37, 101.81, 102.33, 103.78, 101.70, 100.86, 100.82, 102.24, 103.46, 106.03,
    105.13, 108.27, 108.46, 108.56, 107.04, 107.82, 107.87, 104.61, 103.29, 103.18,
    102.82, 101.15, 101.08, 102.42, 104.83, 104.84, 105.81, 106.10, 104.48, 102.99,
    101.39, 99.92, 101.06, 97.60, 99.01, 98.72, 98.24, 98.89, 98.06, 98.43,
    100.69, 99.67, 99.88, 102.17, 101.95, 101.28, 102.18, 99.86, 96.32, 96.91,
    97.24, 97.44, 97.08, 94.95, 96.89, 96.95, 95.75, 95.00, 96.84, 98.75,
    100.22, 99.02, 99.36, 101.19, 100.08, 98.64, 98.98, 97.98, 99.71, 98.12,
    98.55, 99.02, 99.26, 97.94, 100.69, 98.64, 98.16, 100.53, 100.89, 102.64,
    103.67, 106.25, 108.48, 111.33, 110.44, 111.48, 112.60, 112.88, 113.99, 114.46,
    116.95, 116.62, 117.24, 117.79, 114.30, 115.19, 113.64, 114.10, 113.65, 112.89,
]

print(len(prices))
print(prices)



# ---- speed comparison: list vs numpy ----
# Task: calculate daily returns = (today - yesterday) / yesterday
import time
import random
import numpy as np

# 100 prices is too small to see a difference, so make 1 million
big_prices = [random.uniform(90, 120) for _ in range(1_000_000)]
big_array = np.array(big_prices)

# 1) using a plain python list (loop over every element)
start = time.time()
list_returns = []
for i in range(1, len(big_prices)):
    list_returns.append((big_prices[i] - big_prices[i - 1]) / big_prices[i - 1])
list_time = time.time() - start

# 2) using numpy (one vectorized line, no loop)
start = time.time()
np_returns = (big_array[1:] - big_array[:-1]) / big_array[:-1]
np_time = time.time() - start

print(f"list time : {list_time:.4f} seconds")
print(f"numpy time: {np_time:.4f} seconds")
print(f"numpy is about {list_time / np_time:.0f}x faster")
