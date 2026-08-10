# Build image doantn-sandbox và smoke-test
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$DockerDir = Join-Path $Root "docker"
$Image = if ($env:DOANTN_SANDBOX_IMAGE) { $env:DOANTN_SANDBOX_IMAGE } else { "doantn-sandbox" }

Write-Host "==> Checking Docker daemon..."
docker info | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker daemon chua chay. Mo Docker Desktop roi thu lai."
}

Write-Host "==> Building $Image from $DockerDir"
docker build -t $Image $DockerDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Smoke: version"
docker run --rm --network=none --memory=256m --cpus=0.5 --pids-limit=64 `
    --security-opt no-new-privileges:true --cap-drop ALL `
    $Image version

Write-Host "==> Smoke: compile+run hello"
$tmp = Join-Path $env:TEMP ("doantn_smoke_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
@"
#include <iostream>
int main(){ int x; if(!(std::cin>>x)) return 1; std::cout<<(x*2)<<"\n"; }
"@ | Set-Content -Path (Join-Path $tmp "hello.cpp") -Encoding ascii

docker run --rm --network=none --memory=256m --cpus=0.5 --pids-limit=64 `
    --security-opt no-new-privileges:true --cap-drop ALL `
    -v "${tmp}:/work" -w /work $Image `
    compile /work/hello.cpp /work/hello.bin
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

"21" | docker run --rm -i --network=none --memory=256m --cpus=0.5 --pids-limit=64 `
    --security-opt no-new-privileges:true --cap-drop ALL `
    -v "${tmp}:/work" -w /work $Image `
    run /work/hello.bin

Write-Host "==> OK sandbox ready: $Image"
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
