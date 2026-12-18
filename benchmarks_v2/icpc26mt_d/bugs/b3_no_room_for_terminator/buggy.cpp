#include <bits/stdc++.h>
using namespace std;

const long long LIMIT = 1000000000;
static char path[10000];

static long long choose(int n, int r) {
    r = min(r, n - r);
    long long c = 1;
    for (int i = 0; i < r; i++) {
        c = c * (n - i) / (i + 1);
        if (c >= LIMIT) return LIMIT;
    }
    return c;
}

static long long arrangements(const vector<int>& a) {
    int left = a[0] + a[1] + a[2] + a[3];
    long long result = 1;
    for (int x : a) {
        result *= choose(left, x);
        if (result >= LIMIT) return LIMIT;
        left -= x;
    }
    return result;
}

int main() {
    vector<int> a(4);
    for (int& x : a) cin >> x;
    long long k;
    cin >> k;
    int n = a[0] + a[1] + a[2] + a[3];
    if (arrangements(a) < k) {
        puts("-1");
        return 0;
    }
    for (int i = 0; i < n; i++)
        for (int c = 0; c < 4; c++) {
            if (a[c] == 0) continue;
            a[c]--;
            long long count = arrangements(a);
            if (k <= count) {
                path[i] = "LRUD"[c];
                break;
            }
            k -= count;
            a[c]++;
        }
    puts(path);
}
