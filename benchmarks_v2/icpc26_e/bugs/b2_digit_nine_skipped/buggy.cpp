#include <bits/stdc++.h>
using namespace std;

int main() {
    int k;
    cin >> k;
    int best = INT_MAX;
    for (int a = 1; a <= 9; a++)
        for (int b = 0; b <= 9; b++)
            for (int c = 1; c <= 9; c++) {
                bool used[10] = {};
                used[a] = used[b] = used[c] = true;
                int d = k * c;
                if (a == b || b == c || a == c || d >= 9 || used[d]) continue;
                used[d] = true;
                for (int e = 0; e <= 9; e++)
                    for (int f = 0; f <= 9; f++)
                        if (e != f && !used[e] && !used[f]) best = min(best, 100 * (a + d) + 10 * (b + e) + c + f);
            }
    cout << best << "\n";
}
