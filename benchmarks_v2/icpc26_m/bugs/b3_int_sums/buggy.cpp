#include <bits/stdc++.h>
using namespace std;

const int NONE = -1000000001;

struct Node {
    int sum = 0, best = NONE;
};

static int readInt() {
    int x = 0, c = getchar_unlocked();
    while (c != '-' && c < '0') c = getchar_unlocked();
    bool negative = c == '-';
    if (negative) c = getchar_unlocked();
    for (; c >= '0'; c = getchar_unlocked()) x = x * 10 + c - '0';
    return negative ? -x : x;
}

int main() {
    int t = readInt();
    while (t--) {
        int n = readInt(), leaves = 1;
        while (leaves < n) leaves *= 2;
        vector<Node> tree(2 * leaves);
        auto place = [&](int i, int value) {
            int v = i + leaves;
            tree[v] = {value, value};
            for (v /= 2; v > 0; v /= 2) {
                const Node &l = tree[2 * v], &r = tree[2 * v + 1];
                tree[v] = {l.sum + r.sum, l.best == NONE ? r.best : max(r.best, l.best + r.sum)};
            }
        };
        vector<int> kind(n), last(n + 1, -1);
        for (int& c : kind) c = readInt();
        int answer = NONE;
        for (int r = 0; r < n; r++) {
            int a = readInt();
            if (last[kind[r]] >= 0) place(last[kind[r]], 0);
            place(r, a);
            last[kind[r]] = r;
            answer = max(answer, tree[1].best);
        }
        printf("%d\n", answer);
    }
}
