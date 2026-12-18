#include <bits/stdc++.h>
using namespace std;

int n;
long long C;
vector<pair<int, int>> v;

static bool enough(int d) {
    long long sum = 0;
    for (int i = 0; i < n; i++) {
        if (i > 0 && v[i].first - v[i - 1].first > d) sum = 0;
        sum += v[i].second;
        if (sum >= C) return true;
    }
    return false;
}

int main() {
    scanf("%d %lld", &n, &C);
    v.resize(n);
    for (auto& p : v) scanf("%d", &p.first);
    for (auto& p : v) scanf("%d", &p.second);
    sort(v.begin(), v.end());
    int lo = 0, hi = 1000000000;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (enough(mid)) hi = mid;
        else lo = mid + 1;
    }
    printf("%d\n", lo);
}
