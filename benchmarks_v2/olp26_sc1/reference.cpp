#include <bits/stdc++.h>
using namespace std;

const int V = 1000000;
static int least[V + 1], start[V + 2];

static void divisors(int x, vector<int>& out) {
    out = {1};
    while (x > 1) {
        int p = least[x], size = out.size();
        int q = 1;
        while (x % p == 0) {
            x /= p;
            q *= p;
            for (int i = 0; i < size; i++) out.push_back(out[i] * q);
        }
    }
}

int main() {
    for (int i = 2; i <= V; i++)
        if (least[i] == 0)
            for (int j = i; j <= V; j += i)
                if (least[j] == 0) least[j] = i;
    int n;
    scanf("%d", &n);
    vector<int> a(n + 1), d;
    for (int i = 1; i <= n; i++) {
        scanf("%d", &a[i]);
        divisors(a[i], d);
        for (int g : d) start[g + 1]++;
    }
    for (int g = 1; g <= V + 1; g++) start[g] += start[g - 1];
    vector<int> where(start[V + 1]), fill(start, start + V + 1);
    for (int i = 1; i <= n; i++) {
        divisors(a[i], d);
        for (int g : d) where[fill[g]++] = i;
    }
    vector<int> suffix(n + 2);
    long long ans = 0;
    for (int g = 1; g <= V; g++) {
        int k = start[g + 1] - start[g];
        const int* p = where.data() + start[g] - 1;
        int good = 0, mid = 0, tail = 0;
        for (int j = 1; j <= k; j++) {
            tail = __gcd(tail, a[p[j]] / g);
            while (good < j) {
                if (good + 1 > mid) {
                    mid = j;
                    tail = 0;
                    suffix[j + 1] = 0;
                    for (int s = j; s > good; s--) suffix[s] = __gcd(suffix[s + 1], a[p[s]] / g);
                }
                if (__gcd(suffix[good + 1], tail) != 1) break;
                good++;
            }
            int next = j < k ? p[j + 1] : n + 1;
            if (good > 0) ans += (long long)p[good] * (next - p[j]);
        }
    }
    printf("%lld\n", ans);
}
