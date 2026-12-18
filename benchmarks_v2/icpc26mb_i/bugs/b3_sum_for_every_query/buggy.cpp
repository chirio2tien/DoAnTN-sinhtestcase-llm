#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;
const int N = 100000;
static long long inverse_[N + 1], expected[N + 1];

int main() {
    inverse_[1] = 1;
    for (int i = 2; i <= N; i++) {
        inverse_[i] = (M - M / i) * inverse_[M % i] % M;
        long long pairs = (long long)(i - 1) * (i - 2) / 2;
        expected[i] = (1 + (pairs + 1) % M * inverse_[i]) % M;
    }
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        scanf("%d", &n);
        long long sum = 0;
        for (int i = 2; i <= n; i++) sum = (sum + expected[i]) % M;
        printf("%lld\n", sum);
    }
}
