#include <bits/stdc++.h>
using namespace std;

int n, k;
string s;
vector<long long> p;
vector<int> last;

static bool feasible(long long cap) {
    const int INF = 1e9;
    vector<int> dp(n + 1, INF);
    dp[0] = 0;
    int lo = 0;
    for (int i = 1; i <= n; i++) {
        while (p[i] - p[lo] > cap) lo++;
        if (lo < last[i] && dp[lo] < INF) dp[i] = dp[lo] + 1;
    }
    return dp[n] <= k;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cin >> n >> k;
    p.assign(n + 1, 0);
    last.assign(n + 1, 0);
    for (int i = 1; i <= n; i++) {
        cin >> p[i];
        p[i] += p[i - 1];
    }
    cin >> s;
    for (int i = 1; i <= n; i++) last[i] = s[i - 1] == '1' ? i : last[i - 1];
    long long lo = 1, hi = p[n];
    while (lo < hi) {
        long long mid = (lo + hi) / 2;
        if (feasible(mid)) hi = mid;
        else lo = mid + 1;
    }
    cout << lo << "\n";
}
