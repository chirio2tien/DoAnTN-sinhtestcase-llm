#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, m;
    cin >> n >> m;
    vector<vector<pair<int, int>>> results(n);
    for (auto& mine : results) {
        mine = {{0, 0}};
        for (int j = 0; j < m; j++) {
            string kind;
            int p;
            cin >> kind;
            if (kind == "-") continue;
            cin >> p;
            int size = mine.size();
            for (int i = 0; i < size; i++) {
                if (kind == "?") mine.push_back(mine[i]);
                mine[i].first--;
                mine[i].second += p;
            }
        }
        sort(mine.begin(), mine.end());
    }
    for (int i = 0; i < n; i++) {
        long long ahead = 0;
        for (int j = 0; j < n; j++) {
            if (j == i) continue;
            long long pairs = 0;
            size_t k = 0;
            for (auto& mine : results[i]) {
                while (k < results[j].size() && (results[j][k] < mine || (results[j][k] == mine && j < i))) k++;
                pairs += k;
            }
            ahead += pairs * (8192 / results[i].size()) * (8192 / results[j].size());
        }
        long long up = (1LL << 26) + ahead, down = 1LL << 26, g = __gcd(up, down);
        cout << up / g << "/" << down / g << "\n";
    }
}
