#include <bits/stdc++.h>
using namespace std;

int distinctIn(const string& s, int from, int to) {
    bool seen[26] = {false};
    int cnt = 0;
    for (int i = from; i < to; i++) {
        int c = s[i] - 'a';
        if (!seen[c]) {
            seen[c] = true;
            cnt++;
        }
    }
    return cnt;
}

int bestSplit(const string& s) {
    int n = s.size();
    bool used[26] = {false};
    int left = 0, best = 0;
    for (int cut = 1; cut < n; cut++) {
        int c = s[cut - 1] - 'a';
        if (!used[c]) {
            used[c] = true;
            left++;
        }
        int right = distinctIn(s, cut, n);
        best = max(best, left + right);
    }
    return best;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int n;
        string s;
        cin >> n >> s;
        cout << bestSplit(s) << "\n";
    }
    return 0;
}
