"""gen.py <seed> small|max: cả hai chế độ đều chọn k trong 2..9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
print(seed % 8 + 2 if mode == "small" else [9, 5, 2][seed % 3])
