#include <bits/stdc++.h>
using namespace std;

static bitset<500> red[500][500];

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
    // red[t][i]: hàng i dịch trái t cột
    for (int i = 0; i < n; i++) {
        for (int j = 0; j <= i; j++) red[0][i][j] = grid[i][j] == '1';
        for (int t = 1; t < n; t++) red[t][i] = red[t - 1][i] >> 1;
    }
    long long ans = 0;
    for (int size = 1; size < n; size++)
        for (int t = 0; t < size; t++)
            for (int i = 0; i + size < n; i++) {
                int count = (red[0][i + t] & red[t][i + size] & red[size - t][i + size - t]).count();
                ans += count;
            }
    printf("%lld\n", ans);
}
