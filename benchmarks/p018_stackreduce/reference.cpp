#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    if (!(cin >> n)) return 0;
    vector<int> st;
    for (int i = 0; i < n; i++) {
        int x;
        cin >> x;
        if (!st.empty() && st.back() == x) st.pop_back();
        else st.push_back(x);
    }
    cout << (int)st.size() << "\n";
    return 0;
}
