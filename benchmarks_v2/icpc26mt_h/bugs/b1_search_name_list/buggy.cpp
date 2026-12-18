#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    cin >> n;
    vector<pair<string, long long>> cheapest;
    while (n--) {
        string name;
        long long price;
        cin >> name >> price;
        auto it = find_if(cheapest.begin(), cheapest.end(), [&](auto& p) { return p.first == name; });
        if (it == cheapest.end()) cheapest.push_back({name, price});
        else it->second = min(it->second, price);
    }
    unsigned __int128 total = 0;
    for (auto& [name, price] : cheapest) total += price;
    string digits;
    for (; total > 0; total /= 10) digits += char('0' + (int)(total % 10));
    reverse(digits.begin(), digits.end());
    cout << cheapest.size() << " " << digits << "\n";
}
