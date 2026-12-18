#include <bits/stdc++.h>
using namespace std;

static int cell[1001][1001], pre[1001][1001];
static long long energy[1001];
static int n, m;

static void load(int len, int i) {
    for (int j = len; j <= m; j++) {
        int square = pre[i][j] - pre[i - len][j] - pre[i][j - len] + pre[i - len][j - len];
        energy[j] = (long long)square * cell[i][j];
    }
}

// Số đoạn liên tiếp có tổng không quá limit
static long long countUpTo(int len, long long limit) {
    long long sum = 0, result = 0;
    int left = len;
    for (int right = len; right <= m; right++) {
        sum += energy[right];
        while (sum > limit) sum -= energy[left++];
        result += right - left + 1;
    }
    return result;
}

static int longest(int len, long long limit) {
    long long sum = 0;
    int left = len, best = 0;
    for (int right = len; right <= m; right++) {
        sum += energy[right];
        while (sum > limit) sum -= energy[left++];
        best = max(best, right - left + 1);
    }
    return best;
}

int main() {
    int q, p;
    scanf("%d %d %d %d", &n, &m, &q, &p);
    for (int i = 1; i <= n; i++)
        for (int j = 1; j <= m; j++) {
            scanf("%d", &cell[i][j]);
            pre[i][j] = cell[i][j] + pre[i - 1][j] + pre[i][j - 1] - pre[i - 1][j - 1];
        }
    while (q--) {
        int len, i;
        long long most;
        scanf("%d %d %lld", &len, &i, &most);
        load(len, i);
        printf("%d\n", longest(len, most));
    }
    while (p--) {
        int len, i;
        long long least, most;
        scanf("%d %d %lld %lld", &len, &i, &least, &most);
        load(len, i);
        printf("%lld\n", countUpTo(len, most) - (least > 0 ? countUpTo(len, least - 1) : 0));
    }
}
