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
    for (int i = 0; i < n; i++) {
        long long a = readInt();
        if ((i & (n - 1)) == i) ans ^= a;
    }
    printf("%lld\n", ans);
}
