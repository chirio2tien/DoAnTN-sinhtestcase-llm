#include <bits/stdc++.h>
using namespace std;

static int a[1001];

int main() {
    int n, m;
    cin >> n >> m;
    for (int i = 1; i <= n; i++) cin >> a[i];
    int days = 0, total = 0;
    for (int i = 1; i <= n; i++)
        if (a[i] > 0 && a[i] >= m) {
            days++;
            total += a[i];
        }
    cout << days << " " << total << "\n";
}
