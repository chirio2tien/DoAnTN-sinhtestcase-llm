#include <bits/stdc++.h>
using namespace std;

static bool kiayaWins(int n, int x, int y, int a, int b) {
    int gap = y - x - 1;
    if (a == b) {
        while (gap > a) gap -= a + 1;
        return gap != 0;
    }
    if (a > b) return gap > 0 || x - 1 > b;
    return gap > 0 && gap <= a && n - y <= a;
}

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, x, y, a, b;
        scanf("%d %d %d %d %d", &n, &x, &y, &a, &b);
        puts(kiayaWins(n, x, y, a, b) ? "Kiaya" : "Zeros");
    }
}
