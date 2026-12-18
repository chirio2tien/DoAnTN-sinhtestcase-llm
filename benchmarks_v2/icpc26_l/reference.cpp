#include <bits/stdc++.h>
using namespace std;

const int WIDTH = 260001;
static long long better[14 * WIDTH + 1], earlier[14 * WIDTH], own[14 * WIDTH];

int main() {
    int n, m;
    cin >> n >> m;
    // place: thứ tự của kết quả (số bài giảm dần rồi penalty tăng dần); mỗi đội có tổng trọng số 2^13
    vector<vector<int>> place(n);
    for (auto& mine : place) {
        vector<pair<int, int>> results = {{0, 0}};
        for (int j = 0; j < m; j++) {
            string kind;
            int p;
            cin >> kind;
            if (kind == "-") continue;
            cin >> p;
            int size = results.size();
            for (int i = 0; i < size; i++) {
                if (kind == "?") results.push_back(results[i]);
                results[i].first++;
                results[i].second += p;
            }
        }
        for (auto [solved, penalty] : results) mine.push_back((13 - solved) * WIDTH + penalty);
        for (int x : mine) better[x + 1] += 8192 / mine.size();
    }
    for (int x = 0; x < 14 * WIDTH; x++) better[x + 1] += better[x];
    for (auto& mine : place) {
        long long weight = 8192 / mine.size(), ahead = 0, tied = 0;
        for (int x : mine) {
            ahead += weight * (better[x] + earlier[x]);
            own[x] += weight;
        }
        for (int x : mine) tied += weight * own[x];
        // Bỏ các cặp kết quả của chính đội này
        ahead -= ((1LL << 26) - tied) / 2;
        for (int x : mine) {
            own[x] = 0;
            earlier[x] += weight;
        }
        long long up = (1LL << 26) + ahead, down = 1LL << 26, g = __gcd(up, down);
        cout << up / g << "/" << down / g << "\n";
    }
}
