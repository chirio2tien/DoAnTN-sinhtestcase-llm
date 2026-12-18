#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        vector<int> a(n);
        for (int& x : a) cin >> x;
        int sum = accumulate(a.begin(), a.end(), 0);
        int pos = 0;
        for (int i = 1; i < n; i++)
            if (abs(a[i] * n - sum) > abs(a[pos] * n - sum)) pos = i;
        a.erase(a.begin() + pos);
        cout << *max_element(a.begin(), a.end()) - *min_element(a.begin(), a.end()) << "\n";
    }
}
