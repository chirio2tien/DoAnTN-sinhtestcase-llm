#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;

static long long power(long long b, long long e) {
    long long r = 1;
    for (; e > 0; e /= 2, b = b * b % M)
        if (e % 2) r = r * b % M;
    return r;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        vector<long long> p(n);
        long long product = 1, parts = 0;
        for (long long& x : p) {
            scanf("%lld", &x);
            product = product * x % M;
        }
        for (int i = 0; i < n; i++) {
            long long others = 1;
            for (int j = 0; j < n; j++)
                if (j != i) others = others * p[j] % M;
            parts = (parts + others) % M;
        }
        long long twice = ((n - 1) * product - parts + 1) % M;
        if (twice < 0) twice += M;
        printf("%lld\n", twice * ((M + 1) / 2) % M);
    }
}
