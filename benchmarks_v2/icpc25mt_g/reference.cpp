#include <bits/stdc++.h>
using namespace std;

const int MOST = 6;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, m, q;
    cin >> n >> m >> q;
    vector<string> g(n);
    for (string& s : g) cin >> s;
    vector<vector<array<int, 3>>> ask(MOST);
    vector<int> answer(q);
    for (int i = 0; i < q; i++) {
        int w, h, k;
        cin >> w >> h >> k;
        if (k < MOST) ask[k].push_back({w, h, i});
    }
    for (int k = 0; k < MOST; k++) {
        if (ask[k].empty()) continue;
        sort(ask[k].begin(), ask[k].end(), greater<>());
        // change[w][len]: thay đổi số dãy cột liên tiếp dài nhất có độ dài len khi w giảm tới giá trị này
        vector<int> change((n + 1) * (m + 1)), next((k + 1) * m, n);
        vector<pair<int, int>> stack_;
        for (int i = n - 1; i >= 0; i--) {
            stack_.clear();
            for (int j = 0; j <= m; j++) {
                int tall = 0;
                if (j < m) {
                    int* stones = &next[j * (k + 1)];
                    if (g[i][j] == '#') {
                        for (int t = k; t > 0; t--) stones[t] = stones[t - 1];
                        stones[0] = i;
                    }
                    tall = stones[k] - i;
                }
                int start = j;
                while (!stack_.empty() && stack_.back().first > tall) {
                    auto [height, from] = stack_.back();
                    stack_.pop_back();
                    int floor_ = stack_.empty() ? tall : max(tall, stack_.back().first);
                    change[height * (m + 1) + j - from]++;
                    change[floor_ * (m + 1) + j - from]--;
                    start = from;
                }
                if (tall > 0 && (stack_.empty() || stack_.back().first < tall)) stack_.push_back({tall, start});
            }
        }
        vector<int> runs(m + 2);
        vector<long long> windows(m + 2);
        size_t at = 0;
        for (int w = n; w >= 1 && at < ask[k].size(); w--) {
            for (int len = 1; len <= m; len++) runs[len] += change[w * (m + 1) + len];
            if (ask[k][at][0] != w) continue;
            long long count = 0;
            windows[m + 1] = 0;
            for (int len = m; len >= 1; len--) {
                count += runs[len];
                windows[len] = windows[len + 1] + count;
            }
            for (; at < ask[k].size() && ask[k][at][0] == w; at++) answer[ask[k][at][2]] = windows[ask[k][at][1]];
        }
    }
    for (int x : answer) cout << x << "\n";
}
