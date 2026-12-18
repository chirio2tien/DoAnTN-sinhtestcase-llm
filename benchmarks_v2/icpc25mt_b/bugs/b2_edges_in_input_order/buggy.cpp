#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> luck(n + 1);
    for (int i = 1; i < n; i++) {
        int u, v, w;
        scanf("%d %d %d", &u, &v, &w);
        luck[v] = luck[u] ^ w;
    }
    long long total = 0;
    for (int b = 0; b < 26; b++) {
        long long ones = 0;
        for (int v = 1; v <= n; v++) ones += luck[v] >> b & 1;
        total += ones * (n - ones) << b;
    }
    printf("%lld\n", total);
}
