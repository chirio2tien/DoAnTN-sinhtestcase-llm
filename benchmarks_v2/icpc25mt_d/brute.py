words = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
         "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]
s = input().strip()
if s.isdigit():
    print(words[int(s)])
elif s in words:
    print(words.index(s))
else:
    abc = "abcdefghijklmnopqrstuvwxyz"
    print(next(words.index(t) for i in range(len(s)) for c in abc if (t := s[:i] + c + s[i + 1:]) in words))
