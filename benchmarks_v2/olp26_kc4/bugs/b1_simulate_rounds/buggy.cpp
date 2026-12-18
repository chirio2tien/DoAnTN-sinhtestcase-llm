#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    const int V = 1000000;
    const long long M = 1000000007;
    vector<int> least(V + 1);
    for (int i = 2; i <= V; i++)
        if (least[i] == 0)
            for (int j = i; j <= V; j += i)
                if (least[j] == 0) least[j] = i;
    vector<map<int, int>> a(n);
    for (auto& f : a) {
        int x;
        scanf("%d", &x);
        for (; x > 1; x /= least[x]) f[least[x]]++;
    }
    auto divides = [](const map<int, int>& x, const map<int, int>& y) {
        for (auto [p, e] : x) {
            auto it = y.find(p);
            if (it == y.end() || it->second < e) return false;
        }
        return true;
    };
    int rounds = 0;
    while (true) {
        bool ok = true;
        for (int i = 0; i + 1 < n && ok; i++) ok = divides(a[i], a[i + 1]);
        if (ok) break;
        for (int i = rounds % 2; i + 1 < n; i += 2) {
            map<int, int> low, high = a[i + 1];
            for (auto [p, e] : a[i]) {
                auto it = a[i + 1].find(p);
                if (it != a[i + 1].end()) low[p] = min(e, it->second);
                high[p] = max(high[p], e);
            }
            a[i] = low;
            a[i + 1] = high;
        }
        rounds++;
    }
    long long sum = 0;
    for (auto& f : a) {
        long long v = 1;
        for (auto [p, e] : f)
            while (e--) v = v * p % M;
        sum += v;
    }
    printf("%d %lld\n", rounds, sum % M);
}
