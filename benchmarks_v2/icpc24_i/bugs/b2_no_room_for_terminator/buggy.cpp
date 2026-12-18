#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n;
        char a[100], b[100];
        scanf("%d %s %s", &n, a, b);
        int diff = 0;
        for (int i = 0; i < n; i++) {
            int sign = i % 2 ? -1 : 1;
            diff += sign * ((a[i] - '0') - (b[i] - '0'));
        }
        puts(diff == 0 ? "YES" : "NO");
    }
}
