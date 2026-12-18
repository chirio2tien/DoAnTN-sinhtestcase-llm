#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;
static int fact[10000001];

static long long power(long long a, int e) {
    long long r = 1;
    for (; e > 0; e /= 2) {
        if (e % 2) r = r * a % M;
        a = a * a % M;
    }
    return r;
}

int main() {
    int t;
    scanf("%d", &t);
    vector<pair<int, int>> ask(t);
    int top = 1;
    for (auto& [n, m] : ask) {
        scanf("%d %d", &n, &m);
        top = max({top, n, m});
    }
    fact[0] = 1;
    for (int i = 1; i <= top; i++) fact[i] = (long long)fact[i - 1] * i % M;
    for (auto [n, m] : ask) printf("%lld\n", power(fact[n], m) * power(fact[m], n) % M);
}
