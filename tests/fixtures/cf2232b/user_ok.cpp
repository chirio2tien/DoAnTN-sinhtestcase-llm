#include <bits/stdc++.h>
using namespace std;
#define int long long
#define cin(a) for(auto &x:a)cin>>x;
#define all(b) b.begin(),b.end()
#define X first
#define Y second
const int INF = 1e18;
const int MOD = 1e9+7;
const int MAX = 200005;
const int dx[] = {-1, 1, 0, 0};
const int dy[] = {0, 0, -1, 1};
 
void clover()
{
    int n;
    cin>>n;
    vector<int> a(n);
    int ans=0,sum=0;
    for(int i=0;i<n;i++){
       cin>>a[i];
       sum+=a[i];
       if(i==0){cout<<a[i]<<" ";ans=a[i];}
       else
       if(ans>sum/(i+1)){cout<<sum/(i+1)<<" ";ans=sum/(i+1);}
       else cout<<ans<<" ";
    }
    
}
main()
{
    ios_base::sync_with_stdio(false); cin.tie(0);
 
    int t=1;
    cin>>t;
    while(t--)
    {
        clover();
        cout<<endl;
    }
    return 0;
}
