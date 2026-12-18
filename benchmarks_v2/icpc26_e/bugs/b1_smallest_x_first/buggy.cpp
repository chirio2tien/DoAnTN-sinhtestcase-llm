#include <bits/stdc++.h>
using namespace std;

int main() {
    int k;
    cin >> k;
    int best = INT_MAX;
    for (int x = 100; x <= 999 && best == INT_MAX; x++)
        for (int y = 100; y <= 999; y++) {
            int digits[6] = {x / 100, x / 10 % 10, x % 10, y / 100, y / 10 % 10, y % 10};
            int mask = 0;
            for (int d : digits) mask |= 1 << d;
            if (__builtin_popcount(mask) == 6 && digits[3] == k * digits[2]) best = min(best, x + y);
        }
    cout << best << "\n";
}
