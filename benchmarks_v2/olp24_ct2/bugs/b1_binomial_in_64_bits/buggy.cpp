#include <bits/stdc++.h>
using namespace std;

static long long readInt() {
    long long x = 0;
    int c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int n = readInt();
    long long ans = 0;
    unsigned long long binomial = 1;
    for (int i = 0; i < n; i++) {
        long long a = readInt();
        if (binomial % 2 == 1) ans ^= a;
        binomial = binomial * (n - 1 - i) / (i + 1);
    }
    printf("%lld\n", ans);
}
