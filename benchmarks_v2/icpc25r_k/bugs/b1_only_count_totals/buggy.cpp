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
        int a = count(s.begin(), s.end(), 'K'), b = s.size() - a, need = k / 2 + 1;
        if (a > need || b > need) cout << "CantBe\n";
        else if (a == need) cout << "KayTee\n";
        else if (b == need) cout << "TeaOne\n";
        else cout << "MoveOn\n";
    }
}
