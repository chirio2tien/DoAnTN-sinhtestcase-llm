#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

static long long power(long long a, int e) {
    long long r = 1;
    for (; e > 0; e /= 2) {
        if (e % 2) r = r * a % M;
        a = a * a % M;
    }
    return r;
}

static long long factorial(int n) {
    long long r = 1;
    for (int i = 2; i <= n; i++) r = r * i % M;
    return r;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, m;
        scanf("%d %d", &n, &m);
        printf("%lld\n", power(factorial(n), m) * power(factorial(m), n) % M);
    }
}
