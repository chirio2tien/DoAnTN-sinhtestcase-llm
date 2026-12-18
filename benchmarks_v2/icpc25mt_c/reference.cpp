#include <bits/stdc++.h>
using namespace std;

typedef array<int, 2> Two;
const int N = 50005, LOG = 16;
static int up[LOG][N], depth[N], place[N], kids[N], opening[N], pairOf[2 * N];
static array<Two, 2> cost[LOG][N];

// Từ khoảng cách tới (mở, đóng) của một cặp suy ra khoảng cách tới (mở, đóng) của tổ tiên
static Two climb(const Two& d, const array<Two, 2>& step) {
    return {min(d[0] + step[0][0], d[1] + step[1][0]), min(d[0] + step[0][1], d[1] + step[1][1])};
}

int main() {
    int n, q;
    static char s[2 * N];
    scanf("%d %s %d", &n, s + 1, &q);
    vector<int> stack_ = {0};
    int count = 0;
    for (int i = 1; i <= n; i++) {
        if (s[i] == '(') {
            int p = stack_.back(), v = ++count;
            pairOf[i] = v;
            opening[v] = i;
            up[0][v] = p;
            depth[v] = depth[p] + 1;
            place[v] = kids[p]++;
            stack_.push_back(v);
        } else {
            pairOf[i] = stack_.back();
            stack_.pop_back();
        }
    }
    for (int v = 1; v <= count; v++) {
        int p = up[0][v];
        if (p == 0) continue;
        int left = 2 * place[v] + 1, right = 2 * (kids[p] - 1 - place[v]) + 1;
        cost[0][v][0] = {min(left, right + 2), min(left, right) + 1};
        cost[0][v][1] = {min(left, right) + 1, min(right, left + 2)};
    }
    for (int j = 1; j < LOG; j++)
        for (int v = 1; v <= count; v++) {
            int mid = up[j - 1][v];
            up[j][v] = up[j - 1][mid];
            if (up[j][v] == 0) continue;
            for (int side = 0; side < 2; side++) cost[j][v][side] = climb(cost[j - 1][v][side], cost[j - 1][mid]);
        }
    while (q--) {
        int from, to;
        scanf("%d %d", &from, &to);
        int a = pairOf[from], b = pairOf[to];
        if (depth[a] < depth[b]) {
            swap(a, b);
            swap(from, to);
        }
        int sideA = opening[a] != from, sideB = opening[b] != to;
        Two da = {sideA, !sideA}, db = {sideB, !sideB};
        for (int j = LOG - 1; j >= 0; j--)
            if (depth[a] - (1 << j) >= depth[b]) {
                da = climb(da, cost[j][a]);
                a = up[j][a];
            }
        if (a == b) {
            printf("%d\n", da[sideB]);
            continue;
        }
        for (int j = LOG - 1; j >= 0; j--)
            if (up[j][a] != up[j][b]) {
                da = climb(da, cost[j][a]);
                db = climb(db, cost[j][b]);
                a = up[j][a];
                b = up[j][b];
            }
        if (place[a] > place[b]) {
            swap(a, b);
            swap(da, db);
        }
        int parent = up[0][a];
        int best = da[1] + 2 * (place[b] - place[a]) - 1 + db[0];
        // Vòng qua cặp ngoặc bao ngoài
        if (parent > 0) best = min(best, da[0] + 2 * place[a] + 3 + 2 * (kids[parent] - 1 - place[b]) + db[1]);
        printf("%d\n", best);
    }
}
