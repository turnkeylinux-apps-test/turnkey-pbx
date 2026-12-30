<?php
// Settings of FreePBX for the TurnKey commands. Runs as the user asterisk, takes
// the values from standard input as JSON so that no secret is on a command line:
// echo '{...}' | runuser -u asterisk -- php pbx.php COMMAND
$bootstrap_settings['freepbx_auth'] = false;
$bootstrap_settings['skip_astman'] = true;
require '/etc/freepbx.conf';

$command = $argv[1] ?? '';
$in = json_decode(stream_get_contents(STDIN) ?: '{}', true) ?: [];
$pbx = FreePBX::Create();

switch ($command) {
case 'settings':    // {"NAME": value, ...}
    $pbx->Config->set_conf_values($in, true, true);
    foreach ($in as $name => $value) {
        if ((string)$pbx->Config->get($name) !== (string)$value) {
            fwrite(STDERR, "setting not changed: $name\n");
            exit(1);
        }
    }
    break;

case 'admin':       // {"password": ..., "email": ...}
    $pbx->Core->addAMPUser('admin', sha1($in['password']), '', '', '',
        ['*'], true, $in['email']);
    $updates = new FreePBX\Builtin\UpdateManager();
    $updates->updateUpdateSettings([
        'auto_module_security_updates' => 'enabled',
        'auto_module_updates' => 'emailonly',
        'unsigned_module_emails' => 'enabled',
    ]);
    $updates->setNotificationEmail($in['email']);
    break;

case 'certificate': // {"key": PEM, "certificate": PEM}
    $certman = $pbx->Certman;
    $certman->importCertificate('turnkey', $in['key'], $in['certificate']);
    $cert = $certman->getCertificateDetailsByBasename('turnkey');
    if (!$cert) {
        $certman->saveCertificate(null, 'turnkey', 'TurnKey certificate', 'up');
        $cert = $certman->getCertificateDetailsByBasename('turnkey');
    }
    $certman->makeCertDefault($cert['cid']);
    $pbx->Sipsettings->setConfig('pjsipcertid', $cert['cid']);
    break;

case 'nat':         // {} to read, {"address": ..., "networks": ["10.0.0.0/8"]}
    $sip = $pbx->Sipsettings;
    if ($in) {
        $sip->setConfig('externip', $in['address']);
        $sip->setConfig('localnets', array_map(function ($network) {
            [$net, $mask] = explode('/', $network);
            return ['net' => $net, 'mask' => $mask];
        }, $in['networks']));
    }
    $networks = array_map(function ($network) {
        return $network['net'] . '/' . $network['mask'];
    }, $sip->getConfig('localnets') ?: []);
    echo json_encode(['address' => $sip->getConfig('externip') ?: '',
        'networks' => $networks]), "\n";
    break;

case 'sip':         // {"udp": true, "tcp": true, "tls": true}
    $binds = [];
    foreach ($in as $transport => $on) {
        if ($on) {
            $binds[$transport] = ['0.0.0.0' => 'on'];
        }
    }
    $pbx->Sipsettings->setConfig('binds', $binds);
    // "default" means TLS 1.0, which OpenSSL refuses; the phones have no certificate
    $pbx->Sipsettings->setConfig('method', 'tlsv1_2');
    $pbx->Sipsettings->setConfig('verify_client', 'no');
    break;

case 'panel':       // new account of the user panel in the engine
    if (in_array('ucp_events', array_column($pbx->Manager->list_managers(), 'name'))) {
        $pbx->Manager->del_manager('ucp_events', true);
    }
    $pbx->Config->set_conf_values(['UCPMGRPASS' => ''], true, true);
    $pbx->Ucp->setupUcpAmiManager();
    break;

case 'panel-sync':  // the panel uses the account that the engine has
    foreach ($pbx->Manager->list_managers() as $manager) {
        if ($manager['name'] === 'ucp_events'
                && $manager['secret'] !== $pbx->Config->get('UCPMGRPASS')) {
            $pbx->Config->set_conf_values(['UCPMGRPASS' => $manager['secret']], true, true);
            echo "changed\n";
        }
    }
    break;

case 'vulnerable':  // modules with known security faults; code 1 if any
    $modules = module_functions::create();
    $modules->getonlinexml();
    $found = $modules->get_security();
    echo json_encode($found), "\n";
    exit($found ? 1 : 0);

default:
    fwrite(STDERR, "unknown command: $command\n");
    exit(1);
}
