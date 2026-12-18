#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;

int main() {
    int q;
    long long s;
    scanf("%lld %d", &s, &q);
    vector<long long> inverse(1000001, 1);
    for (int i = 2; i <= 1000000; i++) inverse[i] = (M - M / i) * inverse[M % i] % M;
    map<int, int> speeds;
    int slowest = INT_MAX;
    long long tails = 0;
    while (q--) {
        char sign;
        int w, v;
        scanf(" %c %d %d", &sign, &w, &v);
        long long tail = w * inverse[v] % M;
        if (sign == '+') {
            tails = (tails + tail) % M;
            speeds[v]++;
            slowest = min(slowest, v);
        } else {
            tails = (tails - tail + M) % M;
            if (--speeds[v] == 0) speeds.erase(v);
            if (speeds.empty()) slowest = INT_MAX;
        }
        long long front = speeds.empty() ? 0 : s % M * inverse[slowest] % M;
        printf("%lld\n", (front + tails) % M);
    }
}
