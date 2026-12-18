#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        string a, b;
        cin >> n >> a >> b;
        int diff = 0;
        for (int i = 0; i < n; i++) {
            int sign = i % 2 ? -1 : 1;
            diff += sign * ((a[i] - '0') - (b[i] - '0'));
        }
        cout << (diff <= 0 ? "YES" : "NO") << "\n";
    }
}
