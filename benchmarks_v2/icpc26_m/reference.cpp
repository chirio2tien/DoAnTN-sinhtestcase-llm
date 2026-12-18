#include <bits/stdc++.h>
using namespace std;

const long long NONE = LLONG_MIN / 4;

struct Node {
    long long sum = 0, best = NONE;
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
        // Lá i giữ a[i] nếu i là món cuối cùng của loại đó trong 1..r; best là tổng hậu tố lớn nhất
        vector<Node> tree(2 * leaves);
        auto place = [&](int i, long long value) {
            int v = i + leaves;
            tree[v] = {value, value};
            for (v /= 2; v > 0; v /= 2) {
                const Node &l = tree[2 * v], &r = tree[2 * v + 1];
                tree[v] = {l.sum + r.sum, max(r.best, l.best + r.sum)};
            }
        };
        vector<int> kind(n), last(n + 1, -1);
        for (int& c : kind) c = readInt();
        long long answer = NONE;
        for (int r = 0; r < n; r++) {
            int a = readInt();
            if (last[kind[r]] >= 0) place(last[kind[r]], 0);
            place(r, a);
            last[kind[r]] = r;
            answer = max(answer, tree[1].best);
        }
        printf("%lld\n", answer);
    }
}
