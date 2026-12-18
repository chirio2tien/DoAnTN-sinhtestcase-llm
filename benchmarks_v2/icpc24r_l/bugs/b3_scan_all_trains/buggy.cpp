#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;

int main() {
    int q;
    long long s;
    scanf("%lld %d", &s, &q);
    vector<long long> inverse(1000001, 1);
    for (int i = 2; i <= 1000000; i++) inverse[i] = (M - M / i) * inverse[M % i] % M;
    map<pair<int, int>, int> trains;
    long long tails = 0;
    while (q--) {
        char sign;
        int w, v;
        scanf(" %c %d %d", &sign, &w, &v);
        long long tail = w * inverse[v] % M;
        if (sign == '+') {
            tails = (tails + tail) % M;
            trains[{v, w}]++;
        } else {
            tails = (tails - tail + M) % M;
            if (--trains[{v, w}] == 0) trains.erase({v, w});
        }
        int slowest = INT_MAX;
        for (auto& [train, count] : trains) slowest = min(slowest, train.first);
        long long front = trains.empty() ? 0 : s % M * inverse[slowest] % M;
        printf("%lld\n", (front + tails) % M);
    }
}
