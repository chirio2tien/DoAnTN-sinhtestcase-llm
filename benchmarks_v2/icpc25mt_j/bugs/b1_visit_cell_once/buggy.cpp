#include <bits/stdc++.h>
using namespace std;

int main() {
    int rows, cols;
    cin >> rows >> cols;
    vector<string> g(rows);
    for (string& s : g) cin >> s;
    vector<int> dist(rows * cols * 4, -1);
    queue<int> todo;
    for (int i = 0; i < rows * cols; i++)
        if (g[i / cols][i % cols] == 'S') {
            dist[i * 4 + 3] = 0;
            todo.push(i * 4 + 3);
        }
    while (!todo.empty()) {
        int state = todo.front(), hp = state % 4, r = state / 4 / cols, c = state / 4 % cols;
        todo.pop();
        if (g[r][c] == 'D') {
            cout << dist[state] << "\n";
            return 0;
        }
        for (auto [dr, dc] : {pair{0, 1}, {1, 0}, {0, -1}, {-1, 0}}) {
            int nr = r + dr, nc = c + dc;
            if (nr < 0 || nc < 0 || nr >= rows || nc >= cols) continue;
            int left = hp - (g[nr][nc] == '+');
            int next = (nr * cols + nc) * 4 + left;
            int cell = next - left;
            if (left == 0 || max({dist[cell + 1], dist[cell + 2], dist[cell + 3]}) != -1) continue;
            dist[next] = dist[state] + 1;
            todo.push(next);
        }
    }
    cout << "-1\n";
}
