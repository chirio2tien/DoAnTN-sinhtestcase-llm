#include <bits/stdc++.h>
using namespace std;

const long long M = 1000000007;

int main() {
    int n, k;
    cin >> n >> k;
    vector<int> a(n);
    for (int& x : a) cin >> x;
    vector<vector<long long>> choose(k + 1, vector<long long>(k + 1));
    for (int i = 0; i <= k; i++)
        for (int j = 0; j <= i; j++) choose[i][j] = j == 0 ? 1 : choose[i - 1][j - 1] + choose[i - 1][j];
    // ways[used][on]: used ngày đã chọn xong đầu trái, on đoạn trong số đó đang phủ cây hiện tại
    vector<vector<long long>> ways(k + 1, vector<long long>(k + 1));
    for (int open = 0; open <= k; open++) ways[open][open] = choose[k][open];
    for (int i = 1; i < n; i++) {
        vector<vector<long long>> next(k + 1, vector<long long>(k + 1));
        for (int used = 0; used <= k; used++)
            for (int on = 0; on <= used; on++)
                for (int close = 0; close <= on; close++)
                    for (int open = 0; used + open <= k; open++) {
                        if (a[i] + open - close <= a[i - 1]) continue;
                        auto& cell = next[used + open][on - close + open];
                        cell = (cell + ways[used][on] * choose[on][close] % M * choose[k - used][open]) % M;
                    }
        ways = next;
    }
    long long total = 0;
    for (int on = 0; on <= k; on++) total += ways[k][on];
    cout << total % M << "\n";
}
