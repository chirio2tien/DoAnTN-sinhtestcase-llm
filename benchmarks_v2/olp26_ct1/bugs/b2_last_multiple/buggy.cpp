#include <bits/stdc++.h>
using namespace std;

const int V = 1000000;
static int ca[V + 1], cb[V + 1];
static long long f[V + 1];

static int readInt() {
    int c = getchar_unlocked();
    while (c < '0') c = getchar_unlocked();
    int x = 0;
    while (c >= '0') {
        x = x * 10 + (c - '0');
        c = getchar_unlocked();
    }
    return x;
}

int main() {
    int m = readInt(), n = readInt(), q = readInt();
    for (int i = 0; i < m; i++) ca[readInt()]++;
    for (int i = 0; i < n; i++) cb[readInt()]++;
    for (int d = V; d >= 1; d--) {
        long long x = 0, y = 0;
        for (int k = d; k <= V; k += d) {
            x += ca[k];
            y += cb[k];
        }
        for (int k = 2 * d; k < V; k += d) f[d] -= f[k];
        f[d] += x * y;
    }
    string out;
    out.reserve(q * 8);
    while (q--) {
        out += to_string(f[readInt()]);
        out += ' ';
    }
    puts(out.c_str());
}
