#include <bits/stdc++.h>
using namespace std;

int main() {
    long long n, a, b;
    cin >> n >> a >> b;
    vector<int> h(n);
    for (int& x : h) scanf("%d", &x);
    vector<int> sorted(h);
    nth_element(sorted.begin(), sorted.begin() + n / 2, sorted.end());
    int middle = sorted[n / 2];
    int shortFirst = 0;
    int seen = 0;
    for (int i = 0; i < n; i++)
        if (h[i] < middle) shortFirst += i - seen++;
    long long swaps = min((long long)shortFirst, n / 2 * (n / 2) - shortFirst);
    cout << min(2 * b, b + swaps * a) << "\n";
}
