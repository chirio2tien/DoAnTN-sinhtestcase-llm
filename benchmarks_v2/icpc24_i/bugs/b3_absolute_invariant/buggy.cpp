#include <bits/stdc++.h>
using namespace std;

static int balance(const string& s) {
    int x = 0;
    for (size_t i = 0; i < s.size(); i++)
        if (s[i] == '1') x += i % 2 ? -1 : 1;
    return abs(x);
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        string a, b;
        cin >> n >> a >> b;
        cout << (balance(a) == balance(b) ? "YES" : "NO") << "\n";
    }
}
