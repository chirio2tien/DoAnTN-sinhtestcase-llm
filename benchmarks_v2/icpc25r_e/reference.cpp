#include <bits/stdc++.h>
using namespace std;

int main() {
    int t;
    scanf("%d", &t);
    while (t--) {
        int n, m;
        scanf("%d %d", &n, &m);
        vector<int> district(n + 1);
        for (int i = 1; i <= n; i++) scanf("%d", &district[i]);
        // Phường nào cũng thuộc một quận, nên chỉ cần chặn các đường nối thẳng hai quận khác tính chẵn lẻ
        int tolls = 0;
        for (int i = 0; i < m; i++) {
            int u, v;
            scanf("%d %d", &u, &v);
            tolls += district[u] % 2 != district[v] % 2;
        }
        printf("%d\n", tolls);
    }
}
