#include <bits/stdc++.h>
using namespace std;

bool hasOddDivisor(long long n) {
    if (n % 2 == 1) {
        return true;
    }
    for (long long d = 2; d * d <= n; d++) {
        if (n % d == 0) {
            if (d % 2 == 1) return true;
            if ((n / d) % 2 == 1) return true;
        }
    }
    return false;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        long long n;
        cin >> n;
        cout << (hasOddDivisor(n) ? "YES" : "NO") << "\n";
    }
    return 0;
}
