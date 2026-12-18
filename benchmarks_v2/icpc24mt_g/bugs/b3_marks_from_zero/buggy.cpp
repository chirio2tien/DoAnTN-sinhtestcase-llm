#include <bits/stdc++.h>
using namespace std;

static bool near_[200][200];

int main() {
    int m, n, p, q;
    cin >> m >> n >> p >> q;
    for (int i = max(1, p - 1); i <= min(m, p + 1); i++)
        for (int j = max(1, q - 1); j <= min(n, q + 1); j++) near_[i][j] = true;
    near_[p][q] = false;
    int total = 0;
    for (int i = 1; i <= m; i++)
        for (int j = 1; j <= n; j++) total += near_[i][j];
    cout << total << "\n";
}
