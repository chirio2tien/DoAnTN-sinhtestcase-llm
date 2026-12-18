#include <bits/stdc++.h>
using namespace std;

static int countPairs(const vector<int>& masks) {
    unordered_map<int, int> seen;
    seen.reserve(1 << 18);
    long long ans = 0;
    for (int mask : masks) {
        auto it = seen.find(mask);
        if (it != seen.end()) ans += it->second;
        for (int b = 0; b < 26; b++) {
            it = seen.find(mask ^ (1 << b));
            if (it != seen.end()) ans += it->second;
        }
        seen[mask]++;
    }
    return ans;
}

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
    cout << countPairs(masks) << "\n";
}
