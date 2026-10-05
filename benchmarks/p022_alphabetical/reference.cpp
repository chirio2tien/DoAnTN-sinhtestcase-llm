#include <bits/stdc++.h>
using namespace std;

bool alphabetical(const string& s) {
    int n = s.size();
    size_t pos = s.find('a');
    if (pos == string::npos) return false;
    int l = pos, r = pos;
    for (char c = 'b'; c < 'a' + n; c++) {
        if (l > 0 && s[l - 1] == c) l--;
        else if (r + 1 < n && s[r + 1] == c) r++;
        else return false;
    }
    return true;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        string s;
        cin >> s;
        cout << (alphabetical(s) ? "YES" : "NO") << "\n";
    }
    return 0;
}
