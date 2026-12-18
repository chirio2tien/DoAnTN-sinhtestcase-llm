#include <bits/stdc++.h>
using namespace std;

const int FAR = 1000000000;

int main() {
    int rows, cols, n;
    cin >> rows >> cols >> n;
    vector<string> g(rows);
    for (string& s : g) cin >> s;
    vector<pair<int, int>> stops;
    for (int r = 0; r < rows; r++)
        for (int c = 0; c < cols; c++)
            if (g[r][c] == 'S') stops.push_back({r, c});
    stops.push_back({0, 0});
    vector<vector<int>> way(n + 1, vector<int>(n + 1));
    for (int i = 0; i <= n; i++) {
        vector<vector<int>> dist(rows, vector<int>(cols, FAR));
        queue<pair<int, int>> todo;
        todo.push(stops[i]);
        dist[stops[i].first][stops[i].second] = 0;
        while (!todo.empty()) {
            auto [r, c] = todo.front();
            todo.pop();
            for (auto [dr, dc] : {pair{0, 1}, {1, 0}, {0, -1}, {-1, 0}}) {
                int x = r + dr, y = c + dc;
                if (x < 0 || y < 0 || x >= rows || y >= cols || g[x][y] == '#' || dist[x][y] != FAR) continue;
                dist[x][y] = dist[r][c] + 1;
                todo.push({x, y});
            }
        }
        for (int j = 0; j <= n; j++) way[i][j] = dist[stops[j].first][stops[j].second];
    }
    int all = (1 << n) - 1, best = FAR;
    // time_[mask][i]: thời gian ít nhất để thăm hết mask và đang đứng ở đền i
    vector<vector<int>> time_(1 << n, vector<int>(n, FAR));
    for (int i = 0; i < n; i++) time_[1 << i][i] = way[n][i];
    for (int mask = 1; mask <= all; mask++)
        for (int i = 0; i < n; i++) {
            if (time_[mask][i] >= FAR) continue;
            for (int j = 0; j < n; j++)
                if (!(mask >> j & 1)) time_[mask | 1 << j][j] = min(time_[mask | 1 << j][j], time_[mask][i] + way[i][j]);
        }
    for (int i = 0; i < n; i++) best = min(best, time_[all][i]);
    cout << (best >= FAR ? -1 : best) << "\n";
}
