#include <bits/stdc++.h>
using namespace std;

const long long M = 998244353;

static long long power(long long b, long long e) {
    long long r = 1;
    for (; e > 0; e /= 2, b = b * b % M)
        if (e % 2) r = r * b % M;
    return r;
}

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n, s;
        cin >> n >> s;
        vector<int> open(n + 1), weight(n + 1);
        for (int i = 1; i <= n; i++) cin >> open[i];
        for (int i = 1; i <= n; i++) cin >> weight[i];
        for (int i = 1; i <= n; i++)
            if (open[i])
                for (int j = 2 * i; j <= n; j += i) open[j] ^= 1;
        vector<vector<unsigned>> ways(2, vector<unsigned>(s + 1));
        ways[0][0] = 1;
        for (int i = 1; i <= n; i++) {
            vector<vector<unsigned>> next = ways;
            for (int v = 0; v < 2; v++)
                for (int w = weight[i]; w <= s; w++) next[v ^ open[i]][w] += ways[v][w - weight[i]];
            ways = next;
        }
        long long answer = 0;
        for (int w = 1; w <= s; w++) answer = (answer + (long long)ways[1][w] % M * power(w, M - 2)) % M;
        cout << answer * s % M << "\n";
    }
}
