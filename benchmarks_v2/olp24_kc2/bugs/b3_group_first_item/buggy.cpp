#include <bits/stdc++.h>
using namespace std;

int n;
long long C;
vector<pair<int, int>> v;

static bool enough(int d) {
    long long sum = v[0].second;
    if (sum >= C) return true;
    for (int i = 1; i < n; i++) {
        if (v[i].first - v[i - 1].first > d) sum = 0;
        else sum += v[i].second;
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
