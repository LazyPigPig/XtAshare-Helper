$ip = "43.142.141.249"
$port = 3306
$tcp = New-Object System.Net.Sockets.TcpClient
$conn = $tcp.BeginConnect($ip, $port, $null, $null)
$wait = $conn.AsyncWaitHandle.WaitOne(5000, $false)
if ($wait) {
    $tcp.EndConnect($conn)
    Write-Host "SUCCESS: Port $port on $ip is OPEN"
} else {
    Write-Host "FAILED: Port $port on $ip is CLOSED or FILTERED"
}
$tcp.Close()
