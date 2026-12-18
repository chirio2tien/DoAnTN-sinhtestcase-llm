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
    long long ans = 0;
    for (int g = 1; g <= V; g++) {
        int k = start[g + 1] - start[g];
        const int* p = where.data() + start[g] - 1;
        for (int j = 1; j <= k; j++) {
            int good = j, cur = a[p[j]] / g;
            while (cur != 1 && good > 1) cur = __gcd(cur, a[p[--good]] / g);
            if (cur != 1) good = 0;
            int next = j < k ? p[j + 1] : n + 1;
            if (good > 0) ans += (long long)p[good] * (next - p[j]);
        }
    }
    printf("%lld\n", ans);
}
