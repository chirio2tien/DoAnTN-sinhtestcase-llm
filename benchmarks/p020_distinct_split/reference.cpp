#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n;
        string s;
        cin >> n >> s;
        vector<int> suffix(n + 1, 0);
        bool seen[26] = {false};
        int cnt = 0;
        for (int i = n - 1; i >= 0; i--) {
            if (!seen[s[i] - 'a']) {
                seen[s[i] - 'a'] = true;
                cnt++;
            }
            suffix[i] = cnt;
        }
        bool pre[26] = {false};
        int left = 0, best = 0;
        for (int i = 0; i + 1 < n; i++) {
            if (!pre[s[i] - 'a']) {
                pre[s[i] - 'a'] = true;
                left++;
            }
            best = max(best, left + suffix[i + 1]);
        }
        cout << best << "\n";
    }
    return 0;
}
