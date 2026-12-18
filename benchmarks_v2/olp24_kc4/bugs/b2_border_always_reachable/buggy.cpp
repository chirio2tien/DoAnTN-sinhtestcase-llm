#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;
static bool blocked[1001][1001];
static int ways[1001][1001];
static long long fact[200005], inv[200005];

static long long power(long long b, long long e) {
    long long r = 1;
    for (; e; e >>= 1, b = b * b % M)
        if (e & 1) r = r * b % M;
    return r;
}

static long long paths(int down, int right) {
    return fact[down + right] * inv[down] % M * inv[right] % M;
}

int main() {
    fact[0] = inv[0] = 1;
    for (int i = 1; i < 200005; i++) fact[i] = fact[i - 1] * i % M;
    inv[200004] = power(fact[200004], M - 2);
    for (int i = 200004; i > 1; i--) inv[i - 1] = inv[i] * i % M;
    int m, n, k;
    scanf("%d %d %d", &m, &n, &k);
    while (k--) {
        int x, y;
        scanf("%d %d", &x, &y);
        blocked[x][y] = true;
    }
    int rows = min(m, 1000), cols = min(n, 1000);
    ways[0][1] = 1;
    for (int i = 1; i <= rows; i++)
        for (int j = 1; j <= cols; j++)
            ways[i][j] = i == 1 || j == 1 ? 1 : blocked[i][j] ? 0 : (ways[i - 1][j] + ways[i][j - 1]) % M;
    long long ans = 0;
    if (m == rows && n == cols) ans = ways[m][n];
    if (m > rows)
        for (int j = 1; j <= cols; j++) ans = (ans + ways[rows][j] * paths(m - rows - 1, n - j)) % M;
    if (n > cols)
        for (int i = 1; i <= rows; i++) ans = (ans + ways[i][cols] * paths(m - i, n - cols - 1)) % M;
    printf("%lld\n", ans);
}
