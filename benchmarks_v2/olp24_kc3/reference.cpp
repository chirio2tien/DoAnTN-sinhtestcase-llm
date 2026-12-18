#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

const int V = 1000100;
static int prime[80000];
static bool composite[V + 1];

// 0 nếu tích vượt quá n
static ll build(ll n, const int* p, const int* t) {
    ll m = 1;
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < t[i]; j++) {
            if (m > n / p[i]) return 0;
            m *= p[i];
        }
    return m;
}

int main() {
    int cnt = 0;
    for (int i = 2; i <= V; i++) {
        if (composite[i]) continue;
        prime[cnt++] = i;
        for (ll j = (ll)i * i; j <= V; j += i) composite[j] = true;
    }
    ll n;
    int k;
    cin >> n >> k;
    ll best = 0;
    for (int a = 2; a <= k; a++)
        for (int b = 2; b <= k / a; b++) {
            int c = k / a / b;
            if (a * b * c != k || c < 2) continue;
            int t[3] = {a - 1, b - 1, c - 1};
            for (int i = 0;; i++) {
                ll m = build(n, prime + i, t);
                if (m == 0) break;
                best = max(best, m);
            }
        }
    cout << best << "\n";
}
