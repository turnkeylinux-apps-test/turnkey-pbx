<?php
// Make or remove what tests/pbx.py calls. Values as JSON on standard input.
$bootstrap_settings['freepbx_auth'] = false;
require '/etc/freepbx.conf';
$in = json_decode(stream_get_contents(STDIN), true);
$pbx = FreePBX::Create();
$pbx->Modules->loadFunctionsInc('queues');

if ($argv[1] == 'make') {
    // the question about the language, at the first login of the administrator
    $done = $pbx->OOBE->getConfig('completed') ?: [];
    $pbx->OOBE->setConfig('completed', $done + ['soundlang' => 'soundlang']);
    foreach ($in['extensions'] as $number => $secret) {
        $result = $pbx->Core->processQuickCreate('pjsip', (string)$number, [
            'name' => "Test $number", 'secret' => $secret, 'outboundcid' => '',
            'recording_in_internal' => $number == $in['recorded'] ? 'force' : 'dontcare',
            'vm' => 'yes', 'vmpwd' => '7391', 'email' => '', 'um' => 'no',
            'um-groups' => [],
        ]);
        if (!$result['status']) {
            fwrite(STDERR, json_encode($result));
            exit(1);
        }
    }
    [$one, $two, $three] = array_keys($in['extensions']);
    $user = $pbx->Userman->addUser($in['user'], $in['password'], (string)$one, 'test');
    $pbx->Userman->setModuleSettingByID($user['id'], 'ucp|Global', 'allowLogin', true);

    $ivr = $pbx->Ivr->saveDetails(['id' => '', 'name' => 'test', 'directdial' => '',
        'timeout_time' => 10, 'invalid_loops' => 2, 'timeout_loops' => 2,
        'invalid_destination' => 'app-blackhole,hangup,1',
        'timeout_destination' => 'app-blackhole,hangup,1']);
    $pbx->Ivr->saveEntries($ivr, ['ext' => ['1'],
        'goto' => ["from-did-direct,$two,1"], 'ivr_ret' => ['0']]);
    $pbx->Ringgroups->add((string)$in['group'], 'ringall', '20', "$one-$three",
        'app-blackhole,hangup,1', 'test group');
    // nobody is at the third extension: the call goes on to the menu
    $pbx->Ringgroups->add((string)$in['menu'], 'ringall', '5', (string)$three,
        "ivr-$ivr,s,1", 'test menu');
    $_REQUEST = ['strategy' => 'ringall', 'timeout' => '15'] + array_fill_keys([
        'maxlen', 'joinempty', 'leavewhenempty', 'wrapuptime', 'announcefreq',
        'min-announce', 'announceholdtime', 'announceposition', 'recording'], '');
    queues_add((string)$in['queue'], 'test queue', '', '', 'app-blackhole,hangup,1',
        '', ["Local/$two@from-queue/n,0"], '', '', '', '0', '', '0', '0', []);
    echo json_encode(['ivr' => $ivr, 'user' => $user['id']]);
} else {
    foreach ($in['extensions'] as $number => $secret) {
        $pbx->Core->delUser((string)$number);
        $pbx->Core->delDevice((string)$number);
        $pbx->Voicemail->delMailbox((string)$number);
    }
    foreach ($pbx->Userman->getAllUsers() as $user) {
        if ($user['username'] == $in['user']) {
            $pbx->Userman->deleteUserByID($user['id']);
        }
    }
    foreach ($pbx->Ivr->getDetails() as $ivr) {
        if ($ivr['name'] == 'test') {
            $pbx->Ivr->delete($ivr['id']);
        }
    }
    $pbx->Ringgroups->delete((string)$in['group']);
    $pbx->Ringgroups->delete((string)$in['menu']);
    queues_del((string)$in['queue']);
}
