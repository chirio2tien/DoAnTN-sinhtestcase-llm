"""gen.py <seed> small|max: mọi chế độ đều sinh một số, một từ đúng hoặc một từ sai một chữ không gây nhầm."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
words = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
while True:
    s = rng.choice(words)
    if rng.random() < 0.6:
        i = rng.randrange(len(s))
        s = s[:i] + rng.choice("abcdefghijklmnopqrstuvwxyz") + s[i + 1:]
    if s in words or sum(len(w) == len(s) and sum(a != b for a, b in zip(s, w)) == 1 for w in words) == 1:
        break
if rng.random() < 0.3:
    s = rng.randint(1, 20)
print(s)
