#include <bits/stdc++.h>
using namespace std;

static int n, y[11];

static bool fits(int cell, int value) { return value >= 0 && (y[cell] < 0 || y[cell] == value); }

int main() {
    int t;
    cin >> t;
    while (t--) {
        cin >> n;
        for (int i = 1; i <= 10; i++) cin >> y[i];
        long long ways = 0;
        for (int x1 = 0; x1 <= n; x1++)
            for (int x3 = 0; x1 + x3 <= n; x3++)
                for (int x4 = 0; x3 + x4 <= n && x1 + x4 <= n; x4++)
                    for (int x2 = 0; x2 <= n - x3 - x4; x2++)
                        for (int x6 = 0; x6 <= n - x1 - x3; x6++)
                            for (int x7 = 0; x7 <= n - x1 - x4; x7++)
                                for (int x8 = 0; x8 <= n; x8++) {
                                    int x5 = n - x2 - x3 - x4, x9 = n - x1 - x3 - x6, x10 = n - x1 - x4 - x7;
                                    if (x2 + x6 + x8 + x10 != n || x5 + x7 + x8 + x9 != n) continue;
                                    if (!fits(1, x1) || !fits(2, x2) || !fits(3, x3) || !fits(4, x4) || !fits(5, x5)) continue;
                                    if (fits(6, x6) && fits(7, x7) && fits(8, x8) && fits(9, x9) && fits(10, x10)) ways++;
                                }
        cout << ways << "\n";
    }
}
