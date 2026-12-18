#include <bits/stdc++.h>
using namespace std;

// result[x]: chi phí đưa x ô đầu về phía trái
static vector<long long> costs(const vector<int>& z) {
    int n = z.size();
    vector<long long> prefix(n + 1), result(n + 1);
    for (int i = 0; i < n; i++) prefix[i + 1] = prefix[i] + z[i];
    for (int x = 0; x <= n; x++) result[x] = x;
    for (long long load = 1; load < prefix[n]; load *= 2) {
        int heavy = 0;
        for (int x = 1; x <= n; x++) {
            while (prefix[x] - prefix[heavy] > load) heavy++;
            result[x] += heavy;
        }
    }
    return result;
}

int main() {
    int c, n;
    scanf("%d %d", &c, &n);
    vector<int> z(n);
    for (int& v : z) scanf("%d", &v);
    vector<long long> left = costs(z);
    reverse(z.begin(), z.end());
    vector<long long> right = costs(z);
    if (c == 1) {
        int x;
        scanf("%d", &x);
        printf("%lld\n", left[x] + right[n - x]);
        return 0;
    }
    int best = 1;
    for (int x = 2; x < n; x++)
        if (left[x] + right[n - x] < left[best] + right[n - best]) best = x;
    printf("%d\n", best);
}
