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
        int win[2] = {0, 0}, need = k / 2 + 1;
        size_t played = 0;
        while (played < s.size() && max(win[0], win[1]) < need) win[s[played++] == 'K']++;
        if (played < s.size()) cout << "CantBe\n";
        else if (win[1] == need) cout << "KayTee\n";
        else if (win[0] == need) cout << "TeaOne\n";
        else cout << "MoveOn\n";
    }
}
