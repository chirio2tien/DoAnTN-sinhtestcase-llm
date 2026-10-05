#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<int> a(n);
        for (int& v : a) cin >> v;
        sort(a.begin(), a.end());
        bool ok = adjacent_find(a.begin(), a.end()) == a.end();
        cout << (ok ? "YES" : "NO") << "\n";
    }
    return 0;
}
