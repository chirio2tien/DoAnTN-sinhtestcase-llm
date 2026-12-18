#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

int main() {
    int t;
    cin >> t;
    while (t--) {
        int n;
        cin >> n;
        long long sum = 0, squares = 0;
        for (int i = 0; i < n; i++) {
            long long c;
            cin >> c;
            c %= M;
            sum = (sum + c) % M;
            squares = (squares + c * c) % M;
        }
        long long twice = (sum * sum % M - squares + M) % M;
        cout << twice * ((M + 1) / 2) % M << "\n";
    }
}
