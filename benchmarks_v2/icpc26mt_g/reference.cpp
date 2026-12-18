#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

static long long power(long long b, long long e) {
    long long r = 1;
    for (; e; e >>= 1, b = b * b % M)
        if (e & 1) r = r * b % M;
    return r;
}

// Tổng C(m, j) * (j + 1)^3 = 2^(m - 3) * (m^3 + 9m^2 + 18m + 8) với m = n - 1
int main() {
    long long n;
    cin >> n;
    long long m = n - 1;
    long long x = m % M;
    long long cubic = (x * x % M * x + 9 * x % M * x % M + 18 * x + 8) % M;
    long long scale = power(2, m) * power(8, M - 2) % M;
    cout << cubic * scale % M << "\n";
}
