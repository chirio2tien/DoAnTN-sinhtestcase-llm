"""gen.py <seed> small|max: small cho xâu ngắn trên 2, 3 chữ cái; max cho tổng độ dài 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
abc = rng.choice(["a", "ab", "abc"]) if small else "ab"
if small:
    words = {"".join(rng.choices(abc, k=rng.randint(1, 4))) for _ in range(rng.randint(1, 6))}
    t = "".join(rng.choices(abc, k=rng.randint(1, 12)))
elif seed % 3 == 0:
    words, t = {"a"}, "a" * 99999
elif seed % 3 == 1:
    words, t = {"a" * 40000 + "b", "a" * 33}, "ab" * 5000 + "a" * 40000
else:
    words = {"".join(rng.choices("abcdefgh", k=rng.randint(4, 8))) for _ in range(8000)}
    t = "".join(rng.choices("abcdefgh", k=50000))
words = sorted(words)
rng.shuffle(words)
q = rng.randint(1, 6) if small else 10**5
print(len(words), q)
for s in words:
    print(s, rng.randint(1, 9) if small else 10**9 - rng.randint(0, 9))
print(t)
for _ in range(q):
    print(*sorted(rng.choices(range(1, len(t) + 1), k=2)))
