#include <bits/stdc++.h>
using namespace std;

const int V = 1000000;
const long long M = 1000000007;
static int least[V + 1], cnt[V + 1], done[V + 1];

int main() {
    for (int i = 2; i <= V; i++)
        if (least[i] == 0)
            for (int j = i; j <= V; j += i)
                if (least[j] == 0) least[j] = i;
    int n;
    scanf("%d", &n);
    vector<int> a(n + 1);
    for (int i = 1; i <= n; i++) scanf("%d", &a[i]);
    vector<long long> value(n + 1, 1);
    int rounds = 0;
    for (int i = n; i >= 1; i--)
        for (int x = a[i]; x > 1;) {
            int p = least[x], q = 1;
            while (x % p == 0) {
                while (x % p == 0) x /= p;
                q *= p;
                int goal = n - cnt[q]++;
                value[goal] = value[goal] * p % M;
                done[q] = goal == i ? 0 : max(goal - i + (i % 2 == 0), done[q] + 1);
                rounds = max(rounds, done[q]);
            }
        }
    long long sum = 0;
    for (int i = 1; i <= n; i++) sum += value[i];
    printf("%d %lld\n", rounds, sum % M);
}
