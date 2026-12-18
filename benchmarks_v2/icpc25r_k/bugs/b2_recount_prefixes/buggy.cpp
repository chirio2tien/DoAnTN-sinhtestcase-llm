#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int t;
    cin >> t;
    while (t--) {
        int k;
        string s;
        cin >> k >> s;
        string verdict = "MoveOn";
        for (size_t len = 1; len <= s.size(); len++) {
            int a = 0, b = 0;
            for (size_t i = 0; i < len; i++) {
                if (s[i] == 'K') a++;
                else b++;
            }
            if (2 * a > k || 2 * b > k) {
                verdict = len < s.size() ? "CantBe" : a > b ? "KayTee" : "TeaOne";
                break;
            }
        }
        cout << verdict << "\n";
    }
}
