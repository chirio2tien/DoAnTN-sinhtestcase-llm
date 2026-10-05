#include <bits/stdc++.h>
using namespace std;

int countDivisors(long long x) {
    int cnt = 0;
    for (long long d = 1; d * d <= x; d++) {
        if (x % d == 0) {
            if (d * d == x) cnt += 1;
            else cnt += 2;
        }
    }
    return cnt;
}

bool isTPrime(long long x) {
    return countDivisors(x) == 3;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    cin >> n;
    for (int i = 0; i < n; i++) {
        long long x;
        cin >> x;
        cout << (isTPrime(x) ? "YES" : "NO") << "\n";
    }
    return 0;
}
