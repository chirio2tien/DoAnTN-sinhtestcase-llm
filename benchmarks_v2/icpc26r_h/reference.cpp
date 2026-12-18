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
        // Cộng ba đường đi qua x1, x3, x4 rồi trừ hai đường còn lại: 2 * (x1 + x3 + x4 - x8) = n
        if (n % 2) {
            cout << "0\n";
            continue;
        }
        long long ways = 0;
        for (int x1 = 0; x1 <= n; x1++)
            for (int x3 = 0; x1 + x3 <= n; x3++)
                for (int x4 = 0; x3 + x4 <= n && x1 + x4 <= n; x4++) {
                    int x8 = x1 + x3 + x4 - n / 2;
                    if (!fits(1, x1) || !fits(3, x3) || !fits(4, x4) || !fits(8, x8)) continue;
                    for (int x2 = 0; x2 <= n - x3 - x4; x2++) {
                        if (!fits(2, x2) || !fits(5, n - x3 - x4 - x2)) continue;
                        for (int x6 = 0; x6 <= n - x1 - x3; x6++) {
                            int x10 = n - x8 - x2 - x6;
                            if (fits(6, x6) && fits(9, n - x1 - x3 - x6) && fits(10, x10) && fits(7, n - x1 - x4 - x10)) ways++;
                        }
                    }
                }
        cout << ways << "\n";
    }
}
