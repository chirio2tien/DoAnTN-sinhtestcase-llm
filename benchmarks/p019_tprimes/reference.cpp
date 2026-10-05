#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    const int LIM = 1000000;
    vector<bool> composite(LIM + 1, false);
    composite[0] = composite[1] = true;
    for (int i = 2; (long long)i * i <= LIM; i++)
        if (!composite[i])
            for (int j = i * i; j <= LIM; j += i) composite[j] = true;
    int n;
    cin >> n;
    for (int i = 0; i < n; i++) {
        long long x;
        cin >> x;
        long long r = (long long)sqrtl((long double)x);
        while (r * r > x) r--;
        while ((r + 1) * (r + 1) <= x) r++;
        cout << (r * r == x && !composite[r] ? "YES" : "NO") << "\n";
    }
    return 0;
}
