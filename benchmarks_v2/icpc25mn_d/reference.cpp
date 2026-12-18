#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

static long long power(long long b, long long e) {
    long long r = 1;
    for (b %= M; e > 0; e /= 2, b = b * b % M)
        if (e % 2) r = r * b % M;
    return r;
}

int main() {
    long long n;
    int k;
    cin >> n >> k;
    long long answer = 1;
    auto refine = [&](long long p, int e) {
        // value[j]: giá trị kì vọng khi đang có p^j
        vector<long long> value(e + 1, 1), inverse_(e + 2);
        for (int j = 1; j <= e; j++) value[j] = value[j - 1] * p % M;
        for (int j = 1; j <= e + 1; j++) inverse_[j] = power(j, M - 2);
        for (int step = 0; step < k; step++) {
            long long sum = 0;
            for (int j = 0; j <= e; j++) {
                sum += value[j];
                value[j] = sum % M * inverse_[j + 1] % M;
            }
        }
        answer = answer * value[e] % M;
    };
    for (long long p = 2; p * p <= n; p += 1 + p % 2) {
        int e = 0;
        while (n % p == 0) {
            n /= p;
            e++;
        }
        if (e > 0) refine(p, e);
    }
    if (n > 1) refine(n, 1);
    cout << answer << "\n";
}
