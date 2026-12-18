#include <bits/stdc++.h>
using namespace std;

int main() {
    const int NONE = 1000000000;
    int n, d, limit;
    cin >> n >> d >> limit;
    vector<int> h(n), best(n, NONE);
    for (int& x : h) cin >> x;
    best[0] = h[0];
    for (int i = 1; i < n; i++)
        for (int j = max(0, i - d); j < i; j++)
            if (abs(h[i] - h[j]) <= limit) best[i] = min(best[i], best[j] + h[i]);
    cout << (best[n - 1] >= NONE ? -1 : best[n - 1]) << "\n";
}
