#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, t;
    scanf("%d %d", &n, &t);
    int k = n / 3 + 1;
    vector<int> p(n);
    iota(p.begin(), p.end(), 1);
    vector<vector<int>> found;
    do {
        int a = 0, b = 0, c = p[0];
        for (int i = 0; i < k; i++) a += p[i];
        for (int i = k - 1; i < 2 * k - 1; i++) b += p[i];
        for (int i = 2 * k - 2; i < n; i++) c += p[i];
        if (a == t && b == t && c == t) found.push_back(p);
    } while (next_permutation(p.begin(), p.end()));
    for (auto& a : found)
        for (int i = 0; i < n; i++) printf("%d%c", a[i], i + 1 < n ? ' ' : '\n');
    printf("%d\n", found.empty() ? -1 : (int)found.size());
}
