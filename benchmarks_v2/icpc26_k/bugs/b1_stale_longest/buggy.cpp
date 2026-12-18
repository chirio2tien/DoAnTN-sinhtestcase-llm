#include <bits/stdc++.h>
using namespace std;

static int longest = 0;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        string s;
        cin >> s;
        int n = s.size();
        vector<int> runs(n + 2, 0);
        for (int i = 0, j; i < n; i = j) {
            j = i + 1;
            while (j < n && s[j] == s[i]) j++;
            runs[j - i]++;
            longest = max(longest, j - i);
        }
        vector<long long> ans(n + 1);
        long long atLeast = 0, total = 0;
        for (int k = n; k >= 1; k--) {
            atLeast += runs[k];
            total += atLeast;
            ans[k] = total;
            if (k > 1 && k <= longest) ans[k] -= min(k, longest - k + 1);
        }
        string out;
        for (int k = 1; k <= n; k++) out += to_string(ans[k]) + (k < n ? ' ' : '\n');
        cout << out;
    }
}
