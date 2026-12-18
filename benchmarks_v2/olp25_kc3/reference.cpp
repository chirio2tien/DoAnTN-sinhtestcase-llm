#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    cin >> n;
    unordered_map<int, int> seen;
    seen.reserve(1 << 18);
    long long ans = 0;
    string s;
    for (int i = 0; i < n; i++) {
        cin >> s;
        int mask = 0;
        for (char c : s) mask ^= 1 << (c - 'a');
        auto it = seen.find(mask);
        if (it != seen.end()) ans += it->second;
        for (int b = 0; b < 26; b++) {
            it = seen.find(mask ^ (1 << b));
            if (it != seen.end()) ans += it->second;
        }
        seen[mask]++;
    }
    cout << ans << "\n";
}
