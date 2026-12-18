#include <bits/stdc++.h>
using namespace std;

static int rows, cols, best = INT_MAX;
static vector<string> g;
static bool onPath[100][100];

static void walk(int r, int c, int hp, int steps) {
    if (r < 0 || c < 0 || r >= rows || c >= cols || onPath[r][c]) return;
    if (g[r][c] == '+') hp--;
    if (hp == 0) return;
    if (g[r][c] == 'D') {
        best = min(best, steps);
        return;
    }
    onPath[r][c] = true;
    walk(r, c + 1, hp, steps + 1);
    walk(r + 1, c, hp, steps + 1);
    walk(r, c - 1, hp, steps + 1);
    walk(r - 1, c, hp, steps + 1);
    onPath[r][c] = false;
}

int main() {
    cin >> rows >> cols;
    g.resize(rows);
    for (string& s : g) cin >> s;
    for (int r = 0; r < rows; r++)
        for (int c = 0; c < cols; c++)
            if (g[r][c] == 'S') walk(r, c, 3, 0);
    cout << (best == INT_MAX ? -1 : best) << "\n";
}
