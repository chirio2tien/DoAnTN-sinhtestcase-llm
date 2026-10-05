#include <bits/stdc++.h>
using namespace std;

int firstDrop(const vector<int>& a, int n) {
    for (int i = 0; i < n; i++) {
        if (a[i] > a[i + 1]) {
            return i + 1;
        }
    }
    return 0;
}

int main() {
    int n;
    if (!(cin >> n)) return 0;
    vector<int> a(n);
    for (int i = 0; i < n; i++) cin >> a[i];
    cout << firstDrop(a, n) << "\n";
    return 0;
}
