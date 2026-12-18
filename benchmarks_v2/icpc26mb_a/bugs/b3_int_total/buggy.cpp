#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    scanf("%d", &n);
    vector<int> a(n);
    int total = 0;
    int left = 0, runStart = 0, dir = 0;
    for (int i = 0; i < n; i++) {
        scanf("%d", &a[i]);
        if (i > 0 && a[i] != a[i - 1]) {
            int d = a[i] > a[i - 1] ? 1 : -1;
            if (d == dir) left = runStart;
            dir = d;
            runStart = i;
        }
        total += i - left;
    }
    printf("%d\n", total);
}
