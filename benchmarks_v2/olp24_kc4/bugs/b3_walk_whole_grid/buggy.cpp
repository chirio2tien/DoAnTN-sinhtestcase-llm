#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;
static bool blocked[1001][1001];

int main() {
    int m, n, k;
    scanf("%d %d %d", &m, &n, &k);
    while (k--) {
        int x, y;
        scanf("%d %d", &x, &y);
        blocked[x][y] = true;
    }
    vector<int> ways(n + 1);
    ways[1] = 1;
    for (int i = 1; i <= m; i++)
        for (int j = 1; j <= n; j++) {
            bool stop = i <= 1000 && j <= 1000 && blocked[i][j];
            ways[j] = stop ? 0 : (ways[j] + ways[j - 1]) % M;
        }
    printf("%d\n", ways[n]);
}
