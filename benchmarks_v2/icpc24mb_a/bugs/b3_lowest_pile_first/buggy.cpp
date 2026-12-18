#include <bits/stdc++.h>
using namespace std;

int main() {
    const int NONE = 1000000000;
    int n, d, limit;
    cin >> n >> d >> limit;
    vector<int> h(n);
    for (int& x : h) cin >> x;
    int total = h[0];
    for (int i = 0; i < n - 1;) {
        int next = -1;
        for (int j = i + 1; j <= min(n - 1, i + d); j++)
            if (abs(h[i] - h[j]) <= limit && (next < 0 || h[j] <= h[next] || j == n - 1)) next = j;
        if (next < 0) {
            total = NONE;
            break;
        }
        total += h[next];
        i = next;
    }
    cout << (total >= NONE ? -1 : total) << "\n";
}
