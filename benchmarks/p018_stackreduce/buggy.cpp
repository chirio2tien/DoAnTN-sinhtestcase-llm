#include <bits/stdc++.h>
using namespace std;

int reduce(const vector<int>& a) {
    int st[20];
    int top = 0;
    for (size_t i = 0; i < a.size(); i++) {
        if (top > 0 && st[top - 1] == a[i]) {
            top--;
        } else {
            st[top] = a[i];
            top++;
        }
    }
    return top;
}

int main() {
    int n;
    if (!(cin >> n)) return 0;
    vector<int> a(n);
    for (int i = 0; i < n; i++) cin >> a[i];
    cout << reduce(a) << "\n";
    return 0;
}
