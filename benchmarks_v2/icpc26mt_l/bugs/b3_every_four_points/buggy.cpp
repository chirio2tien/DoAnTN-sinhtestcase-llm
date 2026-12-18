#include <bits/stdc++.h>
using namespace std;

typedef long long ll;
static int n;
static ll x[1000], y[1000];

static ll cross(int a, int b, int c, int d) { return (x[b] - x[a]) * (y[d] - y[c]) - (y[b] - y[a]) * (x[d] - x[c]); }

static ll length(int a, int b) { return (x[a] - x[b]) * (x[a] - x[b]) + (y[a] - y[b]) * (y[a] - y[b]); }

int main() {
    scanf("%d", &n);
    for (int i = 0; i < n; i++) scanf("%lld %lld", &x[i], &y[i]);
    ll s = 0, r = 0, h = 0, t = 0, p = 0;
    for (int a = 0; a < n; a++)
        for (int b = a + 1; b < n; b++)
            for (int c = b + 1; c < n; c++) {
                if (cross(a, b, a, c) == 0) continue;
                for (int d = c + 1; d < n; d++) {
                    if (cross(a, b, a, d) == 0 || cross(a, c, a, d) == 0 || cross(b, c, b, d) == 0) continue;
                    int sides[3][4] = {{a, b, c, d}, {a, c, b, d}, {a, d, b, c}}, parallel = 0, diagonal = 0;
                    for (int i = 0; i < 3; i++)
                        if (cross(sides[i][0], sides[i][1], sides[i][2], sides[i][3]) == 0) parallel++;
                        else diagonal = i;
                    if (parallel > 0) t++;
                    if (parallel < 2) continue;
                    auto [i, j, k, l] = sides[diagonal];
                    bool same = length(i, j) == length(k, l);
                    bool right = (x[j] - x[i]) * (x[l] - x[k]) + (y[j] - y[i]) * (y[l] - y[k]) == 0;
                    p++;
                    r += same;
                    h += right;
                    s += same && right;
                }
            }
    printf("%lld %lld %lld %lld %lld\n", s, r, h, t, p);
}
