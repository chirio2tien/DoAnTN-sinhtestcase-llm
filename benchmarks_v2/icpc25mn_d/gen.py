"""gen.py <seed> small|max: small cho n ≤ 200, k ≤ 5; max cho số nguyên tố lớn, lũy thừa của 2 và tích hai số nguyên tố."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    print(rng.choice([rng.randint(1, 200), rng.choice([4, 9, 49, 121, 64, 96, 180])]), rng.randint(1, 5))
else:
    print([999999999999989, 2**49, 1000003 * 1000033][seed % 3], 10**4 - seed)
