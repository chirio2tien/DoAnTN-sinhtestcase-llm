#include <bits/stdc++.h>
using namespace std;

static void build(int n, long long k) {
    long long rest = 0;
    int bits = min(n - 1, 60);
    vector<char> before(bits + 1);
    for (long long step = 1; step < k; step++) {
        int i = 0;
        while (before[i]) before[i++] = 0;
        before[i] = 1;
    }
    for (int i = 0; i < bits; i++) rest |= (long long)before[i] << i;
    for (int i = bits - 1; i >= 0; i--)
        if (rest >> i & 1) printf("%d ", i + 2);
    printf("1");
    for (int i = 0; i < n - 1; i++)
        if (i >= bits || !(rest >> i & 1)) printf(" %d", i + 2);
    printf("\n");
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        long long k;
        scanf("%d %lld", &n, &k);
        build(n, k);
    }
}
