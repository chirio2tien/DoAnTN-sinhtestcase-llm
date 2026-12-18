#include <bits/stdc++.h>
using namespace std;

static int wins[299999];

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int k;
        static char s[300001];
        scanf("%d %s", &k, s);
        int n = strlen(s), end = n;
        wins[0] = 0;
        for (int i = 1; i <= n; i++) {
            wins[i] = wins[i - 1] + (s[i - 1] == 'K');
            if (2 * max(wins[i], i - wins[i]) > k) end = min(end, i);
        }
        if (end < n) puts("CantBe");
        else if (2 * wins[n] > k) puts("KayTee");
        else if (2 * (n - wins[n]) > k) puts("TeaOne");
        else puts("MoveOn");
    }
}
