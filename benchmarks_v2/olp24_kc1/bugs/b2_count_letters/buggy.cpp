#include <bits/stdc++.h>
using namespace std;

static bool dropOne(const string& u, const string& s) {
    int cnt[26] = {};
    for (char c : u) cnt[c - 'A']++;
    for (char c : s) cnt[c - 'A']--;
    for (int x : cnt)
        if (x < 0) return false;
    return true;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    string z;
    cin >> n >> z;
    if (n % 2 == 0) {
        cout << "No Solution\n";
        return 0;
    }
    int h = n / 2;
    string a = z.substr(h + 1), b = z.substr(0, h);
    bool okA = dropOne(z.substr(0, h + 1), a);
    bool okB = dropOne(z.substr(h), b);
    if (okA && okB && a != b) cout << "Multiple Solutions\n";
    else if (okA) cout << a << "\n";
    else if (okB) cout << b << "\n";
    else cout << "No Solution\n";
}
