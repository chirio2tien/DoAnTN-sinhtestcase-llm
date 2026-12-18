#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

static long long power(long long b, long long e) {
    long long r = 1;
    while (e--) r = r * b % M;
    return r;
}

int main() {
    long long n;
    cin >> n;
    long long m = n - 1;
    long long x = m % M;
    long long cubic = (x * x % M * x + 9 * x % M * x % M + 18 * x + 8) % M;
    long long scale = power(2, m) * 125000001 % M;
    cout << cubic * scale % M << "\n";
}
