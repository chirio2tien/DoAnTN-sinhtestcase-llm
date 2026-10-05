#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    if (!(cin >> n)) return 0;
    vector<int> a(n);
    for (int i = 0; i < n; i++) cin >> a[i];
    for (int i = 0; i + 1 < n; i++) {
        if (a[i] > a[i + 1]) {
            cout << i + 1 << "\n";
            return 0;
        }
    }
    cout << 0 << "\n";
    return 0;
}
