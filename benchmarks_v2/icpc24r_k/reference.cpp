#include <bits/stdc++.h>
using namespace std;

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return x;
}

int main() {
    int t = readInt();
    while (t--) {
        int n = readInt();
        vector<int> a(n);
        for (int& x : a) x = readInt();
        sort(a.begin(), a.end());
        // Hành lang khác m tốn ít nhất 2 giây, nên chỉ cần thử m bằng một giá trị có trong dãy
        long long best = 2LL * n;
        for (int i = 0, end; i < n; i = end) {
            end = i;
            while (end < n && a[end] == a[i]) end++;
            long long gain = end - i, extra = 0;
            for (int j = end; j < n && extra < gain; j++) extra += a[j] / a[i] + (a[j] % a[i] ? 2 : 0) - 2;
            best = min(best, 2LL * n - gain + extra);
        }
        printf("%lld\n", best);
    }
}
