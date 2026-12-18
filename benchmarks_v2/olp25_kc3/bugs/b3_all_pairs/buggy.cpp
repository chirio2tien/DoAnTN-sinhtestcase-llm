#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    cin >> n;
    vector<int> masks(n);
    string s;
    for (int& mask : masks) {
        cin >> s;
        for (char c : s) mask ^= 1 << (c - 'a');
    }
    long long ans = 0;
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++)
            if (__builtin_popcount(masks[i] ^ masks[j]) <= 1) ans++;
    cout << ans << "\n";
}
