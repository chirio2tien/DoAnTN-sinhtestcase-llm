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
        // Đặt P = tích mọi p_i: số giá trị x / P không trả được bằng ((n - 1) P - tổng P / p_i + 1) / 2
        long long product = 1, parts = 0;
        for (int i = 0; i < n; i++) {
            long long p;
            scanf("%lld", &p);
            product = product * p % M;
            parts = (parts + power(p, M - 2)) % M;
        }
        long long twice = ((n - 1) * product - product * parts % M + 1) % M;
        if (twice < 0) twice += M;
        printf("%lld\n", twice * ((M + 1) / 2) % M);
    }
}
