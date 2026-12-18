#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    cin >> n;
    unordered_map<string, long long> cheapest;
    cheapest.reserve(2 * n);
    while (n--) {
        string name;
        long long price;
        cin >> name >> price;
        auto it = cheapest.find(name);
        if (it == cheapest.end()) cheapest[name] = price;
        else it->second = min(it->second, price);
    }
    unsigned long long total = 0;
    for (auto& [name, price] : cheapest) total += price;
    string digits;
    for (; total > 0; total /= 10) digits += char('0' + (int)(total % 10));
    reverse(digits.begin(), digits.end());
    cout << cheapest.size() << " " << digits << "\n";
}
