<?php
/* AMFX TRADER backend (PHP 8+, SQLite). Pehle dono secrets badlein. */
const EA_SECRET = 'K8hqYfF2mOcibKZ_impJthcEKZj5Z9Xi';        // yahi secret EA ke andar bhi dalna hai
const ADMIN_KEY = 'x81xZLkGWgLL6SLZe3hghngBBIihKnsj';   // admin.html ka password
const RATES  = ['USD' => 1, 'USC' => 0.01, 'EUR' => 1.05, 'GBP' => 1.25, 'INR' => 0.012]; // ranking ke liye USD value
const SYMBOL = ['USD' => '$', 'USC' => 'CENTS ', 'INR' => 'Rs ', 'EUR' => '€', 'GBP' => '£'];

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
function out($d, $c = 200) { http_response_code($c); echo json_encode($d, JSON_UNESCAPED_UNICODE); exit; }
function same($a, $b) { return is_string($a) && hash_equals($b, $a); }

$dir = __DIR__ . '/data';
if (!is_dir($dir)) { mkdir($dir, 0750, true); file_put_contents($dir . '/.htaccess', "Require all denied\n"); }
try {
    $db = new PDO('sqlite:' . $dir . '/amfx.sqlite');
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $db->exec("CREATE TABLE IF NOT EXISTS accounts(
        account TEXT PRIMARY KEY, name TEXT, broker TEXT, currency TEXT DEFAULT 'USD',
        status TEXT DEFAULT 'pending', profit REAL DEFAULT 0, balance REAL DEFAULT 0, created INTEGER, seen INTEGER)");
} catch (Throwable $e) { out(['error' => 'database unavailable'], 500); }

$db->exec("CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1), content TEXT NOT NULL); CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, name TEXT NOT NULL, rating INTEGER CHECK(rating BETWEEN 1 AND 5), review TEXT NOT NULL, status TEXT DEFAULT 'pending', created INTEGER)");
if (($_GET['fetch'] ?? '') === 'config') { $v=$db->query('SELECT content FROM settings WHERE id=1')->fetchColumn(); out($v ? json_decode($v,true) : (object)[]); }
if (($_GET['fetch'] ?? '') === 'reviews') { $stats=$db->query("SELECT count(*) AS count, round(avg(rating),1) AS average FROM reviews WHERE status='approved'")->fetch(PDO::FETCH_ASSOC); $stats['rows']=$db->query("SELECT name,rating,review FROM reviews WHERE status='approved' ORDER BY id DESC LIMIT 100")->fetchAll(PDO::FETCH_ASSOC); out($stats); }
if ($_SERVER['REQUEST_METHOD']==='POST' && ($_POST['action']??'')==='review') { $n=trim($_POST['name']??''); $r=trim($_POST['review']??''); $s=filter_var($_POST['rating']??'',FILTER_VALIDATE_INT); if(!$n||!$r||strlen($n)>320||strlen($r)>4000||$s<1||$s>5)out(['error'=>'Invalid review'],400); $db->prepare('INSERT INTO reviews(name,rating,review,created) VALUES(?,?,?,?)')->execute([$n,$s,$r,time()]); out(['ok'=>true]); }
$a = $_REQUEST['action'] ?? '';
$p = fn($k, $n = 40) => substr(trim((string)($_POST[$k] ?? '')), 0, $n);

/* 1) Website leaderboard: GET api.php?fetch=leaderboard  (sirf approved accounts, sirf real reports) */
if (($_GET['fetch'] ?? '') === 'leaderboard') {
    $rows = [];
    foreach ($db->query("SELECT name,currency,profit FROM accounts WHERE status='approved' AND profit>0") as $r) {
        if (!isset(RATES[$r['currency']])) continue;
        $r['usd'] = $r['profit'] * RATES[$r['currency']];
        $rows[] = $r;
    }
    usort($rows, fn($x, $y) => $y['usd'] <=> $x['usd']);
    $res = [];
    foreach (array_slice($rows, 0, 20) as $r) {
        $c = $r['currency'];
        $res[] = ['name' => substr($r['name'] ?: 'Trader', 0, 48),
                  'profit' => "[$c] +" . (SYMBOL[$c] ?? '') . number_format($r['profit'], 2)];
    }
    out($res);
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') out(['error' => 'unknown request'], 404);
if (str_contains(EA_SECRET . ADMIN_KEY, 'CHANGE_ME')) out(['error' => 'api.php me dono secrets badlein'], 503);

/* 2) EA se: action=check (license status) aur action=report (profit update) */
if (in_array($a, ['check', 'report'], true)) {
    if (!same($p('secret', 100), EA_SECRET)) out(['error' => 'forbidden'], 403);
    $acc = preg_replace('/\D/', '', $p('account', 15));
    if ($acc === '') out(['error' => 'account missing'], 400);
    $now = time();
    $cur = strtoupper(preg_replace('/[^A-Za-z]/', '', $p('currency', 4))) ?: 'USD';
    $db->prepare("INSERT OR IGNORE INTO accounts(account,created) VALUES(?,?)")->execute([$acc, $now]);
    $db->prepare("UPDATE accounts SET name=COALESCE(NULLIF(?,''),name), broker=COALESCE(NULLIF(?,''),broker), currency=?, seen=? WHERE account=?")
       ->execute([$p('name'), $p('broker', 30), $cur, $now, $acc]);
    $st = $db->prepare("SELECT status FROM accounts WHERE account=?");
    $st->execute([$acc]);
    $status = $st->fetchColumn();
    if ($a === 'report' && $status === 'approved') {
        $db->prepare("UPDATE accounts SET profit=?, balance=? WHERE account=?")
           ->execute([(float)$p('profit', 20), (float)$p('balance', 20), $acc]);
    }
    out(['status' => $status]);   // approved / pending / revoked
}

/* 3) Admin (admin.html): action=list, action=set */
if (in_array($a, ['list', 'set'], true)) {
    if (!same((string)($_POST['key'] ?? ''), ADMIN_KEY)) out(['error' => 'wrong password'], 403);
    if ($a === 'list') {
        out($db->query("SELECT account,name,broker,currency,status,profit,seen FROM accounts
                        ORDER BY (status='pending') DESC, created DESC LIMIT 500")->fetchAll(PDO::FETCH_ASSOC));
    }
    $s = $_POST['status'] ?? '';
    if (!in_array($s, ['approved', 'pending', 'revoked'], true)) out(['error' => 'bad status'], 400);
    $db->prepare("UPDATE accounts SET status=? WHERE account=?")
       ->execute([$s, preg_replace('/\D/', '', (string)($_POST['account'] ?? ''))]);
    out(['ok' => true]);
}
out(['error' => 'unknown request'], 404);
