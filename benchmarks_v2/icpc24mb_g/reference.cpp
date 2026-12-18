#include <bits/stdc++.h>
using namespace std;

static int zeroAt[500001], nextOne[500001], zerosBefore[500001];

int main() {
    int n;
    static char s[500002];
    scanf("%d %s", &n, s);
    int zeros = 0, best = 0;
    for (int i = 0; i < n; i++) {
        zerosBefore[i] = zeros;
        if (s[i] == '0') zeroAt[++zeros] = i;
        else best++;
    }
    nextOne[n] = n;
    for (int i = n - 1; i >= 0; i--) nextOne[i] = s[i] == '1' ? i : nextOne[i + 1];
    // gap: số chữ số 0 đứng trước, giữa và sau các chữ số 1 được giữ lại
    for (int gap = 1; gap <= zeros / 2; gap++) {
        int ones = 0, used = 0;
        while (used + 2 * gap <= zeros) {
            int one = nextOne[zeroAt[used + gap]];
            if (one == n || zerosBefore[one] + gap > zeros) break;
            ones++;
            used = zerosBefore[one];
        }
        if (ones > 0) best = max(best, ones + (ones + 1) * gap);
    }
    printf("%d\n", best);
}
