#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

// Số cặp phần tử giống nhau ở size trường đầu tiên, v đã sắp xếp
template <size_t W>
static ll samePairs(const vector<array<ll, W>>& v, int size) {
    ll pairs = 0, run = 0;
    for (size_t i = 1; i < v.size(); i++) {
        run = equal(v[i].begin(), v[i].begin() + size, v[i - 1].begin()) ? run + 1 : 0;
        pairs += run;
    }
    return pairs;
}

int main() {
    int n;
    scanf("%d", &n);
    vector<ll> x(n), y(n);
    for (int i = 0; i < n; i++) scanf("%lld %lld", &x[i], &y[i]);
    vector<array<ll, 3>> lines;
    vector<array<ll, 5>> byDirection, byLength;
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++) {
            ll dx = x[j] - x[i], dy = y[j] - y[i];
            if (dx == 0 && dy == 0) continue;
            if (dx < 0 || (dx == 0 && dy < 0)) {
                dx = -dx;
                dy = -dy;
            }
            ll length = dx * dx + dy * dy, g = __gcd(dx, llabs(dy)), midX = x[i] + x[j], midY = y[i] + y[j];
            dx /= g;
            dy /= g;
            lines.push_back({dx, dy, dx * y[i] - dy * x[i]});
            byDirection.push_back({midX, midY, dx, dy, length});
            byLength.push_back({midX, midY, length, dx, dy});
        }
    sort(lines.begin(), lines.end());
    sort(byDirection.begin(), byDirection.end());
    sort(byLength.begin(), byLength.end());
    // Hai đường chéo của hình bình hành có chung trung điểm và khác phương
    ll parallelograms = samePairs(byDirection, 2) - samePairs(byDirection, 4);
    ll rectangles = samePairs(byLength, 3) - samePairs(byLength, 5);
    ll trapezoids = samePairs(lines, 2) - samePairs(lines, 3) - parallelograms;
    ll rhombi = 0, squares = 0;
    for (size_t i = 0; i < byDirection.size(); i++) {
        auto [midX, midY, dx, dy, length] = byDirection[i];
        bool paired = (i > 0 && byDirection[i - 1][0] == midX && byDirection[i - 1][1] == midY) ||
                      (i + 1 < byDirection.size() && byDirection[i + 1][0] == midX && byDirection[i + 1][1] == midY);
        // Mỗi cặp phương vuông góc chỉ xét một lần, từ phương có dx > 0 và dy <= 0
        if (!paired || dx == 0 || dy > 0) continue;
        array<ll, 5> turned = {midX, midY, -dy, dx, 0};
        auto first = lower_bound(byDirection.begin(), byDirection.end(), turned);
        for (; first != byDirection.end() && equal(turned.begin(), turned.begin() + 4, first->begin()); first++) {
            rhombi++;
            squares += (*first)[4] == length;
        }
    }
    printf("%lld %lld %lld %lld %lld\n", squares, rectangles, rhombi, trapezoids, parallelograms);
}
