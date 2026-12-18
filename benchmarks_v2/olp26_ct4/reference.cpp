#include <bits/stdc++.h>
using namespace std;

typedef unsigned long long ull;

const ull M = 1000000007;
const int N = 50005;

static int m;
static string s, word;

struct Table {
    unsigned way[7][7];
};

static int lc[N], rc[N], size_[N];
static unsigned rank_[N];
static bool flip[N];
static char letter[N];
static Table ahead[N], back[N];

static void join(Table& out, const Table& a, char c, const Table& b) {
    unsigned mid[7][7];
    for (int i = 0; i <= m; i++)
        for (int j = m; j >= i; j--) {
            mid[i][j] = a.way[i][j];
            if (j > i && word[j - 1] == c) mid[i][j] += a.way[i][j - 1];
        }
    for (int i = 0; i <= m; i++)
        for (int j = i; j <= m; j++) {
            ull total = 0;
            for (int k = i; k <= j; k++) total += (ull)mid[i][k] * b.way[k][j];
            out.way[i][j] = total % M;
        }
}

static void pull(int t) {
    size_[t] = size_[lc[t]] + size_[rc[t]] + 1;
    join(ahead[t], ahead[lc[t]], letter[t], ahead[rc[t]]);
    join(back[t], back[rc[t]], letter[t], back[lc[t]]);
}

static void reverse(int t) {
    if (t == 0) return;
    flip[t] = !flip[t];
    swap(lc[t], rc[t]);
    swap(ahead[t], back[t]);
}

static void push(int t) {
    if (!flip[t]) return;
    reverse(lc[t]);
    reverse(rc[t]);
    flip[t] = false;
}

static void split(int t, int k, int& a, int& b) {
    if (t == 0) {
        a = b = 0;
        return;
    }
    push(t);
    if (size_[lc[t]] < k) {
        a = t;
        split(rc[t], k - size_[lc[t]] - 1, rc[t], b);
    } else {
        b = t;
        split(lc[t], k, a, lc[t]);
    }
    pull(t);
}

static int merge(int a, int b) {
    if (a == 0 || b == 0) return a + b;
    if (rank_[a] > rank_[b]) {
        push(a);
        rc[a] = merge(rc[a], b);
        pull(a);
        return a;
    }
    push(b);
    lc[b] = merge(a, lc[b]);
    pull(b);
    return b;
}

static void change(int t, int k, char c) {
    push(t);
    int here = size_[lc[t]] + 1;
    if (k == here) letter[t] = c;
    else if (k < here) change(lc[t], k, c);
    else change(rc[t], k - here, c);
    pull(t);
}

// Nhân hàng ways với bảng của các kí tự l..r trong cây con t
static void walk(int t, int l, int r, ull* ways) {
    if (l > r || t == 0) return;
    if (l == 1 && r == size_[t]) {
        for (int j = m; j >= 0; j--) {
            ull total = 0;
            for (int k = 0; k <= j; k++) total += ways[k] * ahead[t].way[k][j];
            ways[j] = total % M;
        }
        return;
    }
    push(t);
    int here = size_[lc[t]] + 1;
    walk(lc[t], l, min(r, here - 1), ways);
    if (l <= here && here <= r)
        for (int j = m; j > 0; j--)
            if (word[j - 1] == letter[t]) ways[j] = (ways[j] + ways[j - 1]) % M;
    walk(rc[t], max(l, here + 1) - here, r - here, ways);
}

static int build(int l, int r) {
    if (l > r) return 0;
    int t = (l + r) / 2;
    letter[t] = s[t - 1];
    lc[t] = build(l, t - 1);
    rc[t] = build(t + 1, r);
    rank_[t] = max({rank_[t], rank_[lc[t]], rank_[rc[t]]});
    pull(t);
    return t;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n, q;
    cin >> n >> m >> s >> word >> q;
    mt19937 rng(2026);
    for (int i = 1; i <= n; i++) rank_[i] = rng();
    for (int i = 0; i <= m; i++) ahead[0].way[i][i] = back[0].way[i][i] = 1;
    int root = build(1, n);
    while (q--) {
        int type, l, r;
        cin >> type >> l;
        if (type == 1) {
            char c;
            cin >> c;
            change(root, l, c);
            continue;
        }
        cin >> r;
        if (type == 3) {
            ull ways[7] = {1};
            walk(root, l, r, ways);
            cout << ways[m] << "\n";
            continue;
        }
        int a, b, c;
        split(root, r, b, c);
        split(b, l - 1, a, b);
        reverse(b);
        root = merge(merge(a, b), c);
    }
}
