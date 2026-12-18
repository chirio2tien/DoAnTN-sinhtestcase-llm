#include <bits/stdc++.h>
using namespace std;

// Các số đứng trước 1 giảm dần, các số sau 1 tăng dần; bit i của k - 1 cho biết số i + 2 có đứng trước 1 không
static void build(int n, long long k) {
    long long rest = k - 1;
    int bits = min(n - 1, 60);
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
