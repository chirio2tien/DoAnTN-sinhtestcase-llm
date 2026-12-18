#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, k;
    scanf("%d %d", &n, &k);
    vector<string> grid(n);
    for (int i = 0; i < n; i++) grid[i] = string(i + 1, '1');
    while (k--) {
        int s, row = 0;
        scanf("%d", &s);
        s--;
        while (s > row) s -= ++row;
        grid[row][s] = '0';
    }
    long long ans = 0;
    for (int size = 1; size < n; size++)
        for (int t = 0; t < size; t++)
            for (int i = 0; i + size < n; i++) {
                for (int j = 0; j <= i; j++)
                    if (grid[i + t][j] == '1' && grid[i + size][j + t] == '1' && grid[i + size - t][j + size - t] == '1') ans++;
            }
    printf("%lld\n", ans);
}
