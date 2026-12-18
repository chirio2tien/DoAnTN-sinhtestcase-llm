#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<int> a(n);
    for (int& x : a) cin >> x;
    for (int x = 0;; x++) {
        int left = 0, right = 0;
        for (int i = 0; i < n; i++) (i < n / 2 ? left : right) += a[i];
        if (left + x == right || left == right + x) {
            cout << x << "\n";
            return 0;
        }
    }
}
