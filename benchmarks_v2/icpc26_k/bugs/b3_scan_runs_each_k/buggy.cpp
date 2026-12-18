#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        string s;
        cin >> s;
        int n = s.size();
        int longest = 0;
        vector<int> runs;
        for (int i = 0, j; i < n; i = j) {
            j = i + 1;
            while (j < n && s[j] == s[i]) j++;
            runs.push_back(j - i);
            longest = max(longest, j - i);
        }
        string out;
        for (int k = 1; k <= n; k++) {
            long long total = 0;
            for (int len : runs) total += max(0, len - k + 1);
            if (k > 1 && k <= longest) total -= min(k, longest - k + 1);
            out += to_string(total) + (k < n ? ' ' : '\n');
        }
        cout << out;
    }
}
