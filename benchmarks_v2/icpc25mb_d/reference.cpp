#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

int main() {
    ll n, k, m, p;
    cin >> n >> k >> m >> p;
    if (k == 1) {
        cout << n % p << "\n";
        return 0;
    }
    // Tổng của (n - tổng các mức tăng) trên mọi dãy k - 1 mức tăng trong 1..m
    ll steps = m * (m + 1) / 2 % p;
    ll answer = (n % p * (m % p) + (p - (k - 1) % p) * steps) % p;
    ll power = m % p;
    for (ll e = k - 2; e > 0; e /= 2) {
        if (e % 2) answer = answer * power % p;
        power = power * power % p;
    }
    cout << answer << "\n";
}
