#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<long long> a(n);
    for (long long& x : a) scanf("%lld", &x);
    for (int k = n; k > 1; k--)
        for (int i = 0; i + 1 < k; i++) a[i] ^= a[i + 1];
    printf("%lld\n", a[0]);
}
