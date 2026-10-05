#include <bits/stdc++.h>
using namespace std;

int maxFreq(const vector<int>& a) {
    int cnt[100] = {0};
    int best = 0;
    for (size_t i = 0; i < a.size(); i++) {
        cnt[a[i]]++;
        if (cnt[a[i]] > best) best = cnt[a[i]];
    }
    return best;
}

int main() {
    int n;
    if (!(cin >> n)) return 0;
    vector<int> a(n);
    for (int i = 0; i < n; i++) cin >> a[i];
    cout << maxFreq(a) << "\n";
    return 0;
}
