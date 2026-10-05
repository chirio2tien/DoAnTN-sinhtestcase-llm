#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    if (!(cin >> n)) return 0;
    int cnt[101] = {0};
    int best = 0;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        cnt[x]++;
        best = max(best, cnt[x]);
    }
    cout << best << "\n";
    return 0;
}
